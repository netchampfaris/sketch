"""Sketch's hooks on the core User doctype: the username rules, and what follows a delete or a rename.

`validate_username` is a `doc_events` hook on `User.validate`. `Document.hook`
composes the doc method first and the app hooks after it, so this code sees the
value that core's own `validate_username` already wrote or blanked.

Scope: Sketch users only. The hook fires on every User save on the site, so an
unscoped throw stops Desk user management. `user_type` alone is not enough:
`User.set_system_user()` writes "Website User" on any new user that holds no
role with desk access, so a Desk-created System User passes through that test
before its roles are added. A user is in scope when it holds the `Sketch User`
role.

`ensure_username` gives a username to anyone who makes a Prototype without one.
`on_trash`, `after_delete`, `before_rename` and `after_rename` keep Sketch's rows and files true to the person.
"""

import re

import frappe
from frappe import _
from frappe.utils.password import delete_all_passwords_for

from sketch import likes

USERNAME_MIN_LENGTH = 3
USERNAME_MAX_LENGTH = 30

# Starts with a letter. Lowercase letters, digits and single hyphens after it.
# No doubled hyphen, no trailing hyphen.
USERNAME_PATTERN = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")

SKETCH_ROLE = "Sketch User"

SYSTEM_USERS = ("Administrator", "Guest")


def normalise(value: str | None) -> str:
	"""Trim and lowercase a username. Returns an empty string for None."""
	return (value or "").strip().lower()


def check_format(value: str) -> None:
	"""Raise `frappe.ValidationError` with a readable message on a bad username.

	The value must already be normalised. Order of the checks decides which
	message the person reads, so keep the most useful ones first.
	"""
	title = _("Invalid Username")

	if not value:
		frappe.throw(_("A username is required."), title=title)

	if len(value) < USERNAME_MIN_LENGTH:
		frappe.throw(
			_("The username {0} is too short. Use at least {1} characters.").format(
				value, USERNAME_MIN_LENGTH
			),
			title=title,
		)

	if len(value) > USERNAME_MAX_LENGTH:
		frappe.throw(
			_("The username {0} is too long. Use at most {1} characters.").format(value, USERNAME_MAX_LENGTH),
			title=title,
		)

	if not re.match(r"^[a-z]", value):
		frappe.throw(
			_("The username {0} must start with a letter.").format(value),
			title=title,
		)

	if not re.match(r"^[a-z0-9-]+$", value):
		frappe.throw(
			_("The username {0} can use only lowercase letters, numbers and hyphens.").format(value),
			title=title,
		)

	if "--" in value:
		frappe.throw(
			_("The username {0} has two hyphens together. Use one.").format(value),
			title=title,
		)

	if value.endswith("-"):
		frappe.throw(
			_("The username {0} ends with a hyphen. Remove it.").format(value),
			title=title,
		)

	if not USERNAME_PATTERN.match(value):
		frappe.throw(
			_("The username {0} is not allowed.").format(value),
			title=title,
		)


def is_taken(value: str, exclude: str | None = None) -> bool:
	"""True when another User already holds this username."""
	filters: dict = {"username": value}
	if exclude:
		filters["name"] = ("!=", exclude)
	return bool(frappe.db.exists("User", filters))


def in_scope(doc) -> bool:
	"""True when the Sketch username rules apply to this User document."""
	if doc.get("user_type") != "Website User":
		return False
	if doc.name in SYSTEM_USERS:
		return False
	return any(row.role == SKETCH_ROLE for row in (doc.get("roles") or []))


def validate_username(doc, method=None) -> None:
	"""The `User.validate` hook. Sketch users only, see `in_scope`.

	Four jobs:
	1. Keep the username frozen after sign-up.
	2. Turn core's silent blanking of a colliding name into a readable throw.
	3. Enforce the Sketch format.
	4. Normalise the stored value to lowercase.
	"""
	if not in_scope(doc):
		return

	before = None if doc.is_new() else doc.get_doc_before_save()

	# 1. Frozen after sign-up. A collision on a later save also lands here,
	# because core blanks the field and the value then differs.
	if before is not None and before.get("username"):
		if normalise(doc.username) != normalise(before.username):
			frappe.throw(
				_("The username {0} cannot be changed.").format(before.username),
				title=_("Username Is Fixed"),
			)
		doc.username = normalise(doc.username)
		return

	# 2. Core blanked the value. For a Website User it says nothing at all.
	if not doc.username:
		if doc.is_new():
			frappe.throw(
				_("A username is required, and it may already be taken."),
				title=_("Invalid Username"),
			)
		return

	# 3 and 4.
	value = normalise(doc.username)
	check_format(value)

	if is_taken(value, exclude=doc.name):
		frappe.throw(
			_("The username {0} is already taken. Choose another.").format(value),
			title=_("Username Taken"),
		)

	doc.username = value


