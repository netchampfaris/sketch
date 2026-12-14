# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""A person deletes their own Sketch account.

`preview` says what goes and what stays, for the confirm dialog. `delete` checks
who asks and the typed username, then deletes the User row. The cleanup is the
one an admin's delete runs (`sketch.user_hooks.on_trash` and `after_delete`):

- their Prototypes go with everything in them, shared ones too;
- their token, editor seats and read marks go;
- their comments on other people's Prototypes stay, by "Deleted user";
- their variants on other people's Prototypes stay, by "Deleted user"
  (`sketch.variant_folders.move_out`), adopted ones too.

The User row goes, not a disabled copy: sign-in finds a person by email
(`frappe.utils.oauth.get_user_record`), so only a deleted row lets the next GitHub
sign-in make a fresh account. The GitHub link is a child row and goes with it, and
so does the photo they uploaded, a File attached to the row. The delete is
permanent: no copy of the row lands in Deleted Document.

All of it runs in this request and its one transaction. Core's `User.on_trash`
signs out the session that asks; every other session goes right after.
"""

import frappe
from frappe import _
from frappe.sessions import clear_sessions

from sketch import comments, sharing

USER = "User"
SYSTEM_MANAGER = "System Manager"


def preview(user: str) -> dict:
	"""What deleting this account removes, and what of theirs stays on other people's Prototypes."""
	check_can_delete(user)
	username = sharing.username_of(user)
	owned = frappe.get_all(sharing.PROTOTYPE, filters={"owner": user}, pluck="name", limit_page_length=0)
	guests = _guests(owned, user)
	variants, adopted = _variants_elsewhere(user, username, owned)

	return {
		"username": username,
		"prototypes": len(owned),
		"shared_prototypes": len({row.prototype for row in guests}),
		"shared_people": len({row.user for row in guests}),
		"comments_elsewhere": _comments_elsewhere(username, owned),
		"variants_elsewhere": variants,
		"adopted_variants_elsewhere": adopted,
	}


def delete(user: str, confirm: str) -> None:
	"""Delete this person's account, once they typed their username. Signs them out everywhere."""
	check_can_delete(user)
	username = sharing.username_of(user)
	if not username or confirm not in (username, f"@{username}"):
		frappe.throw(_("Type your username, {0}, to confirm.").format(username), frappe.ValidationError)

	frappe.delete_doc(USER, user, ignore_permissions=True, delete_permanently=True, flags={"erase": True})
	# Core signed out this session only (`User.on_trash`). Other devices go too.
	clear_sessions(user, force=True)


def check_can_delete(user: str) -> None:
	"""Refuse a Guest, Administrator, and the last System Manager. Raises `frappe.PermissionError`."""
	if not user or user == "Guest":
		frappe.throw(_("Sign in to delete your account."), frappe.PermissionError)

	if user == "Administrator":
		frappe.throw(_("The Administrator account can't be deleted."), frappe.PermissionError)

	if SYSTEM_MANAGER in frappe.get_roles(user) and not other_system_managers(user):
		frappe.throw(
			_("You're the only System Manager. Make someone else a System Manager first."),
			frappe.PermissionError,
		)


def other_system_managers(user: str) -> list[str]:
	"""Enabled people other than this one, and other than Administrator, who hold System Manager."""
	holders = frappe.get_all(
		"Has Role",
		filters={"role": SYSTEM_MANAGER, "parenttype": USER, "parent": ["not in", [user, "Administrator"]]},
		pluck="parent",
		distinct=True,
	)
	if not holders:
		return []
	return frappe.get_all(USER, filters={"name": ["in", holders], "enabled": 1}, pluck="name")


def _guests(owned: list[str], user: str) -> list:
	"""The editor rows on this person's Prototypes: who loses access, and where."""
	if not owned:
		return []

	return frappe.get_all(
		sharing.EDITOR,
		filters={"prototype": ["in", owned], "user": ["!=", user]},
		fields=["prototype", "user"],
		limit_page_length=0,
	)


def _comments_elsewhere(username: str, owned: list[str]) -> int:
	"""Their comments and replies on Prototypes they do not own."""
	if not username:
		return 0

	filters = {"author": username}
	if owned:
		filters["prototype"] = ["not in", owned]
	return frappe.db.count(comments.COMMENT, filters)


def _variants_elsewhere(user: str, username: str, owned: list[str]) -> tuple[int, int]:
	"""(their variants on other people's Prototypes, how many of those the owner adopted).

	Read from the trees that hold a folder of theirs (`variant_folders.holding`, a seat
	or not) and the ones they are invited to now. A variant an owner adopted and then
	took them off of, with no folder left, is not counted: no index says where it is
	short of reading every registry.
	"""
	from sketch import editor_variants, prototype_files, variant_folders

	if not username:
		return 0, 0

	own_folder = sharing.folder(username)
	places = (set(variant_folders.holding(username)) | set(sharing.shared_with(user))) - set(owned)
	variants = adopted = 0
	for name in places:
		paths = [row["path"] for row in prototype_files.list_files(name)]
		variants += sum(1 for path in paths if path.startswith(own_folder) and path.endswith(".vue"))
		# Only a registry that exists: reading a missing one leaves its error in the response's messages.
		if sharing.ADOPTED_FILE in paths:
			adopted += sum(
				1
				for entry in editor_variants.read_registry(name).values()
				if isinstance(entry, dict) and entry.get("author") == username
			)

	return variants + adopted, adopted
