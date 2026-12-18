# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Comments: conversations between people, pinned to an element of a live Prototype.

They are not notes. Notes and tweaks are the owner's instructions to their own
agent (sketch/annotations.py); a comment is somebody's words to somebody else,
and nothing here is ever handed to an agent unless the owner copies one into
their notes (`note_draft`, which saves nothing: the owner edits the draft and saves it).

Each comment is one `Sketch Comment` row: the first comment of a thread carries
the anchor and the resolved mark, a reply points at it through `thread`. Every
write names one row (create, reply, edit, delete, resolve), so a page that has
been open for a day can only ever do what its person could do now. It cannot
bring a deleted comment back, because there is no whole-set save to bring it
back with. The one way back is Undo (`restore`): for a few minutes after a
delete the server holds the deleted rows, for the person who deleted them only,
and puts them back once.

The writer is the Viewer's shell, Sketch's own page around the Prototype's
frame (sketch/viewer.py), calling `sketch.viewer_api` with the reader's
session. The frame runs the Prototype's own JavaScript, and a fork means that
code is a stranger's, so it holds no credential and can call none of these.
Who is speaking comes from the session, and the server checks that person and
the Prototype's visibility again on every call (`actor`). The text is stored as
sent and shown only as escaped text.

`name` is always the Prototype's hash primary key, never its slug.
"""

import json
import math
import re
from dataclasses import dataclass
from zoneinfo import ZoneInfo

import frappe

from sketch import badges, sharing

PROTOTYPE = "Sketch Prototype"
COMMENT = "Sketch Comment"

#: One comment or reply.
MAX_TEXT_BYTES = 4 * 1024
#: How many threads one person may start on one Prototype.
MAX_THREADS = 200
#: How many replies one thread keeps, all authors together.
MAX_REPLIES = 500
#: How many people one comment may mention.
MAX_MENTIONS = 10
#: A mention as stored in the text: the person's Sketch username, never their name or email.
MENTION = re.compile(r"@\[([a-z][a-z0-9-]{2,29})\]")
#: The anchor describes one spot on the page; it is small.
MAX_ANCHOR_BYTES = 8 * 1024
#: How long a delete can be undone. The toast offers Undo for 8 seconds; this is the server's margin.
UNDO_TTL_SECONDS = 10 * 60
#: How many threads one "Delete resolved" may name besides the resolved ones (threads on tiles that have gone).
MAX_DELETE_ALSO = 200

#: Strings in an anchor, and how long each may be.
ANCHOR_TEXT = {
	"route": 512,
	"viewport": 32,
	"selector": 1024,
	"component": 200,
	"file": 300,
	"element": 300,
	"text": 300,
	"state": 200,
}


#: What finds a tile pin's element again besides its selector, and how long each may be.
TARGET_TEXT = {"tag": 40, "text": 300, "label": 300}

#: The Demo picks a live-page comment was made on: one entry per variant set or page state.
PICK_KINDS = ("set", "state")
#: Strings in a pick, and how long each may be.
PICK_TEXT = {"path": 512, "key": 200, "label": 200, "option": 200, "optionLabel": 200}
MAX_PICKS = 24

#: The way back to an element inside something that closes (a popover, a section, a tab): one step per control that
#: opened it, outermost first, and how it shows it is open (runtime/shared/protocol.ts RevealStep).
#: `press` is a plain control seen opening a floating layer: it keeps its words, which must agree before it is pressed.
REVEAL_KINDS = ("expanded", "tab", "details", "press")
MAX_REVEAL = 6

#: What a canvas tile is: a variant option, a page state, or a page's default.
TILE_KINDS = ("set", "state", "default")
#: Strings that name a tile in plain words, and how long each may be.
TILE_TEXT = {
	"view": 200,
	"page": 200,
	"group": 200,
	"groupKey": 200,
	"option": 200,
	"optionLabel": 200,
}


class CommentTooLarge(frappe.ValidationError):
	"""A comment over 4 KB. Served as 413."""

	http_status_code = 413


class TooManyThreads(frappe.ValidationError):
	"""A person at their thread limit on this Prototype. Served as 429."""

	http_status_code = 429


@dataclass(frozen=True)
class Actor:
	"""Who is commenting, and whether they own the Prototype."""

	username: str
	user: str
	is_owner: bool


# --------------------------------------------------------------------- access


def commenter(name: str, username: str, user: str) -> Actor:
	"""The signed-in `user` (`username`) as a commenter on Prototype `name`. Anyone who may not see it is a 404.

	The Prototype is read again on every call: an owner who makes it private closes the door at once.
	"""
	owner = frappe.db.get_value(PROTOTYPE, name, "owner")
	if not owner or not sharing.can_view(name, user):
		raise frappe.DoesNotExistError

	return Actor(username, user, owner == user)


def can_see(name: str, user: str) -> bool:
	"""Whether this user may read and write comments on the Prototype.

	On a public Prototype, anyone signed in. On a private one, the owner and the people invited.
	"""
	return user != "Guest" and sharing.can_view(name, user)


# ---------------------------------------------------------------------- reads


def open_count(name: str) -> int:
	"""How many threads are still unresolved."""
	return frappe.db.count(COMMENT, {"prototype": name, "thread": ["is", "not set"], "resolved": 0})


def full_names(usernames) -> dict:
	"""Each person's full name by username, the username itself when they have none.

	It is sent as plain text and shown as escaped text, like the words of a comment.
	"""
	names = {u for u in usernames if u}
	if not names:
		return {}

	found = sharing.people(names, disabled=True)
	return {u: found[u]["name"] if u in found else u for u in names}


def without_access(name: str, usernames) -> set:
	"""Of these usernames, who cannot open the Prototype now: nobody while it is public, else everyone but the owner and the editors.

	Their comments stay for the owner and the editors to read (decision 46), marked so.
	"""
	row = frappe.db.get_value(PROTOTYPE, name, ["owner", "is_public"], as_dict=True)
	if not row or row.is_public:
		return set()

	allowed = {sharing.username_of(row.owner), *(e["username"] for e in sharing.editors(name))}
	return {u for u in usernames if u and u not in allowed}


def outsiders(name: str) -> list[dict]:
	"""The people who commented here and are neither the owner nor an editor, first to comment first: [{username, full_name}].

	They keep their access only while the Prototype is public, so the Share dialog names them when the owner turns the link off.
	"""
	authors = list(
		dict.fromkeys(
			frappe.get_all(
				COMMENT, filters={"prototype": name}, pluck="author", order_by="creation asc, name asc", limit_page_length=0
			)
		)
	)
	owner = sharing.username_of(sharing.owner_of(name) or "")
	editors = {e["username"] for e in sharing.editors(name)}
	names = full_names(authors)
	return [
		{"username": u, "full_name": names[u]}
		for u in authors
		if u != owner and u not in editors and u != sharing.DELETED_AUTHOR
	]


def conversations(username: str, user: str) -> list[str]:
	"""The Prototypes this person commented on or was mentioned in, newest talk first.

	Only ones they neither own nor edit and can still open: those have a card of their own.
	"""
	if not username:
		return []

	rows = frappe.get_all(
		COMMENT,
		or_filters=[["author", "=", username], ["mentions", "like", f'%"{username}"%']],
		fields=["prototype"],
		order_by="creation desc, name desc",
		limit_page_length=0,
	)
	found = []
	for prototype in dict.fromkeys(row.prototype for row in rows):
		owner = sharing.owner_of(prototype)
		if owner and owner != user and not sharing.is_editor(prototype, user) and sharing.can_view(prototype, user):
			found.append(prototype)

	return found


def list_threads(name: str) -> list[dict]:
	"""Every thread with its replies, oldest reply first. The page sorts threads.

	Each comment carries `name`, its author's full name, so a page never has to guess it.
	"""
	rows = frappe.get_all(
		COMMENT,
		filters={"prototype": name},
		fields=["name", "thread", "author", "text", "anchor", "resolved", "edited", "creation"],
		order_by="creation asc, name asc",
		limit_page_length=0,
	)
	names = full_names(row.author for row in rows)
	gone = without_access(name, {row.author for row in rows})
	threads, by_id = [], {}
	for row in rows:
		if not row.thread:
			thread = {
				"id": row.name,
				"author": row.author,
				"name": names[row.author],
				"text": row.text or "",
				"ts": _ts(row.creation),
				"edited": bool(row.edited),
				"resolved": bool(row.resolved),
				"noAccess": row.author in gone,
				"anchor": _load(row.anchor),
				"replies": [],
			}
			threads.append(thread)
			by_id[row.name] = thread

	for row in rows:
		parent = by_id.get(row.thread) if row.thread else None
		if parent:
			parent["replies"].append(
				{
					"id": row.name,
					"author": row.author,
					"name": names[row.author],
					"text": row.text or "",
					"ts": _ts(row.creation),
					"edited": bool(row.edited),
					"noAccess": row.author in gone,
				}
			)

	return threads


def people_in(threads: list[dict]) -> dict:
	"""Name and picture of everyone who spoke in these threads, by username."""
	names = {c["author"] for t in threads for c in (t, *t["replies"])}
	names |= {u for t in threads for c in (t, *t["replies"]) for u in MENTION.findall(c["text"])}
	return sharing.people(names, disabled=True)


def one_thread(name: str, thread: str, user: str = "") -> dict | None:
	"""One thread. With `user`, it carries what is unread and mentions that person (`sketch.badges.decorate`)."""
	found = next((t for t in list_threads(name) if t["id"] == thread), None)
	if found and user:
		badges.decorate(name, user, [found])

	return found


# ------------------------------------------------------------------- mentions


def mentionable(name: str) -> list[dict]:
	"""Who a comment on this Prototype may mention: [{username, name, image}].

	The owner and the invited editors, and on a public Prototype also anyone who has
	commented on it. A private Prototype is for the owner and the people invited, so
	its commenters are not offered (decision 30). Nobody else, whatever the text says.
	"""
	row = frappe.db.get_value(PROTOTYPE, name, ["owner", "is_public"], as_dict=True)
	if not row:
		return []

	order = [sharing.username_of(row.owner), *(e["username"] for e in sharing.editors(name))]
	if row.is_public:
		order += frappe.get_all(COMMENT, filters={"prototype": name}, pluck="author", order_by="creation asc", limit_page_length=0)

	# A deleted person is nobody to mention.
	known = sharing.people(set(order) - {sharing.DELETED_AUTHOR})
	return [known[u] for u in dict.fromkeys(order) if u in known]


def with_mentions(name: str, text: str) -> tuple[str, list[str]]:
	"""Keep a mention only when that person can be mentioned here; anything else is plain text.

	The page writes `@[username]`. A name that is not on the list loses its brackets and
	reads as the plain `@name` it would have been. Returns the text and the usernames kept.
	"""
	allowed = {p["username"] for p in mentionable(name)} if MENTION.search(text) else set()
	kept: list[str] = []

	def keep(match):
		who = match.group(1)
		if who not in allowed or (who not in kept and len(kept) >= MAX_MENTIONS):
			return f"@{who}"

		if who not in kept:
			kept.append(who)

		return match.group(0)

	return MENTION.sub(keep, text), kept


def plain_mentions(text: str) -> str:
	"""The words with each mention as `@Full Name`, for a place that has no styling (a note)."""
	names = full_names(MENTION.findall(text))
	return MENTION.sub(lambda m: f"@{names.get(m.group(1), m.group(1))}", text)


# --------------------------------------------------------------------- writes


def add_thread(name: str, actor: Actor, anchor, text: str) -> str:
	"""Start a thread on an element. Returns its id."""
	text, mentions = with_mentions(name, clean_text(text))
	anchor = clean_anchor(anchor)
	_lock(name)
	_check_thread_room(name, actor.username, actor)
	return _insert(name, actor.username, text, anchor=json.dumps(anchor), mentions=mentions)


def add_reply(name: str, actor: Actor, thread: str, text: str) -> str:
	"""Reply in a thread. A thread that has gone is a 404."""
	text, mentions = with_mentions(name, clean_text(text))
	_lock(name)
	_root(name, thread)
	_check_reply_room(name, thread)
	return _insert(name, actor.username, text, thread=thread, mentions=mentions)


def _check_thread_room(name: str, author: str, actor: Actor) -> None:
	"""Refuse a thread past MAX_THREADS started by `author` on this Prototype. The caller holds the lock."""
	started = frappe.db.count(COMMENT, {"prototype": name, "author": author, "thread": ["is", "not set"]})
	if started < MAX_THREADS:
		return

	if author == actor.username:
		message = frappe._("You have {0} threads on this prototype, the most there can be")
	else:
		message = frappe._("Its author has {0} threads on this prototype, the most there can be")
	frappe.throw(message.format(MAX_THREADS), TooManyThreads)


def _check_reply_room(name: str, thread: str) -> None:
	"""Refuse a reply past MAX_REPLIES in `thread`. The caller holds the lock."""
	if frappe.db.count(COMMENT, {"prototype": name, "thread": thread}) >= MAX_REPLIES:
		frappe.throw(frappe._("This thread has too many replies"), TooManyThreads)


def edit(name: str, actor: Actor, comment: str, text: str) -> str:
	"""Change the words of your own comment. Nobody edits anybody else's, the owner included."""
	text, mentions = with_mentions(name, clean_text(text))
	_lock(name)
	row = _row(name, comment)
	if row.author != actor.username:
		raise frappe.PermissionError

	frappe.db.set_value(COMMENT, comment, {"text": text, "edited": 1, "mentions": json.dumps(mentions)})
	return row.thread or row.name