# ------------------------------------------------------------------ a username when there is none


def ensure_username(user: str) -> str:
	"""The user's username, given one first when they have none. Returns it.

	Every Prototype link is `/u/<username>/<slug>`, so a blank one makes a link that
	is a 404. Core leaves a new System User blank when its first name is taken
	(`User.validate_username`), and the Sketch rules above cover Sketch users only.
	The username comes from the email's local part, fitted to the Sketch rules, with
	-2, -3 and so on when it is taken or Sketch's rows still name it (`is_named`). A
	username that is already set is never changed.

	The caller holds the User row (`sketch.prototype.hold_room`), so two creates by the
	same person agree on one.
	"""
	current = frappe.db.get_value("User", user, ["username", "email"], as_dict=True)
	if not current or current.username:
		return current.username if current else ""

	value = free_username(username_from_email(current.email or user))
	# Not `doc.save()`: a username is all this writes, and `validate_username` above,
	# like core, refuses or blanks a username on save in ways that do not apply here.
	frappe.db.set_value("User", user, "username", value, update_modified=False)
	frappe.clear_cache(user=user)
	return value


def username_from_email(email: str) -> str:
	"""The email's local part as a username: lowercase, `[a-z0-9-]`, starts with a letter, at most 30."""
	local = (email or "").split("@", 1)[0].lower()
	value = re.sub(r"[^a-z0-9]+", "-", local)
	value = re.sub(r"^[^a-z]+", "", value)
	value = value[:USERNAME_MAX_LENGTH].strip("-")
	if len(value) < USERNAME_MIN_LENGTH:
		value = f"{value}-user" if value else "user"
	return value


def free_username(base: str) -> str:
	"""`base`, or `base-2`, `base-3` … cut to fit 30 characters, whichever nobody holds and Sketch never named."""
	value, n = base, 1
	while is_taken(value) or is_named(value):
		n += 1
		suffix = f"-{n}"
		value = base[: USERNAME_MAX_LENGTH - len(suffix)].rstrip("-") + suffix
	return value


def is_named(value: str) -> bool:
	"""True when a comment or a version still names this username (`comments.names`, `versions.names`).

	Such a name was a deleted person's. The account `ensure_username` gives it to may be older
	than those rows, and would be credited with them (`sharing.belongs`). A name picked at
	signup is never asked this: that account is newer than every such row.
	"""
	from sketch import comments, versions

	return comments.names(value) or versions.names(value)


# ------------------------------------------------------------------ delete and rename


def on_trash(doc, method=None) -> None:
	"""The `User.on_trash` hook: what of Sketch's points at the person goes before the row.

	Their token stops working at once. Their editor seats, read marks and likes go, and
	what they liked is counted again. These
	rows are cheap and roll back with the delete if core refuses it (a link
	elsewhere). Their Prototypes and comments wait for `after_delete`, past every check,
	because a Prototype's files go when its row does.

	Sketch Event rows stay: they are the site's log, trimmed on their own
	(`ignore_links_on_delete` in hooks.py).
	"""
	for token in frappe.get_all("Sketch Token", filters={"user": doc.name}, pluck="name"):
		delete_all_passwords_for("Sketch Token", token)
		frappe.db.delete("Sketch Token", {"name": token})

	frappe.db.delete("Sketch Prototype Editor", {"user": doc.name})
	frappe.db.delete("Sketch Seen", {"user": doc.name})
	likes.forget_user(doc.name)


def after_delete(doc, method=None) -> None:
	"""The `User.after_delete` hook: the person's Prototypes go, and their other comments lose their name.

	A Prototype goes with everything it holds (`SketchPrototype.on_trash`): versions,
	editors, comments, read marks, files and snapshots. Their comments on other people's
	Prototypes stay, shown as "Deleted user" (`sketch.comments.forget_author`), and so
	do the mentions of them (`forget_mentions`) and the versions they made as an editor
	(`sketch.versions.forget_author`). Their variants in other people's Prototypes move
	out of their folder and stay as suggestions by "Deleted user"
	(`sketch.variant_folders.move_out`). Nothing keeps their username after this, so a
	later account that takes it starts with none of their words, history, badges or files.

	A merge is no departure: core deletes the merged User row right after
	`after_rename`, while the person lives on as the one merged into. Their
	Prototypes stay for core's owner sweep to hand over, and nothing is forgotten.

	A delete flagged `erase` (the person's own, `sketch.account.delete`) leaves no copy
	of their Prototypes in Deleted Document either.
	"""
	from sketch import variant_folders

	if doc.name in (frappe.flags.sketch_merged_users or ()):
		frappe.flags.sketch_merged_users.discard(doc.name)
		return

	for name in frappe.get_all("Sketch Prototype", filters={"owner": doc.name}, pluck="name"):
		frappe.delete_doc(
			"Sketch Prototype",
			name,
			force=True,
			ignore_permissions=True,
			delete_permanently=bool(doc.flags.erase),
		)

	variant_folders.move_out(doc.username)
	forget_username(doc.username)


