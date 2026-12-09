# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Taking a Prototype off your own Shared list, until something new is for you.

The Shared tab lists every Prototype you were invited to or talked on (decision 43), so one
test comment on someone else's Prototype kept it there for good. "Remove from Shared" hides
the card from this person's All and Shared lists. It changes nothing else: no access, no
comments, and the owner is not told.

The removal is kept on the server beside what a person has seen (`Sketch Seen`, kind
"Removed", seen_at the moment they removed it), so it holds across reloads and devices.

It comes back on its own when, after the removal, something is for this person:

- somebody else mentions them,
- somebody else replies in a thread they are in (wrote in, or were mentioned in),
- the owner invites them (again).

Nothing else brings it back: comments by others in other threads, new variants, edits.
Undo deletes the row, and so does the first list read that finds the card back.
"""

from datetime import datetime

import frappe

from sketch import badges, sharing


def remove(name: str, user: str) -> None:
	"""Hide this Prototype from this person's Shared list, from now on."""
	_check(name, user)
	badges.record(name, user, *badges.REMOVED, frappe.utils.now_datetime())


def restore(name: str, user: str) -> None:
	"""Undo: put it back on the list."""
	_check(name, user)
	_forget(name, user)


def _check(name: str, user: str) -> None:
	"""Only somebody who can open a Prototype they do not own has it on a Shared list."""
	if not user or user == "Guest" or not sharing.can_view(name, user) or sharing.owner_of(name) == user:
		# `throw`, not `raise`: the page posts with `call()`, which only shows a message the server printed.
		frappe.throw(frappe._("Prototype not found"), frappe.DoesNotExistError)


def visible(names: list[str], user: str) -> list[str]:
	"""These Prototype ids, without the ones this person removed and nothing has brought back. Order kept."""
	if not names:
		return names

	kind, item = badges.REMOVED
	removed = dict(
		frappe.get_all(
			badges.SEEN,
			filters={"user": user, "kind": kind, "item": item, "prototype": ["in", names]},
			fields=["prototype", "seen_at"],
			as_list=True,
			limit_page_length=0,
		)
	)
	if not removed:
		return names

	username = sharing.username_of(user)
	back = {name for name, at in removed.items() if _brought_back(name, user, username, at)}
	if back and not frappe.flags.read_only:
		_forget_returned({name: removed[name] for name in back}, user)

	return [name for name in names if name not in removed or name in back]


def _forget_returned(rows: dict[str, datetime], user: str) -> None:
	"""Drop the rows of cards that came back, so later reads skip the check. One statement, in a fixed order, so the
	page's two list reads cannot deadlock. Only rows as old as the ones read: a removal made since stays."""
	kind, item = badges.REMOVED
	frappe.db.delete(
		badges.SEEN,
		{
			"user": user,
			"kind": kind,
			"item": item,
			"prototype": ["in", sorted(rows)],
			"seen_at": ["<=", max(rows.values())],
		},
	)
	# The lists are GET requests, which Frappe rolls back unless told to commit. Only a read that brought a card back
	# writes.
	frappe.flags.commit = True


def _forget(name: str, user: str) -> None:
	kind, item = badges.REMOVED
	frappe.db.delete(badges.SEEN, {"prototype": name, "user": user, "kind": kind, "item": item})


def _brought_back(name: str, user: str, username: str, since) -> bool:
	"""Has anything for this person happened on this Prototype after `since`?"""
	invited = frappe.db.get_value(sharing.EDITOR, {"prototype": name, "user": user}, "creation")
	if invited and invited > since:
		return True

	if not username:
		return False

	rows = badges.comment_rows(name)
	mine = {r.thread or r.name for r in rows if r.author == username or username in badges.mentions(r)}
	for row in rows:
		if row.creation <= since or row.author == username:
			continue

		if username in badges.mentions(row):
			return True

		if row.thread and row.thread in mine:
			return True

	return False