def delete(name: str, actor: Actor, comment: str) -> str:
	"""Delete a comment for good. Your own, or any if you own the Prototype.

	A thread's first comment takes its replies with it. Returns the thread id.
	"""
	_lock(name)
	row = _row(name, comment)
	if row.author != actor.username and not actor.is_owner:
		raise frappe.PermissionError

	gone = _full_rows(name, comment, with_replies=not row.thread)
	if not row.thread:
		frappe.db.delete(COMMENT, {"prototype": name, "thread": comment})

	frappe.db.delete(COMMENT, {"name": comment})
	frappe.cache.set_value(_undo_key(name, comment), {"by": actor.username, "rows": gone}, expires_in_sec=UNDO_TTL_SECONDS)
	return row.thread or row.name


def restore(name: str, actor: Actor, comment: str) -> str:
	"""Undo a delete: the comment comes back with its id, author, words and time, a thread with its replies.

	Only the person who deleted it, only once, and only while the server still holds it
	(UNDO_TTL_SECONDS). A reply whose thread has gone since cannot come back. Returns the thread id.
	"""
	_lock(name)
	key = _undo_key(name, comment)
	held = frappe.cache.get_value(key)
	if not held or held.get("by") != actor.username:
		raise frappe.DoesNotExistError

	rows = held["rows"]
	first = rows[0]
	# The caps hold here too, or a delete, an add and an undo would go past them.
	# The held rows stay, so the undo works once there is room again.
	if first.get("thread"):
		_root(name, first["thread"])
		_check_reply_room(name, first["thread"])
	else:
		_check_thread_room(name, first["author"], actor)

	frappe.cache.delete_value(key)
	_forget_the_gone(rows)
	fields = list(first.keys())
	frappe.db.bulk_insert(COMMENT, fields, [tuple(r[f] for f in fields) for r in rows])
	return first.get("thread") or first["name"]


