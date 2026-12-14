# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Forget the usernames of people deleted before `User.after_delete` did it.

A comment's author, a mention and an editor's version name a person by username.
Once that person is deleted the username is free, and a later account that takes it
would be shown as the author, get the mentions and read the versions. Every username
these rows name that no account holds now goes the way `sketch.user_hooks.after_delete`
sends a deleted person's: "Deleted user". A username an account holds now is that
account's from the moment it was made (`sharing.holders`), so its rows made before
then were a deleted person's, and go the same way.

It runs before `give_prototype_owners_a_username`, which may hand a deleted person's
old username to an owner who had none.
"""

import frappe

from sketch import badges, comments, sharing, versions
from sketch.user_hooks import forget_username


def execute():
	named = set(frappe.get_all(comments.COMMENT, pluck="author", distinct=True))
	named |= set(
		frappe.get_all(versions.VERSION, filters={"author": ["is", "set"]}, pluck="author", distinct=True)
	)
	for row in frappe.get_all(
		comments.COMMENT,
		filters={"mentions": ["not in", ["", "[]"]]},
		fields=["mentions"],
		limit_page_length=0,
	):
		named.update(badges.mentions(row))

	named -= {"", None, comments.DELETED_AUTHOR}
	held = sharing.holders(named)
	for username in sorted(named):
		forget_username(username, before=held.get(username))
