# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Prototype lookup, create, slug and pin."""

import json
import os
import re

import frappe
from frappe.utils import get_url

from sketch import sharing

RUNTIMES_PATH = ("public", "runtimes")
SLUG_STRIP = re.compile(r"[^a-z0-9]+")

#: The most Prototypes one account may hold. Each one carries a tree of its
#: own, so an unbounded create loop is the cheapest way to fill the disk.
MAX_PROTOTYPES_PER_USER = 100

#: Undone when the account cap refuses a row already inserted.
ROOM = "sketch_prototype_room"


def slugify(title: str) -> str:
	"""Lowercase, [a-z0-9-], no doubled or trailing hyphen. Raises if empty."""
	slug = SLUG_STRIP.sub("-", (title or "").strip().lower()).strip("-")
	if not slug:
		frappe.throw(frappe._("Title must contain a letter or a number"), frappe.ValidationError)

	return slug


def available_pins() -> list[str]:
	"""Installed runtime builds, newest first. Incomplete builds are omitted."""
	root = frappe.get_app_path("sketch", *RUNTIMES_PATH)
	if not os.path.isdir(root):
		return []
	pins = []
	for pin in os.listdir(root):
		if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+-]*", pin):
			continue
		folder = os.path.join(root, pin)
		if not os.path.isdir(folder) or os.path.islink(folder):
			continue
		try:
			with open(os.path.join(folder, "manifest.json"), encoding="utf-8") as handle:
				manifest = json.load(handle)
			if not isinstance(manifest, dict) or manifest.get("frappeUI") != pin:
				continue
			assets = manifest.get("assets")
			if not isinstance(assets, dict) or "viewer.html" not in assets:
				continue
			if all(
				os.path.basename(asset) == asset
				and "\\" not in asset
				and os.path.isfile(os.path.join(folder, asset))
				for asset in assets
			):
				pins.append(pin)
		except (OSError, ValueError):
			continue
	return sorted(pins, key=_version_key, reverse=True)


def newest_pin() -> str:
	"""The newest complete runtime build. Refuse creation when none is built."""
	pins = available_pins()
	if not pins:
		frappe.throw(
			frappe._("No Runtime is built. Run the Runtime build before creating a Prototype."),
			frappe.ValidationError,
		)
	return pins[0]


def _version_key(version: str):
	"""Sort key for a version folder. Falls back to the plain string."""
	from packaging.version import InvalidVersion, Version

	try:
		return (1, Version(version))
	except InvalidVersion:
		return (0, version)


def create(title: str, pin: str | None = None) -> "frappe.model.document.Document":
	"""Create a Sketch Prototype for the session user. Does not create the directory.

	`pin` defaults to `newest_pin()`. The controller (`SketchPrototype.before_insert`
	and `after_insert`) applies the rules: the account cap, the slug and the
	Pin. It holds them for REST and Desk too.
	"""
	doc = frappe.new_doc("Sketch Prototype")
	doc.title = (title or "").strip()
	doc.pin = pin
	doc.is_public = 0
	doc.insert()
	return doc


def hold_room(owner: str) -> None:
	"""Hold the owner's User row before the insert, so two creates by one owner run one after the other.

	The second one's `check_room` then counts the first one's row. Opens the
	savepoint `check_room` rolls back to.
	"""
	frappe.db.get_value("User", owner, "name", for_update=True)
	frappe.db.savepoint(ROOM)


def check_room(owner: str) -> None:
	"""Refuse the Prototype just inserted when it takes `owner` past MAX_PROTOTYPES_PER_USER.

	Counted after the insert, not before (`versions.refuse_past`), so two
	owners creating at once never deadlock.
	"""
	from sketch import versions

	versions.refuse_past(
		ROOM,
		MAX_PROTOTYPES_PER_USER,
		frappe._("You have reached the limit of {0} prototypes.").format(MAX_PROTOTYPES_PER_USER),
		"Sketch Prototype",
		owner=owner,
	)


def check_pin(pin: str) -> None:
	"""Refuse a Pin with no installed Runtime: the Viewer could not render the Prototype."""
	if pin not in available_pins():
		frappe.throw(frappe._("{0} is not an installed Runtime version").format(pin), frappe.ValidationError)


def free_slug(base: str, user: str) -> str:
	"""The first slug this user does not already hold. Adds -2, -3, and so on."""
	slug = base
	suffix = 1
	while frappe.db.exists("Sketch Prototype", {"owner": user, "slug": slug}):
		suffix += 1
		slug = f"{base}-{suffix}"

	return slug