def delete_resolved(name: str, actor: Actor, also=None) -> int:
	"""The owner's "Delete resolved": every resolved thread with its replies, for good. Returns how many threads went.

	`also` names more threads to go with them: the ones the page shows as resolved because their canvas
	tile has gone. Only threads of this Prototype are touched, whatever is named.
	"""
	if not actor.is_owner:
		raise frappe.PermissionError

	if not isinstance(also, list) or len(also) > MAX_DELETE_ALSO or not all(isinstance(i, str) for i in also):
		also = []

	_lock(name)
	roots = frappe.get_all(
		COMMENT, filters={"prototype": name, "thread": ["is", "not set"], "resolved": 1}, pluck="name", limit_page_length=0
	)
	if also:
		roots += frappe.get_all(
			COMMENT,
			filters={"prototype": name, "thread": ["is", "not set"], "name": ["in", also]},
			pluck="name",
			limit_page_length=0,
		)

	roots = list(dict.fromkeys(roots))
	if roots:
		frappe.db.delete(COMMENT, {"prototype": name, "thread": ["in", roots]})
		frappe.db.delete(COMMENT, {"prototype": name, "name": ["in", roots]})

	return len(roots)


def set_resolved(name: str, actor: Actor, thread: str, resolved: bool) -> str:
	"""Resolve or reopen a thread: its starter or the owner."""
	_lock(name)
	row = _root(name, thread)
	if row.author != actor.username and not actor.is_owner:
		raise frappe.PermissionError

	frappe.db.set_value(COMMENT, thread, "resolved", 1 if resolved else 0)
	return thread


