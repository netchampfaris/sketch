# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Likes on public Prototypes: one row per person and Prototype, and the cached count beside it.

`like` and `unlike` are idempotent: a second like, or an unlike of nothing, answers the
same state and writes nothing. A double click that races past the read meets the unique
index on (prototype, user) and is answered the same way. Every change recounts the rows
into `Sketch Prototype.like_count` in the same transaction, so the count never drifts
from the rows.

Every write locks the Prototype's row first, so two people liking one Prototype at once
take turns, and each recount reads the rows the other committed. Without the lock the
later request counted from its own older snapshot and wrote a count one short.

Only a public Prototype takes a like, and never from its owner. A private one keeps its
likes: nothing here deletes a row when the switch goes off, and the count shows again
when it comes back on. While it is private only the owner sees the number (`visible`).

The rows go with the Prototype (`SketchPrototype.on_trash`) and with the person
(`sketch.user_hooks.on_trash`, through `forget_user`).
"""

import frappe
from frappe import _
from frappe.query_builder import DocType
from frappe.query_builder.functions import Count

from sketch import throttle

LIKE = "Sketch Prototype Like"
PROTOTYPE = "Sketch Prototype"

#: Likes and unlikes one person may send in a window. A person clicks; a loop does not stop.
TOGGLES_PER_WINDOW = 60
TOGGLE_WINDOW = 60

Like = DocType(LIKE)


def like(prototype: str) -> dict:
	"""Like `prototype` as the session user. The state after, `{"liked", "like_count"}`."""
	user = _actor()
	doc = _likeable(prototype, user)
	if not frappe.db.exists(LIKE, {"prototype": doc.name, "user": user}):
		# A double click's other request may get there first: the unique index keeps one row, and this one is a no-op.
		frappe.get_doc({"doctype": LIKE, "prototype": doc.name, "user": user}).insert(
			ignore_permissions=True, ignore_if_duplicate=True
		)
	return {"liked": True, "like_count": recount(doc.name)}


def unlike(prototype: str) -> dict:
	"""Take the session user's like off `prototype`. The state after, `{"liked", "like_count"}`."""
	user = _actor()
	doc = _likeable(prototype, user)
	frappe.db.delete(LIKE, {"prototype": doc.name, "user": user})
	return {"liked": False, "like_count": recount(doc.name)}


def recount(prototype: str) -> int:
	"""Write the true count of `prototype`'s likes into its cached field, and answer it. Its row is locked first."""
	# A locking read: it sees what other requests committed, not this transaction's older snapshot.
	count = len(
		frappe.qb.get_query(LIKE, filters={"prototype": prototype}, fields=["name"], for_update=True).run(
			pluck=True
		)
	)
	# Not `modified`: a like is no edit, and the gallery and the feed must not move for it.
	frappe.db.set_value(PROTOTYPE, prototype, "like_count", count, update_modified=False)
	return count


def visible(doc, user: str) -> bool:
	"""Whether `user` sees `doc`'s heart: anyone on a public Prototype, and its owner always."""
	return bool(doc.is_public) or doc.owner == user


def state(doc, user: str) -> dict | None:
	"""The heart's state for `user` on `doc`, or None when they must not see it."""
	if not visible(doc, user):
		return None
	return {
		"like_count": int(doc.like_count or 0),
		"liked": user != "Guest" and bool(frappe.db.exists(LIKE, {"prototype": doc.name, "user": user})),
		"own": doc.owner == user,
	}


def liked_among(prototypes: list[str], user: str) -> set[str]:
	"""Which of `prototypes` `user` likes, in one read. A Guest likes nothing."""
	if user == "Guest" or not prototypes:
		return set()
	return set(
		frappe.get_all(
			LIKE,
			filters={"user": user, "prototype": ["in", prototypes]},
			pluck="prototype",
			limit_page_length=0,
		)
	)


def forget_user(user: str) -> None:
	"""Remove every like `user` gave, and recount what they had liked. Their account is going."""
	liked = frappe.get_all(LIKE, filters={"user": user}, pluck="prototype", limit_page_length=0)
	for prototype in sorted(set(liked)):
		_remove(prototype, user)


def drop_duplicates_on_merge(old: str, new: str) -> None:
	"""Before `old` merges into `new`: their likes of the same Prototype, and their likes of `new`'s own, go.

	Core moves every Link from `old` to `new`, and (prototype, user) is unique.
	"""
	held = frappe.get_all(LIKE, filters={"user": new}, pluck="prototype", limit_page_length=0)
	owned = frappe.get_all(PROTOTYPE, filters={"owner": new}, pluck="name", limit_page_length=0)
	clash = set(held) | set(owned)
	if not clash:
		return
	gone = frappe.get_all(
		LIKE, filters={"user": old, "prototype": ["in", list(clash)]}, pluck="prototype", limit_page_length=0
	)
	for prototype in sorted(set(gone)):
		_remove(prototype, old)


def _remove(prototype: str, user: str) -> None:
	"""Take `user`'s like off `prototype` and recount, the Prototype's row locked first like every other write."""
	_lock(prototype)
	frappe.db.delete(LIKE, {"prototype": prototype, "user": user})
	recount(prototype)


def _lock(prototype: str):
	"""Lock the Prototype's row for this transaction, and read it as committed."""
	return frappe.db.get_value(
		PROTOTYPE, prototype, ["name", "owner", "is_public"], as_dict=True, for_update=True
	)


def recent_counts(since) -> object:
	"""A correlated subquery: each feed row's likes since `since`, for the Popular order (`sketch/feed.py`)."""
	Prototype = DocType(PROTOTYPE)
	return (
		frappe.qb.from_(Like)
		.select(Count(Like.name))
		.where(Like.prototype == Prototype.name)
		.where(Like.creation >= since)
	)


def _actor() -> str:
	"""The session user, under the per-person limit. Guests never get here (`frappe.whitelist`), but say so anyway."""
	user = frappe.session.user
	if user == "Guest":
		frappe.throw(_("Sign in to like a prototype."), frappe.PermissionError)
	if not throttle.allow(f"likes|{user}", TOGGLES_PER_WINDOW, TOGGLE_WINDOW):
		frappe.throw(_("Too many likes at once. Try again in a minute."), frappe.RateLimitExceededError)
	return user


def _likeable(prototype: str, user: str):
	"""The public Prototype `prototype`, when `user` may like it.

	Anything not public is "not found", never "forbidden": a 403 would confirm a private
	Prototype exists. The owner is refused in words, because their heart says why.
	"""
	row = _lock(prototype) if prototype else None
	if not row or not row.is_public:
		raise frappe.DoesNotExistError(_("No such prototype"))
	if row.owner == user:
		frappe.throw(_("You can't like your own prototype."), frappe.PermissionError)
	return row