def resolve_public(username: str, slug: str):
	"""Look a Prototype up by User.username and slug with ignore_permissions.

	Returns the Document, or None. The Viewer's only lookup. Never throws for a
	missing row.
	"""
	if not username or not slug:
		return None

	user = frappe.db.get_value("User", {"username": username}, "name")
	if not user:
		return None

	name = frappe.db.get_value("Sketch Prototype", {"owner": user, "slug": slug}, "name")
	if not name:
		return None

	return frappe.get_doc("Sketch Prototype", name)


def resolve_owned(slug: str):
	"""Look a Prototype up by slug for frappe.session.user, permission-checked.

	Raises frappe.DoesNotExistError when there is no such Prototype for this
	user. Every MCP tool and SPA method resolves this way.
	"""
	user = frappe.session.user
	name = frappe.db.get_value("Sketch Prototype", {"owner": user, "slug": slug}, "name")
	if not name:
		raise frappe.DoesNotExistError(frappe._("No prototype with slug {0}").format(slug))

	doc = frappe.get_doc("Sketch Prototype", name)
	doc.check_permission("read")
	return doc


def resolve_readable(slug: str, username: str = ""):
	"""Look a Prototype up for reading source, by owner or by public link.

	Two callers, one door. Without `username` this is `resolve_owned`: the
	gallery names a slug and means its own, and nothing about that read
	changes. With a `username` the caller is on /feed, looking at somebody
	else's card, and the answer is the Prototype at `/u/<username>/<slug>`.

	`is_public` is the whole permission check on that second path, the same one
	the Viewer runs (`sketch/viewer.py`) and the same one the feed listing runs
	(`sketch.api.public_prototypes`). A Prototype a stranger may render is now
	a Prototype a stranger may read and take: the feed card carries a Files
	browser and an Export, so the source is public exactly as far as the
	rendered page is.

	The owner reaches their own private Prototype through this door too, so a
	signed-in user reading their own card is not refused.

	Raises frappe.DoesNotExistError for anything else, never PermissionError: a
	403 confirms the URL exists.
	"""
	if not username:
		return resolve_owned(slug)

	doc = resolve_public(username, slug)
	if not doc or not sharing.can_view(doc.name, frappe.session.user):
		raise frappe.DoesNotExistError(frappe._("No prototype with slug {0}").format(slug))

	return doc


def resolve_agent(ref: str):
	"""Look a Prototype up for an agent: one it owns, or one it is invited to.

	A plain slug means the caller's own. A Prototype shared with them is
	`<owner username>/<slug>`, which is the slug `list_prototypes` prints for it,
	because two people can hold the same slug. A plain slug that is not theirs
	reaches the one shared Prototype with that slug, when there is exactly one.

	Raises frappe.DoesNotExistError for anything else. The caller reads the role
	from `sharing.role_of`.
	"""
	ref = (ref or "").strip()
	user = frappe.session.user
	if "/" in ref:
		username, _slash, slug = ref.partition("/")
		doc = resolve_public(username, slug)
		if doc and (doc.owner == user or sharing.is_editor(doc.name, user)):
			return doc

		raise frappe.DoesNotExistError(frappe._("No prototype with slug {0}").format(ref))

	try:
		return resolve_owned(ref)
	except frappe.DoesNotExistError:
		names = frappe.get_all(
			"Sketch Prototype",
			filters={"slug": ref, "name": ["in", sharing.shared_with(user) or [""]]},
			pluck="name",
		)
		if len(names) == 1:
			return frappe.get_doc("Sketch Prototype", names[0])

		if len(names) > 1:
			frappe.throw(
				frappe._("{0} matches more than one shared prototype. Use <owner>/<slug>.").format(ref),
				frappe.ValidationError,
			)

		raise


def site_url() -> str:
	"""The absolute https://sketch.frappe.io origin a shared link starts with."""
	# get_url() appends webserver_port in developer mode, which a shared link
	# must never carry. site_config host_name is the public host.
	base = (frappe.local.conf.host_name or frappe.local.conf.hostname or get_url()).rstrip("/")
	if not base.startswith(("http://", "https://")):
		base = "https://" + base

	return base


def public_url(doc) -> str:
	"""The absolute https://sketch.frappe.io/u/<username>/<slug> URL."""
	username = frappe.db.get_value("User", doc.owner, "username")
	return f"{site_url()}/u/{username}/{doc.slug}"