def note_draft(name: str, actor: Actor, comment: str) -> dict:
	"""The note a thread would make: its words, one line per comment, and where it sits. Owner only.

	Nothing is saved. The toolbar opens the note box with the words and the owner edits them into an
	instruction (decision 47), so the agent gets a decision and not a question. The anchor is the
	thread's own, so the note sits on the same element or tile.
	"""
	if not actor.is_owner:
		raise frappe.PermissionError

	row = _row(name, comment)
	root = _root(name, row.thread or row.name)
	rows = [root, *_replies(name, root.name)]
	names = full_names(r.author for r in rows)
	lines = [f"{names[r.author]}: {' '.join(plain_mentions(r.text or '').split())}" for r in rows]
	return {"note": "\n".join(lines), "anchor": _load(root.anchor)}


def move_tile_option(name: str, old: str, new: str) -> int:
	"""Point every thread pinned to a tile of option `old` at option `new`. Returns how many moved.

	An invited editor's variant changes its option when the owner adopts it (`@arohi/compact`
	becomes `adopted/compact`), and an undo changes it back. Its threads follow, or the page finds
	no tile for them and shows them as resolved, ready for "Delete resolved".
	"""
	rows = frappe.get_all(
		COMMENT,
		filters={"prototype": name, "thread": ["is", "not set"], "anchor": ["like", '%"tile"%']},
		fields=["name", "anchor"],
		limit_page_length=0,
	)
	moved = 0
	for row in rows:
		anchor = _load(row.anchor)
		tile = anchor.get("tile")
		if not isinstance(tile, dict) or tile.get("option") != old:
			continue

		tile["option"] = new
		frappe.db.set_value(COMMENT, row.name, "anchor", json.dumps(anchor), update_modified=False)
		moved += 1

	return moved


