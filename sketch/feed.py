# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""The public feed's queries: one batch of public Prototypes, newest first or most liked lately.

Keyset paging, not offset. The sort key is (`tree_modified`, `creation`,
`name`), all descending, and the cursor is the last row's key. A Prototype
that is published or edited while someone scrolls sorts above the cursor, so
it can never repeat a card further down or push one out of the next batch.

Both indexes the query reads are in the controller's `on_doctype_update`.

Popular (`popular_batch`) pages by offset instead. Its order is a count that moves
under the reader as people like things, so no cursor can hold it still: a card
that climbs may show twice, and the screen drops the second (`feed.ts`).

`is_public` is the whole permission check, as it always was here: it is set
in this file and never taken from the caller. A row whose owner has no
username is left out in SQL, because `/u/<username>/<slug>` is the only
address a Prototype has, and a batch filtered after the query would come back
short.
"""

import json

import frappe
from frappe.query_builder import DocType, Field
from frappe.query_builder.functions import Count
from frappe.utils import add_days, get_datetime, now_datetime

from sketch import likes

#: The batch the feed asks for, and the most one call returns.
DEFAULT_LIMIT = 24
MAX_LIMIT = 48

#: A title is a Data field, 140 characters. A longer search matches nothing.
MAX_SEARCH = 140

#: The Popular tab counts the likes of this many days back.
POPULAR_DAYS = 14

#: The feed's two orders: `?sort=` on the screen, `sort` on the API.
NEWEST = "newest"
POPULAR = "popular"

Prototype = DocType("Sketch Prototype")
User = DocType("User")


def batch(limit: int, cursor: str, search: str, owner: str) -> tuple[list[dict], str | None]:
	"""One batch of public rows after `cursor`, and the cursor for the next, or None at the end."""
	limit = min(max(int(limit or DEFAULT_LIMIT), 1), MAX_LIMIT)
	query = _public().select(
		Prototype.name,
		Prototype.title,
		Prototype.slug,
		Prototype.owner,
		Prototype.creation,
		Prototype.tree_modified,
		Prototype.like_count,
		User.username,
		User.full_name,
		User.user_image,
	)
	query = _filtered(query, search, owner)
	if cursor:
		query = query.where(_after(*_parse_cursor(cursor)))

	rows = (
		query.orderby(Prototype.tree_modified, order=frappe.qb.desc)
		.orderby(Prototype.creation, order=frappe.qb.desc)
		.orderby(Prototype.name, order=frappe.qb.desc)
		.limit(limit + 1)
		.run(as_dict=True)
	)
	more = len(rows) > limit
	rows = rows[:limit]
	return rows, (_cursor_of(rows[-1]) if more else None)


def popular_batch(limit: int, cursor: str, search: str, owner: str) -> tuple[list[dict], str | None]:
	"""One batch of liked public rows, most liked in the last `POPULAR_DAYS` first, and the next offset.

	Ties go to the most likes of all time, then to the Newest tab's own order. A Prototype
	nobody likes is left out: Popular is the work people chose.
	"""
	limit = min(max(int(limit or DEFAULT_LIMIT), 1), MAX_LIMIT)
	offset = _parse_offset(cursor)
	recent = likes.recent_counts(add_days(now_datetime(), -POPULAR_DAYS)).as_("recent_likes")
	query = _public().select(
		Prototype.name,
		Prototype.title,
		Prototype.slug,
		Prototype.owner,
		Prototype.creation,
		Prototype.tree_modified,
		Prototype.like_count,
		User.username,
		User.full_name,
		User.user_image,
		recent,
	)
	rows = (
		_filtered(query, search, owner)
		.where(Prototype.like_count > 0)
		.orderby(Field("recent_likes"), order=frappe.qb.desc)
		.orderby(Prototype.like_count, order=frappe.qb.desc)
		.orderby(Prototype.tree_modified, order=frappe.qb.desc)
		.orderby(Prototype.creation, order=frappe.qb.desc)
		.orderby(Prototype.name, order=frappe.qb.desc)
		.limit(limit + 1)
		.offset(offset)
		.run(as_dict=True)
	)
	more = len(rows) > limit
	return rows[:limit], (str(offset + limit) if more else None)


def owners() -> list[dict]:
	"""Everyone with something public, and how many each has: true totals, not a loaded count."""
	rows = (
		_public()
		.select(User.username, User.full_name, User.user_image, Count(Prototype.name).as_("count"))
		.groupby(User.username, User.full_name, User.user_image)
		.run(as_dict=True)
	)
	return sorted(
		(
			{
				"username": row.username,
				"full_name": row.full_name or row.username,
				"user_image": row.user_image or "",
				"count": row.count,
			}
			for row in rows
		),
		key=lambda one: (-one["count"], one["full_name"]),
	)


def _public():
	"""Public Prototypes joined to an owner who has a username."""
	return (
		frappe.qb.from_(Prototype)
		.join(User)
		.on(User.name == Prototype.owner)
		.where(Prototype.is_public == 1)
		.where(User.username.isnotnull())
		.where(User.username != "")
	)


def _filtered(query, search: str, owner: str):
	search = (search or "").strip()
	if len(search) > MAX_SEARCH:
		frappe.throw(frappe._("Search is too long"), frappe.ValidationError)
	if search:
		escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
		query = query.where(Prototype.title.like(f"%{escaped}%"))
	if owner:
		query = query.where(User.username == owner)
	return query


def _after(modified, creation, name):
	"""Rows that sort after the cursor's row, in the feed's descending order."""
	return (Prototype.tree_modified < modified) | (
		(Prototype.tree_modified == modified)
		& ((Prototype.creation < creation) | ((Prototype.creation == creation) & (Prototype.name < name)))
	)


def _cursor_of(row) -> str:
	return json.dumps([str(row.tree_modified), str(row.creation), row.name])


def _parse_offset(cursor: str) -> int:
	"""A Popular cursor: the count of rows already sent, as digits. Anything else is refused."""
	if not cursor:
		return 0
	if not cursor.isdigit():
		frappe.throw(frappe._("Invalid cursor"), frappe.ValidationError)
	return int(cursor)


def _parse_cursor(cursor: str) -> tuple:
	"""The three parts of a cursor this module wrote. Anything else is refused, never guessed at."""
	try:
		modified, creation, name = json.loads(cursor)
		if not all(isinstance(part, str) and part for part in (modified, creation, name)):
			raise ValueError
		return get_datetime(modified), get_datetime(creation), name
	except (ValueError, TypeError):
		frappe.throw(frappe._("Invalid cursor"), frappe.ValidationError)