def forget_username(username: str, before=None) -> None:
	"""Nothing of Sketch's names `username` any more: its comments, mentions and editor versions read "Deleted user".

	With `before`, only the rows made before then: a username held now is the holder's
	from the moment their account was made (`sharing.holders`).
	"""
	from sketch import comments, versions

	comments.forget_author(username, before)
	comments.forget_mentions(username, before)
	versions.forget_author(username, before)


def before_rename(doc, method=None, old: str = "", new: str = "", merge: bool = False) -> None:
	"""The `User.before_rename` hook: on a merge, what the person merged into already holds wins.

	Core moves every Link from `old` to `new` before `after_rename`, and a token's `user`
	and an editor seat's and a like's (prototype, user) are unique, so the old person's copy
	would stop the merge with a duplicate-key error. Their other token stops working, and
	a like of the merged-into person's own Prototype goes, since nobody likes their own.
	"""
	if not merge:
		return

	if frappe.db.exists("Sketch Token", {"user": new}):
		for token in frappe.get_all("Sketch Token", filters={"user": old}, pluck="name"):
			delete_all_passwords_for("Sketch Token", token)
			frappe.db.delete("Sketch Token", {"name": token})

	held = frappe.get_all("Sketch Prototype Editor", filters={"user": new}, pluck="prototype")
	if held:
		frappe.db.delete("Sketch Prototype Editor", {"user": old, "prototype": ["in", held]})

	likes.drop_duplicates_on_merge(old, new)


def after_rename(doc, method=None, old: str = "", new: str = "", merge: bool = False) -> None:
	"""The `User.after_rename` hook: the token and the read marks move with the person.

	Core moves every Link to the new name, but the Sketch Token is named after its user
	(`field:user`) and its secret is stored under that name, and Sketch Seen keeps the
	email in a Data field. Without this the renamed person's agent gets a 401, Settings
	can neither show nor regenerate the token, and an account made later at the old email
	would sign in with the old token.

	On a merge, core deletes the old User row next; `after_delete` is told so. Their
	variants move into the folder of the person merged into (`variant_folders.move_to`).
	"""
	from sketch import agents, variant_folders

	if merge:
		frappe.flags.sketch_merged_users = (frappe.flags.sketch_merged_users or set()) | {old}
		# Core deletes the old row only after this hook, so its username is still there to read.
		was = frappe.db.get_value("User", old, "username")
		if was and was != doc.username:
			variant_folders.move_to(was, new)

	if frappe.db.exists("Sketch Token", old):
		# On a merge into someone with a token of their own, `before_rename` has dropped this one.
		agents.move(old, new)
		frappe.rename_doc("Sketch Token", old, new, force=True, show_alert=False)
		# `owner` is what the read rule and `SketchToken.validate` check. Core rewrites
		# owner fields later, in a background job (`User.after_rename`).
		frappe.db.set_value("Sketch Token", new, "owner", new, update_modified=False)
	else:
		# No token moves with them, so no agent of theirs can connect any more.
		agents.clear(old)

	_move_seen(old, new)


def _move_seen(old: str, new: str) -> None:
	"""Move the read marks of `old` to `new`. A mark `new` already holds wins (`unique_sketch_seen`)."""
	rows = frappe.get_all("Sketch Seen", filters={"user": old}, fields=["name", "prototype", "kind", "item"])
	if not rows:
		return

	held = {
		(r.prototype, r.kind, r.item)
		for r in frappe.get_all("Sketch Seen", filters={"user": new}, fields=["prototype", "kind", "item"])
	}
	clash = [r.name for r in rows if (r.prototype, r.kind, r.item) in held]
	if clash:
		frappe.db.delete("Sketch Seen", {"name": ["in", clash]})
	frappe.db.set_value("Sketch Seen", {"user": old}, "user", new, update_modified=False)