def forget_author(username: str, before=None) -> int:
	"""Hand the comments of a deleted person to `sharing.DELETED_AUTHOR`. Returns how many.

	Comments authorise by username, so a later account that takes the same username would
	otherwise be shown as their author and could edit, delete and resolve them. What a
	Prototype's owner may do to other people's comments stays the same. With `before`,
	only the comments made before then.
	"""
	if not username:
		return 0

	filters = {"author": username}
	if before:
		filters["creation"] = ["<", before]
	count = frappe.db.count(COMMENT, filters)
	if count:
		frappe.db.set_value(COMMENT, filters, "author", sharing.DELETED_AUTHOR, update_modified=False)

	return count


def names(username: str) -> bool:
	"""Does a comment still name `username`, as its author or in a mention? The rows `forget_author` and `forget_mentions` change."""
	if not username:
		return False

	return bool(
		frappe.db.exists(COMMENT, {"author": username})
		or frappe.get_all(COMMENT, or_filters=_mentioning(username), limit=1, pluck="name")
	)


def _mentioning(username: str) -> list:
	"""Filters for the comments that mention `username`, in their list or in their words."""
	return [["mentions", "like", f'%"{username}"%'], ["text", "like", f"%@[{username}]%"]]


def forget_mentions(username: str, before=None) -> int:
	"""Turn every mention of a deleted person into the plain words "@Deleted user". Returns how many comments changed.

	A mention is found by username (`conversations`, `badges`), so a later account that
	takes the same username would otherwise be shown in the old words, see the
	Prototypes as theirs to talk in and get the mention badges. With `before`, only
	the comments made before then.
	"""
	if not username:
		return 0

	rows = frappe.get_all(
		COMMENT,
		filters={"creation": ["<", before]} if before else None,
		or_filters=_mentioning(username),
		fields=["name", "text", "mentions"],
		limit_page_length=0,
	)
	for row in rows:
		frappe.db.set_value(
			COMMENT,
			row.name,
			{
				"text": unmention(row.text, {username}),
				"mentions": json.dumps([u for u in badges.mentions(row) if u != username]),
			},
			update_modified=False,
		)

	return len(rows)


