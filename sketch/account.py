# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""A person deletes their own Sketch account.

`preview` says what goes and what stays, for the confirm dialog. `delete` checks
who asks and the typed username, then deletes the User row. The cleanup is the
one an admin's delete runs (`sketch.user_hooks.on_trash` and `after_delete`):

- their Prototypes go with everything in them, shared ones too;
- their token, editor seats, read marks and agents go;
- their comments on other people's Prototypes stay, by "Deleted user";
- their variants on other people's Prototypes stay, by "Deleted user"
  (`sketch.variant_folders.move_out`), adopted ones too.

The User row goes, not a disabled copy: sign-in finds a person by email
(`frappe.utils.oauth.get_user_record`), so only a row that no longer holds the email
lets the next GitHub sign-in make a fresh account. The GitHub link is a child row and
goes with it, and so does the photo they uploaded, a File attached to the row. The
delete is permanent: no copy of the row lands in Deleted Document.

A row that other records still point at (a Desk user's dashboard settings, say) cannot
be deleted. Then the same cleanup runs by hand, and the row stays: disabled, stripped
of their name, photo, username and GitHub link, and renamed to a `deleted-user-`
address, as core's personal data deletion does it (`_retire`).

All of it runs in this request and its one transaction. Core's `User.on_trash`
signs out the session that asks; every other session goes right after.
"""

import frappe
from frappe import _
from frappe.model.rename_doc import rename_doc
from frappe.sessions import clear_sessions
from frappe.utils.password import delete_all_passwords_for

from sketch import comments, sharing, user_hooks, variant_folders

USER = "User"
SYSTEM_MANAGER = "System Manager"
SAVEPOINT = "sketch_delete_account"
#: Where a kept row's email goes. `.invalid` is reserved: no mail ever reaches it.
ANON_DOMAIN = "deleted.invalid"
#: The fields of a kept row that could say who it was.
ANON_BLANK = (
	"username",
	"middle_name",
	"last_name",
	"user_image",
	"banner_image",
	"bio",
	"location",
	"phone",
	"mobile_no",
	"birth_date",
	"gender",
	"interest",
	"api_key",
)


def preview(user: str) -> dict:
	"""What deleting this account removes, and what of theirs stays on other people's Prototypes."""
	check_can_delete(user)
	username = _username(user)
	owned = frappe.get_all(sharing.PROTOTYPE, filters={"owner": user}, pluck="name", limit_page_length=0)
	guests = _guests(owned, user)

	return {
		"username": username,
		"prototypes": len(owned),
		"shared_prototypes": len({row.prototype for row in guests}),
		"shared_people": len({row.user for row in guests}),
		"comments_elsewhere": _comments_elsewhere(username, owned),
		"variants_elsewhere": _variants_elsewhere(user, username, owned),
	}


def delete(user: str, confirm: str) -> None:
	"""Delete this person's account, once they typed their username. Signs them out everywhere."""
	check_can_delete(user)
	username = _username(user)
	if confirm not in (username, f"@{username}"):
		frappe.throw(_("Type your username, {0}, to confirm.").format(username), frappe.ValidationError)

	frappe.db.savepoint(SAVEPOINT)
	said = len(frappe.local.message_log)
	try:
		frappe.delete_doc(USER, user, ignore_permissions=True, delete_permanently=True, flags={"erase": True})
	except frappe.LinkExistsError:
		# Core refuses before anything leaves for good: `after_delete` and the files come later.
		frappe.db.rollback(save_point=SAVEPOINT)
		# Its refusal is no news to them: the account goes all the same.
		del frappe.local.message_log[said:]
		_retire(user)

	# Core signed out this session only (`User.on_trash`). Other devices go too.
	clear_sessions(user, force=True)


def _username(user: str) -> str:
	"""Their username, the one they type to confirm. A Desk user who never made a Prototype gets one now."""
	username = sharing.username_of(user)
	if username:
		return username

	# A GET request commits only when asked to, and the dialog asks them to type this name.
	frappe.local.flags.commit = True
	return user_hooks.ensure_username(user)


def _retire(user: str) -> None:
	"""The cleanup a delete runs, for a row other records keep: the row stays, disabled and nameless.

	The `on_trash` and `after_delete` a delete runs run here too, core's and every app's,
	so their rows go the same way. The row then loses all that says who it was, and its
	name, the email, moves to a `deleted-user-` address, so a later GitHub sign-in makes a
	fresh account. The rename's own trail (its "renamed from" comment, the row's versions)
	goes too.
	"""
	doc = frappe.get_doc(USER, user)
	doc.flags.erase = True
	doc.run_method("on_trash")

	anon = f"deleted-user-{frappe.generate_hash(length=12)}@{ANON_DOMAIN}"
	# Not `frappe.rename_doc`: it checks that the person may rename a User row, and they may not.
	rename_doc(doctype=USER, old=user, new=anon, force=True, ignore_permissions=True, show_alert=False)
	# Past every check that can refuse: their Prototypes' files go from here on. `doc` keeps
	# the old name, which their Prototypes' owner field still holds.
	doc.run_method("after_delete")

	for name in (user, anon):
		frappe.db.delete("Comment", {"reference_doctype": USER, "reference_name": name})
		frappe.db.delete("Version", {"ref_doctype": USER, "docname": name})

	photos = frappe.get_all(
		"File",
		filters={"attached_to_doctype": USER, "attached_to_name": ["in", [user, anon]]},
		pluck="name",
	)
	for photo in photos:
		frappe.delete_doc("File", photo, ignore_permissions=True, delete_permanently=True)
	frappe.db.delete("User Social Login", {"parenttype": USER, "parent": anon})
	# Its password and API secret: a delete drops them with the row.
	delete_all_passwords_for(USER, anon)

	meta = frappe.get_meta(USER)
	blank = {field: None for field in ANON_BLANK if meta.has_field(field)}
	label = sharing.deleted_person()["name"]
	gone = {"enabled": 0, "email": anon, "first_name": label, "full_name": label}
	frappe.db.set_value(USER, anon, {**blank, **gone}, update_modified=False)
	frappe.clear_cache(user=anon)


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


def _variants_elsewhere(user: str, username: str, owned: list[str]) -> int:
	"""Their variants on other people's Prototypes, adopted ones too: all of them stay.

	Read from the trees that hold a folder of theirs (`variant_folders.holding`, a seat
	or not) and the ones they are invited to now. A variant an owner adopted and then
	took them off of, with no folder left, is not counted: no index says where it is
	short of reading every registry.
	"""
	if not username:
		return 0

	places = (set(variant_folders.holding(username)) | set(sharing.shared_with(user))) - set(owned)
	return variant_folders.count(username, sorted(places))
