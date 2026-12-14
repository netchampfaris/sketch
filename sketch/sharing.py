# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Who may do what on a Prototype: the owner, invited editors, and everyone else.

The owner invites people by Sketch username (`invite`), typed in full or picked
from the few people whose username or name starts with what they typed
(`search`). An invited editor:

- sees the Prototype under "Shared with me", and reaches it while it is private;
- reads and comments, like anyone signed in who may see it;
- has an agent that can add variants and delete its own, writing only under its
  own folder, `src/variants/@<username>/` (`check_paths`).

An editor never changes the owner's files, notes, tweaks or defaults, and never
sees the owner's notes. Those stay with the owner (decision 29).

## Who made a variant

A variant's author is the folder it sits in. The server lets an editor's token
write that one folder and no other, so a file under `@arohi/` was written by
Arohi's token (or by the owner's agent, which can write anywhere and is trusted
with the whole tree). The file's contents are never read for a name. The page
gets the author's name and picture from the User row (`authors`), so a file
cannot claim a different person, and a folder that matches no user shows no
label and is not merged.

## Adopted variants

"Make default" on an editor's option moves the file into the owner's own tree,
`src/variants/adopted/`, and records who made it in `src/variants/adopted.json`.
That registry is written by the server only. An editor can reach neither the
folder nor the file, so it cannot forge or erase an attribution.
"""

import json
import posixpath
import re
from datetime import datetime

import frappe

PROTOTYPE = "Sketch Prototype"
EDITOR = "Sketch Prototype Editor"

#: The most people one Prototype can be shared with.
MAX_EDITORS = 50

#: A people search needs this many characters and answers with at most this many people.
MIN_QUERY = 2
MAX_RESULTS = 6
#: Longer than any username (30) and than any name worth typing whole: the rest is cut, not searched.
MAX_QUERY = 60

#: Where editors write: one folder each, named after their username.
VARIANTS_ROOT = "src/variants"
EDITOR_PREFIX = f"{VARIANTS_ROOT}/@"
ADOPTED_DIR = f"{VARIANTS_ROOT}/adopted/"
ADOPTED_FILE = f"{VARIANTS_ROOT}/adopted.json"

#: What an editor may write. Source only: no CSS, so an editor's styles can never
#: leak onto the owner's page.
EDITOR_EXTENSIONS = (".vue", ".ts", ".js")

#: How much one editor may keep in their folder. The tree has quotas of its own
#: (`prototype_files.MAX_TREE_FILES`), and without these one editor could spend them all.
MAX_EDITOR_FILES = 30
MAX_EDITOR_BYTES = 400_000

USERNAME = re.compile(r"[a-z][a-z0-9-]{2,29}")
FOLDER = re.compile(r"src/variants/@([a-z0-9-]+)/")
VARIANT_OPEN = re.compile(r"<variant\b", re.IGNORECASE)
VARIANT_TAG = re.compile(r"<variant\b([^>]*?)/?>", re.IGNORECASE)
#: The lookbehind starts a name at its first letter only, so a long run of letters is read once, not once per letter.
ATTR = re.compile(r"""(?<![a-zA-Z-])([a-zA-Z-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
MAX_NAME = 60
#: An option's value: a slot's name, or a variant file under src/variants/ without .vue.
OPTION_VALUE = re.compile(r"(?:@[a-z0-9-]+/|adopted/)?[A-Za-z0-9_][A-Za-z0-9._/-]*")

#: The username a deleted person's rows name instead of theirs (`sketch.user_hooks.after_delete`): their
#: comments, their versions as an editor, a variant the owner adopted from them. Core strips a leading
#: "@" from every username (`User.validate_username`), so no account can ever hold it.
#: runtime/variants/extras.ts reads the `deleted` flag of its entry in `people`, not this value.
DELETED_AUTHOR = "@deleted"

#: The folder a deleted person's variants move to in one Prototype: `src/variants/@-deleted-1/`, `@-deleted-2/` …
#: (`sketch.variant_folders.move_out`). A username starts with a letter, so no account's folder is one.
DELETED_FOLDER = "-deleted-"


# ---------------------------------------------------------------------- access


def owner_of(name: str) -> str | None:
	return frappe.db.get_value(PROTOTYPE, name, "owner")


def is_editor(name: str, user: str) -> bool:
	"""True when this user is invited to the Prototype."""
	if not user or user == "Guest":
		return False

	return bool(frappe.db.exists(EDITOR, {"prototype": name, "user": user}))


def can_view(name: str, user: str) -> bool:
	"""May this user see the Prototype and comment on it? A Guest may view a public one.

	Private means the owner and the people invited, nobody else (decision 30).
	"""
	row = frappe.db.get_value(PROTOTYPE, name, ["owner", "is_public"], as_dict=True)
	if not row:
		return False

	if row.is_public:
		return True

	return user != "Guest" and (row.owner == user or is_editor(name, user))


def role_of(name: str, user: str) -> str:
	"""owner, editor, viewer (signed in, no standing), guest, or "" for a Prototype that is gone."""
	row = frappe.db.get_value(PROTOTYPE, name, ["owner"], as_dict=True)
	if not row:
		return ""

	if user == "Guest":
		return "guest"

	if row.owner == user:
		return "owner"

	return "editor" if is_editor(name, user) else "viewer"


def username_of(user: str) -> str:
	return frappe.db.get_value("User", user, "username") or ""


def person(user: str) -> dict:
	"""How a person shows in a list: username, full name, picture. Never the email, which is the login."""
	row = frappe.db.get_value("User", user, ["username", "full_name", "user_image"], as_dict=True) or {}
	username = row.get("username") or ""
	return {
		"username": username,
		"full_name": (row.get("full_name") or "").strip() or username,
		"user_image": row.get("user_image") or "",
	}


def editors(name: str) -> list[dict]:
	"""Everyone invited to this Prototype, in the order they were invited."""
	users = frappe.get_all(
		EDITOR, filters={"prototype": name}, pluck="user", order_by="creation asc, name asc", limit_page_length=0
	)
	return [person(user) for user in users]


def shared_with(user: str) -> list[str]:
	"""The Prototype ids this user is invited to, newest invitation first."""
	if not user or user == "Guest":
		return []

	return frappe.get_all(
		EDITOR, filters={"user": user}, pluck="prototype", order_by="creation desc", limit_page_length=0
	)


# --------------------------------------------------------------------- invites


def find_user(username: str) -> str | None:
	"""The enabled user with exactly this Sketch username, or None. No partial match: `search` suggests, this decides."""
	username = (username or "").strip().lstrip("@").lower()
	if not USERNAME.fullmatch(username):
		return None

	return frappe.db.get_value("User", {"username": username, "enabled": 1}, "name")


#: True for someone the owner has worked with: an editor of one of their Prototypes, the owner of
#: one they edit, or someone who commented on theirs. Comment authors are stored by username.
_KNOWN = """(
	u.name in (
		select e.user from `tabSketch Prototype Editor` e
		join `tabSketch Prototype` p on p.name = e.prototype where p.owner = %(owner)s)
	or u.name in (
		select p.owner from `tabSketch Prototype` p
		join `tabSketch Prototype Editor` e on e.prototype = p.name where e.user = %(owner)s)
	or u.username in (
		select c.author from `tabSketch Comment` c
		join `tabSketch Prototype` p on p.name = c.prototype where p.owner = %(owner)s)
)"""


#: True for an editor of the Prototype being shared: already in, so never suggested.
_INVITED = "u.name in (select e.user from `tabSketch Prototype Editor` e where e.prototype = %(prototype)s)"


def search(doc, query: str) -> list[dict]:
	"""Up to six people whose username, or a word of whose name, starts with `query`. Owner only, by the caller.

	The exact username comes first, then people the owner already knows, then
	other username matches, then name matches, each alphabetical by username.
	The owner and the editors of `doc` are left out, so every row can be
	invited. Never an email.
	"""
	query = (query or "").strip().lstrip("@").lower()[:MAX_QUERY]
	if len(query) < MIN_QUERY:
		return []

	prefix = _escape_like(query) + "%"
	rows = frappe.db.sql(
		f"""
		select u.username, u.full_name, u.user_image
		from `tabUser` u
		where u.enabled = 1 and cast(u.username as binary) regexp %(shape)s
			and u.name not in ('Administrator', 'Guest', %(owner)s) and not {_INVITED}
			and (u.username like %(prefix)s or u.full_name like %(prefix)s or u.full_name like %(word)s)
		order by u.username = %(query)s desc, {_KNOWN} desc, u.username like %(prefix)s desc, u.username
		limit {MAX_RESULTS}
		""",
		{
			"owner": doc.owner,
			"prototype": doc.name,
			"query": query,
			"prefix": prefix,
			"word": "% " + prefix,
			# Only names `find_user` accepts: a Desk user's scrubbed name such as mary_ann could not be invited.
			"shape": f"^{USERNAME.pattern}$",
		},
		as_dict=True,
	)
	return [
		{
			"username": row.username,
			"full_name": (row.full_name or "").strip() or row.username,
			"user_image": row.user_image or "",
		}
		for row in rows
	]


def _escape_like(text: str) -> str:
	"""`text` matched literally by LIKE: a typed % or _ is not a wildcard."""
	return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def invite(doc, username: str) -> dict:
	"""Invite a person by their exact username. Returns the person.

	The caller has checked that the session user owns `doc`. Raises
	frappe.ValidationError with a message for the Share dialog to print.
	Invites to one Prototype queue on its row, so the cap holds for two at once.
	The seat is counted after it is inserted (`versions.refuse_past`).
	"""
	from sketch import versions

	typed = (username or "").strip().lstrip("@")
	user = find_user(typed)
	if not user or user in ("Administrator", "Guest"):
		frappe.throw(frappe._("No Sketch user called “{0}”").format(typed[:60]), frappe.ValidationError)

	if user == doc.owner:
		frappe.throw(frappe._("That's you"), frappe.ValidationError)

	who = person(user)
	if is_editor(doc.name, user):
		frappe.throw(
			frappe._("{0} is already an editor").format(who["full_name"]), frappe.ValidationError
		)

	versions.lock(doc.name)
	frappe.db.savepoint("sketch_editor_seat")
	frappe.get_doc({"doctype": EDITOR, "prototype": doc.name, "user": user}).insert(ignore_permissions=True)
	versions.refuse_past(
		"sketch_editor_seat",
		MAX_EDITORS,
		frappe._("A prototype can be shared with {0} people at most").format(MAX_EDITORS),
		EDITOR,
		prototype=doc.name,
	)
	return who


def remove(doc, username: str) -> dict:
	"""Take an editor off a Prototype. Their variants stay, and so does their folder. Returns the person."""
	user = find_user(username) or frappe.db.get_value("User", {"username": (username or "").strip()}, "name")
	row = user and frappe.db.get_value(EDITOR, {"prototype": doc.name, "user": user}, "name")
	if not row:
		raise frappe.DoesNotExistError(frappe._("That person is not an editor"))

	who = person(user)
	frappe.delete_doc(EDITOR, row, ignore_permissions=True, force=True)
	return who


# ----------------------------------------------------------------------- paths


def normal(path) -> str:
	"""A path as the tree names it: slashes forward, `.` segments gone."""
	if not isinstance(path, str):
		return ""

	return posixpath.normpath(path.strip().replace("\\", "/"))


def folder(username: str) -> str:
	return f"{EDITOR_PREFIX}{username}/"


def is_deleted_folder(folder_name: str | None) -> bool:
	"""True for the folder of a deleted person's variants (`DELETED_FOLDER`)."""
	return bool(folder_name) and folder_name.startswith(DELETED_FOLDER)


def author_of_path(path: str) -> str | None:
	"""The username whose folder holds this path, or None for the owner's own files."""
	match = FOLDER.match(normal(path))
	return match.group(1) if match else None


def is_editor_path(path: str) -> bool:
	return author_of_path(path) is not None


def check_paths(username: str, paths: list[str]) -> None:
	"""Refuse any path outside the editor's own folder. Raises PermissionError.

	Every write tool of an editor's agent calls this before it touches disk. The
	rule is on the normalised path, so `src/variants/@arohi/../../App.vue` and a
	neighbour's folder both fail. `prototype_files.safe_join` still runs after it.
	"""
	root = folder(username)
	for path in paths:
		clean = normal(path)
		if not clean.startswith(root) or clean == root:
			frappe.throw(
				frappe._("You can add files under {0} only. {1} belongs to the owner.").format(root, path),
				frappe.PermissionError,
			)

		if not clean.endswith(EDITOR_EXTENSIONS):
			frappe.throw(
				frappe._("{0}: a variant is a .vue, .ts or .js file.").format(path), frappe.ValidationError
			)

		if "\x00" in clean:
			frappe.throw(frappe._("Path must not contain a null byte"), frappe.ValidationError)


def check_quota(name: str, username: str, entries: list[dict], removed=(), refusal=None) -> None:
	"""One editor's folder holds a few small files.

	`entries` are {"path", "content"} about to be written, `removed` paths about to be deleted in the same step.
	`refusal(kind, count, cap)` words the message, `kind` being "files" or "bytes"; by default the
	editor's own write is told about their folder.
	"""
	from sketch import prototype_files

	root = folder(username)
	sizes = {
		row["path"]: row["size"] for row in prototype_files.list_files(name) if row["path"].startswith(root)
	}
	for path in removed:
		sizes.pop(normal(path), None)
	for entry in entries:
		content = entry.get("content")
		if isinstance(content, str):
			sizes[normal(entry.get("path"))] = len(content.encode("utf-8"))

	for kind, count, cap in (
		("files", len(sizes), MAX_EDITOR_FILES),
		("bytes", sum(sizes.values()), MAX_EDITOR_BYTES),
	):
		if count > cap:
			frappe.throw((refusal or _quota_refusal)(kind, count, cap), frappe.ValidationError)


def _quota_refusal(kind: str, count: int, cap: int) -> str:
	if kind == "files":
		return frappe._("Your folder holds at most {0} files. Delete one before you add another.").format(cap)
	return frappe._("Your folder holds at most {0} KB.").format(cap // 1000)


# -------------------------------------------------------------------- variants


def variant_meta(source: str) -> dict | None:
	"""What a `.vue` file's `<variant>` tag declares, or None when it has none.

	`<variant set="KPI strip" name="Compact" />` adds an option to the owner's
	`<Variants name="KPI strip">`. `<variant component="src/components/KpiStrip.vue"
	name="Compact" />` starts a set around that component, the original being
	option 1. `from="compact"` says which option of the set this one is a take
	on, so the canvas draws it as that option's branch. Raises
	frappe.ValidationError for a tag that cannot work, so the editor's agent
	hears about it when it writes the file.
	"""
	match = variant_tag(source)
	if not match:
		return None

	attrs = {m.group(1).lower(): (m.group(2) if m.group(2) is not None else m.group(3)).strip() for m in ATTR.finditer(match.group(1))}
	name = attrs.get("name", "")
	target_set = attrs.get("set", "")
	component = attrs.get("component", "")
	if not name or len(name) > MAX_NAME:
		frappe.throw(
			frappe._('<variant> needs name="…", the option\'s label, up to {0} characters.').format(MAX_NAME),
			frappe.ValidationError,
		)

	if bool(target_set) == bool(component):
		frappe.throw(
			frappe._('<variant> needs exactly one of set="…" (a <Variants> set) or component="…" (a file).'),
			frappe.ValidationError,
		)

	if component and not (component.startswith("src/") and component.endswith(".vue")):
		frappe.throw(
			frappe._('<variant component="…"> is the full path of a .vue file, such as src/components/KpiStrip.vue.'),
			frappe.ValidationError,
		)

	parent = attrs.get("from", "")
	if "from" in attrs and not OPTION_VALUE.fullmatch(parent):
		frappe.throw(
			frappe._(
				'<variant from="…"> names the option this one is a take on: a slot such as compact, or a variant such as @arohi/compact.'
			),
			frappe.ValidationError,
		)

	return {"name": name, "set": target_set, "component": component, "from": parent}


def variant_tag(source: str) -> re.Match | None:
	"""The first `<variant …>` tag in `source`, the match `VARIANT_TAG.search` finds, in linear time.

	`VARIANT_TAG.search` alone tries again from every `<variant` and scans to the
	end each time when no `>` follows: 200 KB of `<variant ` took 18 seconds. Only
	the first `<variant` matters. When no `>` follows it, none follows a later one.
	"""
	source = source or ""
	start = VARIANT_OPEN.search(source)
	if not start or source.find(">", start.end()) < 0:
		return None

	return VARIANT_TAG.match(source, start.start())


def check_sources(entries: list[dict]) -> None:
	"""Validate the `<variant>` tag of every .vue an editor writes."""
	for entry in entries:
		content = entry.get("content")
		if isinstance(content, str) and normal(entry.get("path")).endswith(".vue"):
			variant_meta(content)


# --------------------------------------------------------------------- adopted


def read_adopted(tree: dict) -> dict:
	"""The registry in a tree ({path: source}): {file: {"author", "default"}}."""
	try:
		data = json.loads(tree.get(ADOPTED_FILE) or "{}")
	except ValueError:
		return {}

	return data if isinstance(data, dict) else {}


def authors(tree_paths) -> dict:
	"""Name and picture for every author the tree names, by username.

	Looked up from the User rows, never from the files: a folder for a person who
	does not exist gets no entry, and its variants are not merged.
	"""
	names = set()
	for path in tree_paths:
		who = author_of_path(path)
		if who:
			names.add(who)

	return people(names)


def people(usernames, disabled: bool = False) -> dict:
	"""{username: {"username", "name", "image"}} for the people who exist. The name falls back to the username.

	A disabled person is left out, unless `disabled`: an old comment's author still shows by name.
	`DELETED_AUTHOR`, when asked for, is the one entry every deleted person shares (`deleted_person`),
	and so is the folder a deleted person's variants moved to (`sketch.variant_folders`).
	"""
	usernames = {u for u in usernames if u}
	deleted = {u for u in usernames if u == DELETED_AUTHOR or is_deleted_folder(u)}
	found = {u: deleted_person() for u in deleted}
	usernames -= deleted
	if not usernames:
		return found

	filters = {"username": ["in", list(usernames)]}
	if not disabled:
		filters["enabled"] = 1

	rows = frappe.get_all("User", filters=filters, fields=["username", "full_name", "user_image"])
	for row in rows:
		found[row.username] = {
			"username": row.username,
			"name": (row.full_name or "").strip() or row.username,
			"image": row.user_image or "",
		}

	return found


def deleted_person() -> dict:
	"""How a deleted person shows: "Deleted user", no picture. `deleted` tells a page not to shorten the name."""
	return {"username": DELETED_AUTHOR, "name": frappe._("Deleted user"), "image": "", "deleted": True}


def adopted_authors(registry: dict) -> dict:
	return people({v.get("author") for v in registry.values() if isinstance(v, dict)})


def credited(name: str, tree_paths, registry: dict) -> tuple[dict, dict]:
	"""Who the page shows as the author of each variant here: (authors, registry).

	A username is free again once its person is deleted, and a later account that
	takes it is not the person whose work is already here:

	- A variant the owner adopted is the owner's to keep. One adopted from someone
	  deleted since, or from a username another account holds now, reads as by
	  `DELETED_AUTHOR` in the registry returned, which `authors` names "Deleted user" (`people`).
	  The file on disk is not changed.
	- A deleted person's own folder moved to a folder of its own when they went, and
	  reads as by "Deleted user" (`sketch.variant_folders`, `people`). One left under
	  their username from before that stays hidden, and a later holder is never shown
	  as its author (`stale`).
	"""
	adopted_by = {e.get("author") for e in registry.values() if isinstance(e, dict)}
	since = holders(adopted_by - {DELETED_AUTHOR})
	shown = {}
	for path, entry in registry.items():
		if isinstance(entry, dict) and entry.get("author") and entry["author"] != DELETED_AUTHOR:
			if not belongs(entry["author"], entry.get("at"), since):
				entry = {**entry, "author": DELETED_AUTHOR}
		shown[path] = entry

	found = {**authors(tree_paths), **adopted_authors(shown)}
	for username in stale(name, found):
		found.pop(username, None)

	return found, shown


def holders(usernames) -> dict:
	"""{username: when that account was made} for every account that holds one of these names, enabled or not.

	A deleted person's folder (`is_deleted_folder`) is nobody's.
	"""
	usernames = {u for u in usernames if u and not is_deleted_folder(u)}
	if not usernames:
		return {}

	rows = frappe.get_all("User", filters={"username": ["in", list(usernames)]}, fields=["username", "creation"])
	return {row.username: row.creation for row in rows}


def belongs(username: str, when, since: dict) -> bool:
	"""Is a row made at `when` that names `username` the work of the account that holds the name now?

	A username is free again once its person is deleted, and the account that takes it
	is that name's from the moment it was made. A row older than that account was a
	deleted person's. `since` is `holders(...)` for the names asked about. A row whose
	time is missing or unreadable cannot show it is the holder's, so it is not.

	`sketch.user_hooks.forget_username(before=...)` is this rule as a query.
	"""
	if username not in since:
		return False

	at = parse_time(when)
	return at is not None and at >= since[username]


def parse_time(value):
	"""A stored time as a naive datetime, as Frappe keeps them, or None when there is none or it does not parse."""
	if not value:
		return None

	try:
		at = frappe.utils.get_datetime(value)
	except (ValueError, TypeError, OverflowError):
		return None

	return at if isinstance(at, datetime) and at.tzinfo is None else None


def stale(name: str, usernames) -> set:
	"""The usernames whose folder in this Prototype is older than the account that holds the name now.

	The folder's age is when the first version that held a file in it was made
	(`variant_order.first_held`). One older than the account is a deleted person's
	(`belongs`). A folder no version holds yet is the holder's: their agent wrote it
	and has not committed.

	A folder whose first version was pruned before its time was kept has no age. It
	is the holder's only when that is certain (`surely_theirs`), and a deleted
	person's otherwise, so their work is never credited to whoever took the name.
	"""
	from sketch import variant_order

	since = holders(usernames)
	if not since:
		return set()

	first: dict = {}
	unknown = set()
	for path, at in variant_order.first_held(name).items():
		who = author_of_path(path)
		if who not in since:
			continue

		at = parse_time(at)
		if at is None:
			# Pruned, so older than every time that is known.
			unknown.add(who)
		elif who not in first or at < first[who]:
			first[who] = at

	gone = {who for who, at in first.items() if who not in unknown and not belongs(who, at, since)}
	return gone | {who for who in unknown if not surely_theirs(name, who, since[who])}


def surely_theirs(name: str, username: str, joined) -> bool:
	"""Is every folder of `username` here the work of the account that holds it now, whatever its age?

	It is when that account is older than the Prototype, which no folder in it can be,
	or when that account holds a seat on it now: a deleted person's seat goes with them.
	A teammate the owner took off keeps their folder but not their seat, so it also is
	when the account worked here: a version that names it, or a file its agent added to
	the folder (`badges.stamp`), no older than the account. A deleted person's versions
	name nobody (`versions.forget_author`), and everything they added is older than
	whoever took the name after them (`belongs`).
	"""
	from sketch import badges, versions

	made = frappe.db.get_value(PROTOTYPE, name, "creation")
	if made and joined <= made:
		return True

	user = frappe.db.get_value("User", {"username": username}, "name")
	if is_editor(name, user):
		return True

	since = ["creation", ">=", joined]
	if frappe.get_all(versions.VERSION, filters=[["prototype", "=", name], ["author", "=", username], since], limit=1):
		return True

	added = [["prototype", "=", name], ["path", "like", f"{folder(username)}%"], since]
	return bool(frappe.get_all(badges.STAMP, filters=added, limit=1))