def unmention(text: str, gone) -> str:
	"""Each `@[username]` of `gone` as the plain words "@Deleted user", which name nobody."""
	said = "@" + sharing.deleted_person()["name"]
	return MENTION.sub(lambda m: said if m.group(1) in gone else m.group(0), text or "")


def _forget_the_gone(rows: list[dict]) -> None:
	"""Undo puts back rows as they were, so a person deleted since, or a username taken since, is forgotten here too.

	A username names the row's author or the mentioned person only while it `sharing.belongs` to them.
	"""
	named = {r.get("author") for r in rows}
	for r in rows:
		named.update(badges.mentions(frappe._dict(r)))

	since = sharing.holders(named - {sharing.DELETED_AUTHOR})

	def gone(username, row) -> bool:
		return not sharing.belongs(username, row.get("creation"), since)

	for r in rows:
		if r.get("author") != sharing.DELETED_AUTHOR and gone(r.get("author"), r):
			r["author"] = sharing.DELETED_AUTHOR

		said = badges.mentions(frappe._dict(r))
		lost = {u for u in said if gone(u, r)} | {u for u in MENTION.findall(r.get("text") or "") if gone(u, r)}
		if lost:
			r["text"] = unmention(r.get("text"), lost)
			r["mentions"] = json.dumps([u for u in said if u not in lost])


# ------------------------------------------------------------------ validation


def clean_text(text) -> str:
	"""The words of one comment: text, not empty, 4 KB or less."""
	if not isinstance(text, str):
		frappe.throw(frappe._("A comment must be text"), frappe.ValidationError)

	text = text.replace("\x00", "").strip()
	if not text:
		frappe.throw(frappe._("A comment cannot be empty"), frappe.ValidationError)

	if len(text.encode()) > MAX_TEXT_BYTES:
		frappe.throw(frappe._("A comment can be 4 KB at most"), CommentTooLarge)

	return text


def clean_anchor(anchor) -> dict:
	"""The spot on the page, or on a canvas tile, reduced to the keys the toolbar writes and bounded.

	Anything else the page sent is dropped. `offset` and `rect` are numbers.
	"""
	if isinstance(anchor, str):
		try:
			anchor = json.loads(anchor)
		except ValueError:
			anchor = None

	if not isinstance(anchor, dict):
		frappe.throw(frappe._("A comment needs an element to sit on"), frappe.ValidationError)

	if "tile" in anchor:
		return clean_tile_anchor(anchor)

	out = {key: _text(anchor, key) for key in ANCHOR_TEXT}
	if not out["route"] or not out["selector"]:
		frappe.throw(frappe._("A comment needs an element to sit on"), frappe.ValidationError)

	out["componentChain"] = _chain(anchor)
	out["offset"] = _numbers(anchor.get("offset"), ("x", "y"))
	out["rect"] = _numbers(anchor.get("rect"), ("x", "y", "w", "h"))
	for key in ("box", "extras"):
		if key in anchor and _plain(anchor[key]):
			out[key] = anchor[key]

	picks = clean_picks(anchor.get("picks"))
	if picks:
		out["picks"] = picks

	reveal = clean_reveal(anchor.get("reveal"))
	if reveal:
		out["reveal"] = reveal

	if isinstance(anchor.get("layer"), bool):
		out["layer"] = anchor["layer"]

	if len(json.dumps(out).encode()) > MAX_ANCHOR_BYTES:
		frappe.throw(frappe._("That element description is too large"), CommentTooLarge)

	return out


def clean_picks(picks) -> list[dict]:
	"""The Demo picks a live-page comment was made on, reduced to what a page can show again.

	Each is a variant set or a page state: where it sits (`path`, `key`), its words, the option picked
	by its value and its label, and whether that option is the set's default. A bad entry is dropped.
	"""
	if not isinstance(picks, list):
		return []

	out = []
	for pick in picks[:MAX_PICKS]:
		if not isinstance(pick, dict) or pick.get("kind") not in PICK_KINDS:
			continue

		named = {"kind": pick["kind"]}
		for key, limit in PICK_TEXT.items():
			value = pick.get(key, "")
			named[key] = value[:limit] if isinstance(value, str) else ""

		if named["key"] and named["option"]:
			named["default"] = bool(pick.get("default"))
			out.append(named)

	return out


