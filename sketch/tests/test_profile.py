# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""A person changes their own photo and display name (`sketch.profile`).

The rule that matters most: a later GitHub sign-in must not undo either change.
`frappe.utils.oauth.update_oauth_user` is the code a sign-in runs on the User,
and `on_login` is the hook it fires after, so the tests drive both with the
data GitHub sends.
"""

import io
import struct
import zlib
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase, set_user
from frappe.utils.oauth import update_oauth_user
from PIL import Image, ImageCms

from sketch import api, profile
from sketch.tests import utils

GITHUB_ID = "987654321"
GITHUB_URL = profile.GITHUB_AVATAR_URL.format(GITHUB_ID)
UPLOAD_ERROR = "That file didn't upload. Use a JPG or PNG under 5 MB."
ICC_PROFILE = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()


def picture(image_format: str, size: tuple[int, int] = (8, 8)) -> bytes:
	buffer = io.BytesIO()
	Image.new("RGB", size, (200, 80, 40)).save(buffer, format=image_format)
	return buffer.getvalue()


def picture_with_gps(
	image_format: str, size: tuple[int, int] = (8, 8), orientation: int | None = None
) -> bytes:
	"""A phone photo: a camera name, a GPS position, and maybe an orientation."""
	exif = Image.Exif()
	exif[0x0110] = "Sketch Test Camera"  # Model
	exif[0x8825] = {1: "N", 2: (12.0, 58.0, 0.0), 3: "E", 4: (77.0, 35.0, 0.0)}  # GPSInfo
	if orientation:
		exif[0x0112] = orientation
	buffer = io.BytesIO()
	Image.new("RGB", size, (200, 80, 40)).save(buffer, format=image_format, exif=exif.tobytes())
	return buffer.getvalue()


def transparent_palette_png() -> bytes:
	"""A logo-style PNG: a palette picture whose background colour is transparent (a tRNS chunk)."""
	image = Image.new("P", (8, 8), 0)
	image.putpalette([0, 0, 0, 200, 80, 40])
	image.putpixel((4, 4), 1)
	buffer = io.BytesIO()
	image.save(buffer, format="PNG", transparency=0)
	return buffer.getvalue()


def jpeg_with_profile() -> bytes:
	"""A JPEG with a colour profile embedded, as a Display P3 phone photo has."""
	buffer = io.BytesIO()
	Image.new("RGB", (8, 8), (200, 80, 40)).save(buffer, format="JPEG", icc_profile=ICC_PROFILE)
	return buffer.getvalue()


def huge_flat_png(width: int, height: int) -> bytes:
	"""A valid one-bit PNG of this size, built a row at a time so neither the test nor the bytes get big."""

	def chunk(kind: bytes, data: bytes) -> bytes:
		return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

	row = b"\0" * (1 + (width + 7) // 8)  # filter byte, then the packed pixels
	compressor = zlib.compressobj(9)
	pixels = b"".join(compressor.compress(row) for _ in range(height)) + compressor.flush()
	header = struct.pack(">IIBBBBB", width, height, 1, 0, 0, 0, 0)  # 1-bit greyscale
	return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", pixels) + chunk(b"IEND", b"")


def stored(file_url: str) -> bytes:
	"""The bytes Sketch kept for an uploaded photo."""
	return frappe.get_doc("File", {"file_url": file_url}).get_content()


def github_data(email: str) -> dict:
	"""What `get_info_via_oauth` returns for a GitHub account."""
	return {
		"id": GITHUB_ID,
		"login": "d2t-ghprofile",
		"name": "Name From GitHub",
		"email": email,
		"email_verified": True,
		"avatar_url": "https://avatars.githubusercontent.com/u/1?v=4",
	}


def drop_user_and_uploads(user: str) -> None:
	# A File still named in `user_image` refuses to be deleted.
	frappe.db.set_value("User", user, "user_image", None)
	profile._delete_uploads(user)
	utils.drop_user(user)


class FakeLoginManager:
	def __init__(self, user: str):
		self.user = user


def sign_in_with_github(email: str) -> None:
	"""The two steps a GitHub sign-in runs on an existing User."""
	update_oauth_user(email, github_data(email), "github")
	for method in frappe.get_hooks("on_login"):
		frappe.call(frappe.get_attr(method), login_manager=FakeLoginManager(email))


class TestProfile(IntegrationTestCase):
	def setUp(self):
		self.user = utils.make_user("profile", "d2tprofile")
		self.addCleanup(self.drop)
		doc = frappe.get_doc("User", self.user)
		doc.set_social_login_userid("github", userid=GITHUB_ID, username="d2t-ghprofile")
		doc.user_image = GITHUB_URL
		doc.flags.ignore_permissions = True
		doc.save()

	def drop(self):
		drop_user_and_uploads(self.user)

	def row(self) -> frappe._dict:
		return frappe.db.get_value(
			"User",
			self.user,
			["full_name", "user_image", profile.PHOTO_SOURCE_FIELD],
			as_dict=True,
		)

	def uploads(self) -> list[str]:
		return frappe.get_all(
			"File",
			filters={
				"attached_to_doctype": "User",
				"attached_to_name": self.user,
				"file_url": ("like", "/files/%"),
			},
			pluck="file_url",
		)

	# ------------------------------------------------------------ reading

	def test_a_new_user_uses_the_github_photo(self):
		with set_user(self.user):
			answer = api.get_session()
		self.assertEqual(answer["photo_source"], profile.GITHUB)
		self.assertEqual(answer["user_image"], GITHUB_URL)
		self.assertEqual(answer["username"], "d2tprofile")

	# --------------------------------------------------------------- name

	def test_a_name_is_trimmed_and_saved(self):
		with set_user(self.user):
			api.update_profile_name("  Maya Iyer  ")
		self.assertEqual(self.row().full_name, "Maya Iyer")

	def test_an_empty_name_is_refused(self):
		for value in ("", "   ", "\t\n"):
			with self.subTest(value=value), set_user(self.user):
				with self.assertRaises(frappe.ValidationError):
					api.update_profile_name(value)
		self.assertEqual(self.row().full_name, "Sketch Test profile")

	def test_a_name_over_the_limit_is_refused(self):
		with set_user(self.user):
			api.update_profile_name("m" * profile.NAME_MAX_LENGTH)
			with self.assertRaises(frappe.ValidationError):
				api.update_profile_name("m" * (profile.NAME_MAX_LENGTH + 1))
		self.assertEqual(self.row().full_name, "m" * profile.NAME_MAX_LENGTH)

	# -------------------------------------------------------------- photo

	def test_a_png_and_a_jpg_become_the_photo(self):
		for image_format, extension in (("PNG", "png"), ("JPEG", "jpg")):
			with self.subTest(image_format=image_format):
				profile.upload_photo(self.user, picture(image_format))
				answer = self.row()
				self.assertEqual(answer[profile.PHOTO_SOURCE_FIELD], profile.UPLOAD)
				self.assertTrue(answer["user_image"].startswith("/files/"), answer["user_image"])
				self.assertTrue(answer["user_image"].endswith("." + extension))
				# Public, so a Guest on a public prototype can load it.
				self.assertFalse(
					frappe.db.get_value("File", {"file_url": answer["user_image"]}, "is_private")
				)

	def test_a_big_photo_is_shrunk_to_512(self):
		for image_format in ("PNG", "JPEG"):
			with self.subTest(image_format=image_format):
				profile.upload_photo(self.user, picture(image_format, (2000, 1000)))
				answer = self.row()
				with Image.open(io.BytesIO(stored(answer["user_image"]))) as image:
					self.assertEqual(image.size, (512, 256))
					self.assertEqual(image.format, image_format)

	def test_a_small_photo_keeps_its_size(self):
		profile.upload_photo(self.user, picture("PNG", (40, 30)))
		answer = self.row()
		with Image.open(io.BytesIO(stored(answer["user_image"]))) as image:
			self.assertEqual(image.size, (40, 30))

	def test_metadata_like_gps_is_stripped(self):
		for image_format in ("JPEG", "PNG"):
			with self.subTest(image_format=image_format):
				profile.upload_photo(self.user, picture_with_gps(image_format))
				answer = self.row()
				content = stored(answer["user_image"])
				with Image.open(io.BytesIO(content)) as image:
					self.assertEqual(dict(image.getexif()), {})
					self.assertNotIn("exif", image.info)
					self.assertNotIn("Comment", image.info)
				self.assertNotIn(b"Sketch Test Camera", content)

	def test_a_transparent_background_stays_transparent(self):
		profile.upload_photo(self.user, transparent_palette_png())
		answer = self.row()
		with Image.open(io.BytesIO(stored(answer["user_image"]))) as image:
			rgba = image.convert("RGBA")
			self.assertEqual(rgba.getpixel((0, 0))[3], 0)
			self.assertEqual(rgba.getpixel((4, 4)), (200, 80, 40, 255))

	def test_a_colour_profile_is_kept(self):
		profile.upload_photo(self.user, jpeg_with_profile())
		answer = self.row()
		with Image.open(io.BytesIO(stored(answer["user_image"]))) as image:
			self.assertEqual(image.info.get("icc_profile"), ICC_PROFILE)

	def test_a_photo_with_too_many_pixels_is_refused(self):
		# 8000 x 8000 is 64 million pixels in a few KB, which a size check in bytes lets through.
		content = huge_flat_png(8000, 8000)
		self.assertLess(len(content), profile.PHOTO_MAX_BYTES)
		with self.assertRaises(frappe.ValidationError) as caught:
			profile.upload_photo(self.user, content)
		self.assertEqual(str(caught.exception), UPLOAD_ERROR)
		self.assertEqual(self.uploads(), [])

	def test_a_sideways_phone_photo_is_turned_upright(self):
		# EXIF orientation 6: stored 20x10, shown rotated to 10x20.
		profile.upload_photo(self.user, picture_with_gps("JPEG", (20, 10), orientation=6))
		answer = self.row()
		with Image.open(io.BytesIO(stored(answer["user_image"]))) as image:
			self.assertEqual(image.size, (10, 20))

	def test_a_new_upload_replaces_the_old_file(self):
		profile.upload_photo(self.user, picture("PNG"))
		profile.upload_photo(self.user, picture("PNG", (9, 9)))
		self.assertEqual(self.uploads(), [self.row().user_image])

	def test_other_files_are_refused_with_one_message(self):
		refused = {
			"gif": picture("GIF"),
			"webp": picture("WEBP"),
			"text": b"<svg onload=alert(1)>",
			"png header only": b"\x89PNG\r\n\x1a\nnot really",
			"empty": b"",
			"over 5 MB": picture("PNG") + b"\0" * profile.PHOTO_MAX_BYTES,
		}
		for label, content in refused.items():
			with self.subTest(label):
				with self.assertRaises(frappe.ValidationError) as caught:
					profile.upload_photo(self.user, content)
				self.assertEqual(str(caught.exception), UPLOAD_ERROR)

		self.assertEqual(self.row().user_image, GITHUB_URL)
		self.assertEqual(self.uploads(), [])

	def test_remove_goes_back_to_github_and_drops_the_upload(self):
		profile.upload_photo(self.user, picture("PNG"))
		with set_user(self.user):
			api.remove_profile_photo()
			answer = api.get_session()
		self.assertEqual(answer["photo_source"], profile.GITHUB)
		self.assertEqual(answer["user_image"], GITHUB_URL)
		self.assertEqual(self.uploads(), [])

	def test_remove_without_a_github_login_clears_the_photo(self):
		frappe.db.delete("User Social Login", {"parent": self.user})
		profile.upload_photo(self.user, picture("PNG"))
		profile.remove_photo(self.user)
		self.assertFalse(self.row().user_image)

	# --------------------------------------------- signing in with GitHub

	def test_the_sign_in_hook_is_registered(self):
		self.assertIn("sketch.profile.refresh_github_photo", frappe.get_hooks("on_login"))

	def test_a_sign_in_keeps_an_uploaded_photo_and_an_edited_name(self):
		profile.upload_photo(self.user, picture("PNG"))
		uploaded = self.row().user_image
		profile.set_name(self.user, "Edited Name")

		sign_in_with_github(self.user)

		row = self.row()
		self.assertEqual(row.user_image, uploaded)
		self.assertEqual(row.get(profile.PHOTO_SOURCE_FIELD), profile.UPLOAD)
		self.assertEqual(row.full_name, "Edited Name")

	def test_a_first_github_link_keeps_them_too(self):
		"""With no GitHub row yet, core saves the User on sign-in. Nothing may change."""
		profile.upload_photo(self.user, picture("PNG"))
		uploaded = self.row().user_image
		profile.set_name(self.user, "Edited Name")
		frappe.db.delete("User Social Login", {"parent": self.user})

		sign_in_with_github(self.user)

		row = self.row()
		self.assertEqual(row.user_image, uploaded)
		self.assertEqual(row.full_name, "Edited Name")

	def test_a_sign_in_refreshes_the_github_photo(self):
		frappe.db.set_value("User", self.user, "user_image", "https://example.com/stale.png")

		sign_in_with_github(self.user)

		self.assertEqual(self.row().user_image, GITHUB_URL)

	def test_a_failed_refresh_does_not_stop_the_sign_in(self):
		with patch.object(profile, "github_photo_url", side_effect=RuntimeError("boom")):
			profile.refresh_github_photo(FakeLoginManager(self.user))
		self.assertEqual(self.row().user_image, GITHUB_URL)

	# --------------------------------------------------------- who may ask

	def test_a_guest_can_do_nothing(self):
		calls = (
			api.get_session,
			lambda: api.update_profile_name("Guest Name"),
			api.upload_profile_photo,
			api.remove_profile_photo,
		)
		with set_user("Guest"):
			for call in calls:
				with self.assertRaises(frappe.PermissionError):
					call()


class TestProfileOverHttp(IntegrationTestCase):
	"""The multipart upload, and the stored photo loading for a Guest."""

	def setUp(self):
		utils.require_webserver()
		self.user = utils.make_user("profilehttp", "d2tprofilehttp")
		self.addCleanup(drop_user_and_uploads, self.user)
		self.auth = utils.api_auth_header(self.user)

	def upload(self, content: bytes, headers: dict | None = None):
		return utils.request(
			"POST",
			"/api/method/sketch.api.upload_profile_photo",
			headers=headers,
			files={"file": ("me.png", content, "image/png")},
		)

	def test_an_upload_is_public_to_a_guest(self):
		response = self.upload(picture("PNG"), self.auth)
		self.assertEqual(response.status_code, 200, response.text)
		url = frappe.db.get_value("User", self.user, "user_image")
		self.assertTrue(url.startswith("/files/"), url)

		photo = utils.request("GET", url)
		self.assertEqual(photo.status_code, 200)
		self.assertEqual(photo.headers["Content-Type"], "image/png")

	def test_a_refused_upload_says_why(self):
		response = self.upload(b"GIF89a not an allowed photo", self.auth)
		self.assertEqual(response.status_code, 417)
		self.assertIn(UPLOAD_ERROR, response.text)

	def test_a_guest_upload_is_refused(self):
		response = self.upload(picture("PNG"))
		self.assertEqual(response.status_code, 403)
