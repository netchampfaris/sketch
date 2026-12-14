# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Forget the usernames of people deleted before `User.after_delete` did it.

A comment's author, a mention and an editor's version name a person by username.
Once that person is deleted the username is free, and a later account that takes it
would be shown as the author, get the mentions and read the versions. Every username
these rows name that no account holds now goes the way `sketch.user_hooks.after_delete`
sends a deleted person's: "Deleted user".
"""

import frappe

from sketch import badges, comments, versions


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
	held = set(frappe.get_all("User", filters={"username": ["in", list(named) or [""]]}, pluck="username"))
	for username in sorted(named - held):
		comments.forget_author(username)
		comments.forget_mentions(username)
		versions.forget_author(username)