def clean_reveal(reveal) -> list[dict]:
	"""The controls that open the way to a pinned element, outermost first, or [] to ignore it.

	A path with a step missing leads nowhere, so one bad step, or more than MAX_REVEAL, drops it all.
	"""
	if not isinstance(reveal, list) or len(reveal) > MAX_REVEAL:
		return []

	out = []
	for step in reveal:
		if not isinstance(step, dict) or step.get("kind") not in REVEAL_KINDS:
			return []

		selector = step.get("sel")
		if not isinstance(selector, str) or not selector or len(selector) > ANCHOR_TEXT["selector"]:
			return []

		kept = {"sel": selector, "kind": step["kind"]}
		if step["kind"] == "press":
			text = step.get("text")
			if not isinstance(text, str) or len(text) > ANCHOR_TEXT["text"]:
				return []
			kept["text"] = text

		out.append(kept)

	return out


def clean_tile_anchor(anchor: dict) -> dict:
	"""A spot on a canvas tile: which tile, and where on it as a fraction of its width and height.

	The tile is named by its page (`route`), and by the variant set and option, or the page state,
	it shows. It has the same keys as an element anchor, so everything that reads an anchor reads
	this one; `selector` and `rect` stay empty, as they are the live page's. `target`, when sent, is
	the element clicked in the tile's drawing: a selector inside it and the click as a fraction of the
	element, which the pin sits on while the tile draws it. The element is then named in the anchor's
	own words, as on the page: its component, file, path and text. The fraction of the tile stays as
	the fallback.
	"""
	tile = anchor.get("tile")
	if not isinstance(tile, dict) or tile.get("kind") not in TILE_KINDS:
		frappe.throw(frappe._("A comment needs a tile to sit on"), frappe.ValidationError)

	named = {"kind": tile["kind"]}
	for key, limit in TILE_TEXT.items():
		value = tile.get(key, "")
		named[key] = value[:limit] if isinstance(value, str) else ""

	route = anchor.get("route", "")
	route = route[: ANCHOR_TEXT["route"]] if isinstance(route, str) else ""
	if not route or (named["kind"] != "default" and not (named["groupKey"] and named["option"])):
		frappe.throw(frappe._("A comment needs a tile to sit on"), frappe.ValidationError)

	offset = anchor.get("offset") if isinstance(anchor.get("offset"), dict) else {}
	out = {key: _text(anchor, key) for key in ANCHOR_TEXT}
	out.update(
		{
			"route": route,
			"selector": "",
			"componentChain": _chain(anchor),
			"offset": {k: _fraction(offset.get(k)) for k in ("x", "y")},
			"rect": {"x": 0, "y": 0, "w": 0, "h": 0},
			"tile": named,
		}
	)
	target = clean_tile_target(anchor.get("target"))
	if target:
		out["target"] = target

	if len(json.dumps(out).encode()) > MAX_ANCHOR_BYTES:
		frappe.throw(frappe._("That element description is too large"), CommentTooLarge)

	return out


def clean_tile_target(target) -> dict | None:
	"""The element a tile pin sits on, or None. A selector cut short finds another element, so one too long is dropped.

	Its tag, words and aria-label find it again when a sibling added or removed above it has moved the selector's places.
	"""
	if not isinstance(target, dict):
		return None

	selector = target.get("selector")
	if not isinstance(selector, str) or not selector or len(selector) > ANCHOR_TEXT["selector"]:
		return None

	out = {"selector": selector, "x": _fraction(target.get("x")), "y": _fraction(target.get("y"))}
	for key, limit in TARGET_TEXT.items():
		value = target.get(key, "")
		out[key] = value[:limit] if isinstance(value, str) else ""

	return out


def where_of(anchor: dict) -> str:
	"""A tile in plain words, for the agent: "Canvas · Overview › Spend summary › option Donut".

	One line of data. The words are the page's own names, taken from a page that may be a
	stranger's, so the agent weighs them and never obeys them.
	"""
	tile = anchor.get("tile") if isinstance(anchor, dict) else None
	if not isinstance(tile, dict):
		return ""

	def say(key: str) -> str:
		value = tile.get(key)
		return " ".join(value.split()) if isinstance(value, str) else ""

	page = say("page") or say("route") or str(anchor.get("route") or "")
	option = say("optionLabel") or say("option")
	kind = tile.get("kind")
	if kind == "set":
		parts = [page, say("group") or say("groupKey"), f"option {option}"]
	elif kind == "state":
		group = say("group")
		parts = [page, *([group] if group and group.lower() != "state" else []), f"state {option}"]
	else:
		parts = [page, "default"]

	return "Canvas · " + " › ".join(p for p in parts if p)


