# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""A person's own Sketch profile: their photo and their display name.

Every surface that shows a person (top bar, shared lists, comments, people
pages, invite suggestions) reads `User.user_image` and `User.full_name`. So
this module writes those two fields and nothing else reads a new place.

`User.sketch_photo_source` says which photo is active:

- `GitHub`, the default: `user_image` is the GitHub picture. Each sign-in
  points it at the picture GitHub serves for the account
  (`refresh_github_photo`), so it stays fresh.
- `Upload`: `user_image` is a public File the person uploaded. A sign-in
  leaves it alone. The stored file is re-encoded at most 512px across with
  no metadata, so a phone photo's GPS position never goes public.

The display name needs no flag. Core writes the name only when it creates the
User (`frappe/utils/oauth.py:get_user_record`), and never on a later sign-in.

The username is not here on purpose: it is in every public link and never
changes (`sketch.user_hooks`).
"""

import io

import frappe
from frappe import _

PHOTO_SOURCE_FIELD = "sketch_photo_source"
GITHUB = "GitHub"
UPLOAD = "Upload"

NAME_MAX_LENGTH = 80

PHOTO_MAX_BYTES = 5 * 1024 * 1024

#: Pillow's format name, and the extension the stored file gets. The
#: extension comes from the bytes, never from the name the browser sent.
PHOTO_FORMATS = {"JPEG": "jpg", "PNG": "png"}

#: The longest side of a stored photo. The largest avatar Sketch draws is
#: 46px, so 512 leaves room for any screen density and still stays small.
PHOTO_MAX_SIDE = 512

#: The most pixels an upload may have. A flat picture compresses to a few KB at
#: any size, so 5 MB alone does not stop a file that takes gigabytes to decode.
#: 40 million covers any phone or camera photo.
PHOTO_MAX_PIXELS = 40_000_000

#: The picture GitHub serves for an account id. GitHub's own `avatar_url` has
#: this shape, and it always answers with the account's current picture.
GITHUB_AVATAR_URL = "https://avatars.githubusercontent.com/u/{}?v=4"


def get(user: str) -> dict:
	"""What the Settings Profile section shows."""
	row = frappe.db.get_value(
		"User", user, ["username", "full_name", "user_image", PHOTO_SOURCE_FIELD], as_dict=True
	)
	return {
		"username": row.username or "",
		"full_name": row.full_name or "",
		"user_image": row.user_image or "",
		"photo_source": row.get(PHOTO_SOURCE_FIELD) or GITHUB,
	}


def set_name(user: str, name: str | None) -> dict:
	"""Trim and store the display name. Refuses an empty or too long one."""
	value = (name or "").strip()
	if not value:
		frappe.throw(_("Enter a name."), frappe.ValidationError)
	if len(value) > NAME_MAX_LENGTH:
		frappe.throw(
			_("Use a name of {0} characters or fewer.").format(NAME_MAX_LENGTH), frappe.ValidationError
		)

	# `User.validate` builds `full_name` from these three.
	_save_user(user, first_name=value, middle_name=None, last_name=None)
	return get(user)


def upload_photo(user: str, content: bytes | None) -> dict:
	"""Store an uploaded JPG or PNG as a public File and make it the photo."""
	content, extension = _clean_photo(content)
	username = frappe.db.get_value("User", user, "username") or "user"

	file = frappe.get_doc(
		{
			"doctype": "File",
			# A new name each time, so no cache serves an old photo at a reused URL.
			"file_name": f"{username}-{frappe.generate_hash(length=8)}.{extension}",
			"content": content,
			# Public: a Guest reading a public prototype or people page sees it.
			"is_private": 0,
			"attached_to_doctype": "User",
			"attached_to_name": user,
			"attached_to_field": "user_image",
		}
	)
	file.flags.ignore_permissions = True
	file.insert()

	_save_user(user, user_image=file.file_url, **{PHOTO_SOURCE_FIELD: UPLOAD})
	_delete_uploads(user, keep=file.name)
	return get(user)


def remove_photo(user: str) -> dict:
	"""Drop the uploaded photo and go back to the GitHub picture.

	Empty for an account with no GitHub login, and the avatar shows initials.
	"""
	_save_user(user, user_image=github_photo_url(user) or None, **{PHOTO_SOURCE_FIELD: GITHUB})
	_delete_uploads(user)
	return get(user)


def refresh_github_photo(login_manager) -> None:
	"""The `on_login` hook. Keeps the GitHub picture fresh, and never touches an upload.

	A fresh picture is a nicety, so a failure here is logged and never stops the sign-in.
	"""
	user = login_manager.user
	if user in ("Administrator", "Guest"):
		return

	try:
		row = frappe.db.get_value("User", user, ["user_image", PHOTO_SOURCE_FIELD], as_dict=True)
		if not row or row.get(PHOTO_SOURCE_FIELD) == UPLOAD:
			return

		url = github_photo_url(user)
		if url and row.user_image != url:
			frappe.db.set_value("User", user, "user_image", url, update_modified=False)
	except Exception:
		frappe.logger("sketch.profile").warning("could not refresh the GitHub photo", exc_info=True)


def github_photo_url(user: str) -> str:
	"""The GitHub picture for this account, or "" when it has no GitHub login."""
	userid = frappe.db.get_value(
		"User Social Login", {"parent": user, "parenttype": "User", "provider": "github"}, "userid"
	)
	return GITHUB_AVATAR_URL.format(userid) if userid else ""


def _clean_photo(content: bytes | None) -> tuple[bytes, str]:
	"""Re-encode an accepted photo, and return its bytes and stored extension.

	Refuses anything that is not a JPG or PNG under the size limits with one
	message. The new bytes are turned upright, shrunk to `PHOTO_MAX_SIDE`, and
	carry no metadata (EXIF, GPS, comments): the file is public to anyone. They
	keep what the picture needs to look right: transparency and colour profile.
	"""
	from PIL import Image, ImageOps

	if not content or len(content) > PHOTO_MAX_BYTES:
		_refuse_upload()

	try:
		with Image.open(io.BytesIO(content)) as image:
			image_format = image.format
			if image_format not in PHOTO_FORMATS:
				_refuse_upload()
			# The size comes from the header, so this refuses before any pixel is decoded.
			if image.width * image.height > PHOTO_MAX_PIXELS:
				_refuse_upload()
			if image_format == "JPEG":
				# Decodes a large JPEG at a fraction of its size, still at least 512 across.
				image.draft("RGB", (PHOTO_MAX_SIDE, PHOTO_MAX_SIDE))
			image.load()
			picture = ImageOps.exif_transpose(image)
	except frappe.ValidationError:
		raise
	except Exception:
		# A broken file, a header with no picture, or a decompression bomb.
		_refuse_upload()

	# A transparent colour lives in `info`, which is cleared below, so it moves into an alpha band first.
	if "transparency" in picture.info:
		picture = picture.convert("LA" if picture.mode in ("1", "L") else "RGBA")
	# The colour profile is colour, not personal data. It stays only while the colours stay RGB,
	# since a CMYK or grey profile would be wrong on the RGB pixels saved below.
	icc_profile = picture.info.get("icc_profile") if picture.mode in ("P", "RGB", "RGBA") else None

	picture.thumbnail((PHOTO_MAX_SIDE, PHOTO_MAX_SIDE))
	# Pillow writes some of `info` (EXIF, text chunks) back out on save.
	picture.info = {}
	out = io.BytesIO()
	if image_format == "JPEG":
		picture.convert("RGB").save(out, "JPEG", quality=85, optimize=True, icc_profile=icc_profile)
	else:
		if picture.mode not in ("1", "L", "LA", "P", "RGB", "RGBA"):
			picture = picture.convert("RGBA")
		picture.save(out, "PNG", optimize=True, icc_profile=icc_profile)
	return out.getvalue(), PHOTO_FORMATS[image_format]


def _refuse_upload():
	frappe.throw(_("That file didn't upload. Use a JPG or PNG under 5 MB."), frappe.ValidationError)


def _save_user(user: str, **values) -> None:
	"""Save the person's own User row. The caller has already checked who asks."""
	doc = frappe.get_doc("User", user)
	doc.update(values)
	doc.flags.ignore_permissions = True
	doc.save()


def _delete_uploads(user: str, keep: str | None = None) -> None:
	"""Remove the photos this person uploaded before, so old ones do not pile up."""
	# Only stored files: saving `user_image` also records a File row for the GitHub URL.
	filters = {
		"attached_to_doctype": "User",
		"attached_to_name": user,
		"attached_to_field": "user_image",
		"file_url": ("like", "/files/%"),
	}
	if keep:
		filters["name"] = ("!=", keep)
	for name in frappe.get_all("File", filters=filters, pluck="name"):
		frappe.delete_doc("File", name, ignore_permissions=True)