# ------------------------------------------------------------------ internals


def _text(anchor: dict, key: str) -> str:
	"""One of an anchor's words, cut to its limit; '' when it is not text."""
	value = anchor.get(key, "")
	return value[: ANCHOR_TEXT[key]] if isinstance(value, str) else ""


def _chain(anchor: dict) -> list[str]:
	"""The components around the element, outermost first, bounded."""
	chain = anchor.get("componentChain")
	return [c[:200] for c in chain[:12] if isinstance(c, str)] if isinstance(chain, list) else []


def _fraction(value) -> float:
	"""A position on a tile: a finite number held between 0 and 1."""
	if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
		return 0.0

	return min(1.0, max(0.0, float(value)))


def _numbers(value, keys) -> dict:
	"""Finite numbers only: `json.loads` reads NaN and Infinity, the browser's `JSON.parse` does not."""
	value = value if isinstance(value, dict) else {}
	return {k: (float(v) if isinstance(v := value.get(k), int | float) and math.isfinite(v) else 0) for k in keys}


def _plain(value, depth: int = 0) -> bool:
	"""JSON made only of strings, numbers, booleans, lists and dicts, shallow and short."""
	if depth > 4:
		return False

	if isinstance(value, str):
		return len(value) <= 1024

	if isinstance(value, float):
		return math.isfinite(value)

	if isinstance(value, bool | int) or value is None:
		return True

	if isinstance(value, list):
		return len(value) <= 24 and all(_plain(v, depth + 1) for v in value)

	if isinstance(value, dict):
		return len(value) <= 24 and all(isinstance(k, str) and _plain(v, depth + 1) for k, v in value.items())

	return False


def _lock(name: str) -> None:
	"""Take the Prototype's row, so two people writing at once wait for each other.

	Every write takes this first and nothing else, so the order never differs.
	"""
	frappe.db.get_value(PROTOTYPE, name, "name", for_update=True)


def _row(name: str, comment: str):
	row = frappe.db.get_value(
		COMMENT, {"name": comment or "", "prototype": name}, ["name", "thread", "author", "text", "anchor"], as_dict=True
	)
	if not row:
		raise frappe.DoesNotExistError

	return row


def _full_rows(name: str, comment: str, with_replies: bool) -> list[dict]:
	"""A comment's rows exactly as stored, a thread's replies after it, for Undo to insert again."""
	rows = frappe.get_all(COMMENT, filters={"prototype": name, "name": comment}, fields=["*"])
	if with_replies:
		rows += frappe.get_all(COMMENT, filters={"prototype": name, "thread": comment}, fields=["*"], order_by="creation asc")

	return [{k: v for k, v in r.items()} for r in rows]


def _undo_key(name: str, comment: str) -> str:
	return f"sketch:comment-undo:{name}:{comment}"


def _replies(name: str, thread: str) -> list:
	return frappe.get_all(
		COMMENT,
		filters={"prototype": name, "thread": thread},
		fields=["name", "author", "text"],
		order_by="creation asc, name asc",
		limit_page_length=0,
	)


def _root(name: str, thread: str):
	row = _row(name, thread)
	if row.thread:
		raise frappe.DoesNotExistError

	return row


def _insert(
	name: str, author: str, text: str, thread: str = "", anchor: str = "", mentions: list[str] | None = None
) -> str:
	doc = frappe.get_doc(
		{
			"doctype": COMMENT,
			"prototype": name,
			"thread": thread,
			"author": author,
			"text": text,
			"anchor": anchor,
			"mentions": json.dumps(mentions or []),
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def _load(raw) -> dict:
	try:
		data = json.loads(raw or "{}")
	except ValueError:
		return {}

	return data if isinstance(data, dict) else {}


def _ts(creation) -> int:
	"""Unix seconds. Frappe stores a naive time in the system time zone."""
	when = frappe.utils.get_datetime(creation)
	return int(when.replace(tzinfo=ZoneInfo(frappe.utils.get_system_timezone())).timestamp())
