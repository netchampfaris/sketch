# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""The version log of one Prototype: what changed, and the prompt that asked.

`name` is always the Prototype's hash primary key (doc.name), never its slug.
A slug is unique per owner only, so two users can both hold `dashboard`.

A write tool notes its change and records nothing. The note lands in the
Prototype's `pending_changes` list, folded by path. The agent calls `commit`
once at the end of the user request. That writes one Sketch Prototype Version
row from the whole pending list and clears it, so one request makes one
version however many tool calls it took.

A Version stores the prompt, the time, the file names, and a manifest: the hash
of every file in the tree after it (`sketch/snapshots.py` holds the bytes). So
any version can be restored. A restore is itself recorded as a new version, of
kind Restore, which means it can be undone the same way. History is never
rewritten. The kinds are Request (a `commit`), Restore, and Created (the
first version of a new or forked Prototype).

A row recorded before manifests existed has an empty one, and cannot be
restored.
"""

import json
import os
import re

import frappe
from frappe.query_builder import Order

from sketch import badges, events, sharing, snapshots, thumbnails

ADDED = "added"
MODIFIED = "modified"
DELETED = "deleted"

PROTOTYPE = "Sketch Prototype"
VERSION = "Sketch Prototype Version"

REQUEST = "Request"
RESTORE = "Restore"
CREATED = "Created"

#: What one of the App's own actions did, in a version's `action`, for its Undo to check.
MADE_DEFAULT = "Made Default"
KEPT_ONLY = "Kept Only"
DELETED_VARIANT = "Deleted Variant"
DELETED_OPTION = "Deleted Option"
#: Not an action anyone undoes: a person's variant folder moved when they were deleted or merged
#: (`sketch.variant_folders.move`), so a restore can find where their files went.
MOVED_FOLDER = "Moved Folder"

#: Versions saved before `action` existed say what they did in the prompt only.
#: Each pattern's group is the option's label. Straight quotes are what versions
#: before the curly ones were saved with.
_OLD_WORDING = {
	MADE_DEFAULT: re.compile(r"Made [\u201c\"](.*)[\u201d\"] the default for "),
	KEPT_ONLY: re.compile(r"Kept \u201c(.*)\u201d as the only option of "),
	DELETED_VARIANT: re.compile(r"Deleted the variant \u201c(.*)\u201d$"),
}


def lock(name: str) -> None:
	"""Hold the Prototype row until this transaction ends.

	Every writer of the tree takes it first, so a write waits for a restore
	(or a commit) in flight and never lands in the middle of one.
	"""
	frappe.db.get_value(PROTOTYPE, name, "name", for_update=True)


def forget_author(username: str, before=None) -> int:
	"""Hand a deleted editor's versions to `sharing.DELETED_AUTHOR`. Returns how many.

	An editor reads, and undoes, their own versions by username (`sketch.mcp.tools`,
	`sketch.editor_variants.undo_delete`), so a later account that takes the same
	username would otherwise read the first person's prompts and be shown as theirs.
	With `before`, only the versions made before then.
	"""
	if not username:
		return 0

	filters = {"author": username}
	if before:
		filters["creation"] = ["<", before]
	count = frappe.db.count(VERSION, filters)
	if count:
		frappe.db.set_value(VERSION, filters, "author", sharing.DELETED_AUTHOR, update_modified=False)

	return count


def names(username: str) -> bool:
	"""Does a version still name `username`: as its author (`forget_author`), or by a file in their folder it holds?"""
	if not username:
		return False

	if frappe.db.exists(VERSION, {"author": username}):
		return True

	held = f"%{sharing.folder(username)}%"
	return bool(
		frappe.get_all(
			VERSION, or_filters=[["changes", "like", held], ["manifest", "like", held]], limit=1, pluck="name"
		)
	)


def count_fresh(doctype: str, **filters) -> int:
	"""How many rows match, counting every row committed before this read.

	For a cap checked under a lock. A plain count reads the snapshot this
	request took at its first read (MariaDB's repeatable read), so after waiting
	on a lock it still misses the row the lock's holder just committed. A
	locking read reads the newest rows.

	Call it after inserting the new row, and refuse when the count is over the
	cap. The locking read also locks the gap after the last match, up to the
	next owner's (or Prototype's) first row. Counted before the insert, two
	neighbours each held that gap and then each inserted into it, and MariaDB
	killed one with a deadlock. Counted after, nobody inserts into a gap after
	locking one.
	"""
	table = frappe.qb.DocType(doctype)
	query = frappe.qb.from_(table).select(table.name).for_update()
	for field, value in filters.items():
		query = query.where(table[field] == value)

	return len(query.run())


def refuse_past(savepoint: str, cap: int, message: str, doctype: str, **filters) -> None:
	"""The end of a cap: the caller took a lock, opened `savepoint` and inserted the new row.

	Counts with `count_fresh`. Over `cap`, rolls back to `savepoint` and throws
	`message` as a ValidationError, so the refused row is gone whoever catches
	it. Otherwise releases the savepoint.
	"""
	if count_fresh(doctype, **filters) > cap:
		frappe.db.rollback(save_point=savepoint)
		frappe.throw(message, frappe.ValidationError)

	frappe.db.release_savepoint(savepoint)


def note(name: str, path: str, action: str, by: str | None = None) -> None:
	"""Fold one change into the pending list of this Prototype.

	`action` is one of ADDED, MODIFIED or DELETED. Nothing is recorded until
	`commit` runs. `by` is the username of an invited editor whose agent made
	the change, and None for the owner's.
	"""
	if not path:
		return

	changes = pending(name, everyone=True)
	_fold(changes, path, action, by)
	_set_pending(name, changes)


def note_write(name: str, paths: list[str], existed: set[str], by: str | None = None) -> None:
	"""Fold a batch of written paths into the pending list.

	A path in `existed` was already on disk before the write, so it is a
	modification. Every other path is an addition.
	"""
	existed = existed or set()
	changes = pending(name, everyone=True)
	for path in paths or []:
		if path:
			_fold(changes, path, MODIFIED if path in existed else ADDED, by)
			if path not in existed:
				# A variant added now is new to everyone but its author (`sketch.badges`).
				badges.stamp(name, path)

	_set_pending(name, changes)


def pending(name: str, by: str | None = None, everyone: bool = False) -> list[dict]:
	"""The changes noted since the last version, oldest first.

	Each row is {"path", "action"}. One path holds one row. Only the changes of
	one person: the owner's by default, or the invited editor `by`. A person's
	commit files their own changes and leaves everybody else's pending, so a
	version never claims work its author did not make. `everyone` returns all
	of them, each row with its `by`.
	"""
	rows = _parse(frappe.db.get_value(PROTOTYPE, name, "pending_changes"))
	if everyone:
		return rows

	return [{"path": r.get("path"), "action": r.get("action")} for r in rows if r.get("by") == by]


def pending_count(name: str, by: str | None = None) -> int:
	"""How many files changed since the last version."""
	return len(pending(name, by))


def commit(
	doc,
	prompt: str,
	summary: str | None = None,
	source: str | None = None,
	by: str | None = None,
	action: str | None = None,
	label: str | None = None,
):
	"""Record the pending changes as one version. Returns the version doc.

	Returns None and changes nothing when nothing is pending, so a second
	`commit` in one request is a no-op and never a duplicate row. Raises
	frappe.ValidationError when the prompt is blank. The prompt is stored
	verbatim: no trim of inner whitespace, no truncation, no HTML strip.

	`prompt` and `summary` set `ignore_xss_filter` on the doctype, so Frappe
	stores them raw. Without it `_sanitize_content` runs `sanitize_html` on any
	prompt that holds `<` or `>`, and the person reads back text they never
	typed. Neither field is ever rendered as HTML: the SPA history dialog
	prints both through Vue interpolation (`{{ version.prompt }}` in
	frontend/src/components/PrototypeHistoryDialog.vue), which escapes them.

	The caller resolves the Prototype through prototype.resolve_owned first,
	which is permission-checked, so the row is written with ignore_permissions
	and the Prototype's owner.

	`by` is the username of an invited editor. Their commit files their own
	pending changes, and the version carries their name (`author`). The owner's
	commit (`by` None) files the owner's changes and leaves an editor's alone.

	`action` is one of ACTIONS, set by the App's own actions so their Undo knows
	what the version did without reading the prompt; `label` is the option it named.
	"""
	if not (prompt or "").strip():
		frappe.throw(frappe._("A version needs the user prompt"), frappe.ValidationError)

	# Two commits on one Prototype queue here, so they cannot read the same
	# pending list or the same maximum sequence and write two rows for one request.
	lock(doc.name)

	changes = pending(doc.name, by)
	if not changes:
		return None

	version = record(
		doc,
		REQUEST,
		prompt,
		changes,
		snapshots.capture(doc.name),
		summary=summary,
		source=source,
		author=by,
		action=action,
		label=label,
	)
	_set_pending(doc.name, [r for r in pending(doc.name, everyone=True) if r.get("by") != by])
	events.record(events.VERSION_COMMITTED, prototype=doc.name, detail=source or "Agent")
	return version


def commit_before(doc, prompt: str, paths, by: str | None = None) -> None:
	"""File what is pending before an action on `paths`, so the action's version holds the action only.

	The actor's own pending changes go first, under their name. So do anybody
	else's when one of `paths` is among them: the action's note would otherwise
	fold into that person's row, or drop it for a file added then deleted, and
	the action's version would not hold the file for Undo to bring back.
	"""
	lock(doc.name)
	commit(doc, prompt, source="App", by=by)
	touched = set(paths)
	others = dict.fromkeys(r.get("by") for r in pending(doc.name, everyone=True) if r.get("path") in touched)
	for other in others:
		if other != by:
			commit(doc, prompt, source="App", by=other)


def record(
	doc,
	kind: str,
	prompt: str,
	changes: list[dict],
	manifest: dict,
	restored_from: int | None = None,
	summary: str | None = None,
	source: str | None = None,
	author: str | None = None,
	action: str | None = None,
	label: str | None = None,
):
	"""Insert one version row. Returns the version doc.

	The one insert behind `commit`, `restore` and `record_created`. The caller
	holds the Prototype row `for update` already, so the sequence it reads
	here is its own.
	"""
	version = frappe.new_doc(VERSION)
	version.prototype = doc.name
	version.sequence = _next_sequence(doc.name)
	version.kind = kind
	version.restored_from = restored_from
	version.source = source
	version.author = author
	version.action = action
	version.action_label = label
	version.prompt = prompt
	version.summary = summary
	version.changes = json.dumps(changes)
	version.manifest = json.dumps(manifest)
	version.restorable = 1 if manifest else 0
	version.files_added = _count(changes, ADDED)
	version.files_modified = _count(changes, MODIFIED)
	version.files_deleted = _count(changes, DELETED)
	# The Version belongs to the person who owns the Prototype, so the
	# `if_owner` rules let that person read the history.
	version.owner = doc.owner
	version.insert(ignore_permissions=True)
	return version


def record_created(doc, prompt: str):
	"""Record version 1 of a Prototype that starts with files: every file added.

	Called by create and fork once the tree is written, so a restore can always
	go back to how the Prototype began.
	"""
	lock(doc.name)
	manifest = snapshots.capture(doc.name)
	return record(doc, CREATED, prompt, diff({}, manifest), manifest)


def restore(doc, sequence: int, dry_run: bool = False, source: str = "App") -> dict:
	"""Put the tree back as it was after version `sequence`.

	The restore is recorded as a new version, so history only grows and a
	restore can be undone by restoring the version before it. Changes still
	pending are committed first, so work the agent had not filed is not lost.

	Every file the version held comes back, invited editors' folders
	(`src/variants/@name/`) included: an option Keep only this removed, or an
	editor's file changed since, goes back as it was. A file whose folder moved
	since (its person was deleted or merged) comes back where the move put it,
	not under the old username (`variant_folders.rehome`). The owner is the one
	restoring, so writing there is allowed. An editor's file the version never
	held, one added after it, stays: a restore never deletes an editor's work.
	The new version's tree is the target plus those files, so restoring the
	version before it brings everything back the same way. The result names how
	many editor files stayed (`kept_editor_files`).

	Raises frappe.ValidationError for a version that does not exist or that was
	recorded before manifests did. With `dry_run` it only reports the files
	that would change. A restore that would change nothing records nothing.
	`source` says who asked: "App" for the Sketch UI, "Agent" for the MCP tool.
	"""
	from sketch import editor_variants, variant_folders

	target = _manifest_of(doc.name, sequence)
	if dry_run:
		current = snapshots.manifest(doc.name)
		restored, rehomed = variant_folders.rehome(
			doc.name, keep_newer_editor_files(current, target), current, sequence
		)
		# A moved file the restore writes into is not one it left alone.
		kept = count_newer_editor_files(current, {**target, **dict.fromkeys(rehomed.values())})
		changes = diff(current, restored)
		return {"sequence": sequence, "changes": changes, **_counts(changes), "kept_editor_files": kept}

	lock(doc.name)
	if pending(doc.name):
		commit(doc, f"Unsaved changes, kept before restoring version {sequence}")

	# Stored now, so the tree being replaced can always be put back.
	current = snapshots.capture(doc.name)
	# A file whose folder moved since (its person was deleted or merged) comes back where the move put it.
	restored, moved = variant_folders.rehome(doc.name, keep_newer_editor_files(current, target), current, sequence)
	kept = count_newer_editor_files(current, {**target, **dict.fromkeys(moved.values())})
	target = restored
	if kept or moved:
		_check_restored_tree(doc.name, target, current, kept)
	changes = diff(current, target)
	result = {"sequence": sequence, "changes": changes, **_counts(changes), "kept_editor_files": kept}
	if not changes:
		return {**result, "recorded": False}

	# The row goes in before the disk changes. If `apply` fails it puts the old
	# tree back and raises, and the rollback takes the row with it.
	version = record(
		doc,
		RESTORE,
		f"Restored version {sequence}",
		changes,
		target,
		restored_from=sequence,
		source=source,
	)
	snapshots.apply(doc.name, target, current)
	# A variant the restore moves between an editor's folder and `adopted/` takes its threads along.
	editor_variants.follow(doc.name, current, target, moved)
	thumbnails.request_refresh(doc.name)
	return {
		**result,
		"recorded": True,
		"sequence": version.sequence,
		"restored_from": sequence,
	}


def changes_of(name: str, sequence: int) -> list[dict]:
	"""The {"path", "action"} rows one version recorded, or [] when there is no such version."""
	return _parse(frappe.db.get_value(VERSION, {"prototype": name, "sequence": sequence}, "changes"))


def action_of(name: str, sequence: int) -> frappe._dict | None:
	"""What version `sequence` did: {"action", "label", "author"}, or None when there is no such version.

	`action` is empty for a version no App action made.
	"""
	row = frappe.db.get_value(
		VERSION,
		{"prototype": name, "sequence": sequence},
		["action", "action_label", "prompt", "author"],
		as_dict=True,
	)
	if not row:
		return None

	if row.action:
		return frappe._dict(action=row.action, label=row.action_label, author=row.author)

	# Only for versions saved before `action` existed: read the prompt's words.
	for action, wording in _OLD_WORDING.items():
		said = wording.match(row.prompt or "")
		if said:
			return frappe._dict(action=action, label=said.group(1), author=row.author)

	return frappe._dict(action=None, label=None, author=row.author)


def undo(doc, sequence: int, prompt: str, by: str | None = None, only: list[str] | None = None) -> dict:
	"""Put every file version `sequence` changed back as the version before left it, as a new version.

	`only` narrows it to those paths. Refused when any of them is not as that
	version left it, so a later write is never clobbered. A file the version
	added is deleted; one it deleted comes back.
	"""
	from sketch import prototype_files

	changed_since = frappe._("the page changed since. Ask your agent instead.")
	if sequence < 2:
		frappe.throw(changed_since, frappe.ValidationError)

	lock(doc.name)
	paths = only or [row["path"] for row in changes_of(doc.name, sequence) if row.get("path")]
	after = _manifest_of(doc.name, sequence)
	before = _manifest_of(doc.name, sequence - 1)
	if not paths:
		frappe.throw(changed_since, frappe.ValidationError)

	current = snapshots.capture(doc.name)
	for path in paths:
		if current.get(path) != after.get(path):
			frappe.throw(changed_since, frappe.ValidationError)

	back = {path: snapshots.read_blob(doc.name, before[path]).decode("utf-8") for path in paths if path in before}
	from sketch import variant_folders

	if variant_folders.cannot_come_back(doc.name, list(back), sequence - 1):
		# The file's folder moved when its person was deleted or merged, and the username may be someone else's now.
		frappe.throw(frappe._("its variant moved to another folder since, so it can't come back here."), frappe.ValidationError)
	_check_editor_folders(doc.name, back, [path for path in paths if path not in before and path in current])
	commit_before(doc, "Changes before an undo", paths, by)
	for path in paths:
		if path in back:
			prototype_files.write_files(doc.name, [{"path": path, "content": back[path]}])
			note(doc.name, path, MODIFIED if path in current else ADDED, by)
		elif path in current:
			prototype_files.delete_file(doc.name, path)
			note(doc.name, path, DELETED, by)

	version = commit(doc, prompt, source="App", by=by)
	# A variant the undo moves between an editor's folder and `adopted/` takes its threads along.
	from sketch import editor_variants

	undone = {path: sha for path, sha in current.items() if path not in paths}
	undone.update({path: before[path] for path in paths if path in before})
	editor_variants.follow(doc.name, current, undone)
	return {"sequence": version.sequence if version else None}


def _check_editor_folders(name: str, files: dict[str, str], removed: list[str]) -> None:
	"""Hold each editor folder this undo writes into to the editor quota.

	`files` ({path: content}) are written back and `removed` deleted. The MCP write
	checks the quota, and an undo writes files back too: without this a delete, a
	new file and an undo would take a folder past its cap.
	"""
	by_editor: dict[str, list[dict]] = {}
	for path, content in files.items():
		editor = sharing.author_of_path(path)
		if editor:
			by_editor.setdefault(editor, []).append({"path": path, "content": content})

	def undo_refusal(editor: str):
		"""Someone else's undo is told whose folder it would fill."""
		return lambda _kind, _count, _cap: frappe._(
			"This undo would put {0}'s folder past its {1} files or {2} KB. Delete some of their files, then undo again."
		).format(editor, sharing.MAX_EDITOR_FILES, sharing.MAX_EDITOR_BYTES // 1000)

	me = sharing.username_of(frappe.session.user)
	for editor, entries in by_editor.items():
		gone = [path for path in removed if sharing.author_of_path(path) == editor]
		sharing.check_quota(name, editor, entries, gone, None if editor == me else undo_refusal(editor))


def prune(doc, sequence: int, dry_run: bool = False) -> dict:
	"""Delete version `sequence` and every older one, then the blobs nobody needs.

	The current (newest) version is never deletable. A blob stays when a kept
	version's manifest names it or the tree on disk holds it. Returns
	{"deleted": rows, "freed_bytes": bytes}. With `dry_run` nothing is removed.
	"""
	if not dry_run:
		_lock_fresh(doc.name)

	latest = frappe.db.sql(
		"select max(sequence) from `tabSketch Prototype Version` where prototype = %s", doc.name
	)[0][0]
	if sequence < 1 or sequence >= (latest or 0):
		frappe.throw(
			frappe._("Only versions older than the current one can be deleted"), frappe.ValidationError
		)

	deleted = frappe.db.count(VERSION, {"prototype": doc.name, "sequence": ["<=", sequence]})
	if dry_run:
		freed = snapshots.collect(doc.name, _kept_blobs(doc.name, sequence), dry_run=True)
		return {"deleted": deleted, "freed_bytes": freed}

	# When each file first appeared is read from the versions that go, before they go: it places
	# each variant option, and says whose a teammate's folder is (`sharing.stale`).
	from sketch import variant_order

	variant_order.catch_up(doc.name)

	# Rows go first and are committed, so a failure from here on leaves only
	# orphan blobs, which the next prune clears. Never a row without its blobs.
	frappe.db.delete(VERSION, {"prototype": doc.name, "sequence": ["<=", sequence]})
	_lock_fresh(doc.name)
	freed = snapshots.collect(doc.name, _kept_blobs(doc.name, sequence))
	return {"deleted": deleted, "freed_bytes": freed}


def _kept_blobs(name: str, sequence: int) -> set[str]:
	"""Blobs a prune must keep: the tree on disk and every version after `sequence`."""
	keep = set(snapshots.manifest(name).values())
	for raw in frappe.get_all(
		VERSION, filters={"prototype": name, "sequence": [">", sequence]}, pluck="manifest"
	):
		keep.update(_parse_manifest(raw).values())
	return keep


def _lock_fresh(name: str) -> None:
	"""Commit, then lock, so the reads that follow see every commit before the lock.

	MariaDB's repeatable read keeps a request's first snapshot even after a
	`for update`. A prune reading through that stale snapshot could miss a
	version committed while it waited, and collect that version's blobs.
	"""
	frappe.db.commit()
	lock(name)


def history(name: str) -> list[dict]:
	"""Every version of this Prototype, newest first.

	Read with frappe.qb, which applies no permission check. The caller
	resolves the Prototype through prototype.resolve_owned first, and that is
	the check that guards this list.

	The manifest is never returned: it is the size of the tree, and the list
	only needs to know whether one exists (`restorable`).
	"""
	table = frappe.qb.DocType(VERSION)
	rows = (
		frappe.qb.from_(table)
		.select(
			table.name,
			table.sequence,
			table.kind,
			table.restored_from,
			table.source,
			table.author,
			table.prompt,
			table.summary,
			table.changes,
			table.files_added,
			table.files_modified,
			table.files_deleted,
			table.creation,
			table.restorable,
		)
		.where(table.prototype == name)
		.orderby(table.sequence, order=Order.desc)
		.run(as_dict=True)
	)
	for row in rows:
		row["changes"] = _parse(row.get("changes"))
		row["restorable"] = bool(row.get("restorable"))

	return rows


# ------------------------------------------------------------------ internals


def _set_pending(name: str, changes: list[dict]) -> None:
	"""Write the pending list back to the Prototype.

	set_value, never doc.save(): the Prototype has track_changes on, and a save
	would write a core Version row for every file the agent touches.
	"""
	frappe.db.set_value(
		PROTOTYPE, name, "pending_changes", json.dumps(changes), update_modified=True
	)


def _check_restored_tree(name: str, target: dict, current: dict, kept: int) -> None:
	"""Refuse a restore whose tree breaks the tree quotas (`prototype_files.check_tree`).

	The version passed them when it was written, but a restore also keeps the
	editor files added since (`keep_newer_editor_files`), and that union was
	never measured. `snapshots.apply` writes without a preflight, and a tree
	over its quotas refuses every later write, an overwrite included.

	A file is measured as the restore leaves it: the copy on disk when the
	restore keeps it as it is, the version's bytes when it writes them.
	"""
	from sketch import prototype_files

	def size(path: str, sha: str) -> int:
		if current.get(path) == sha:
			return os.path.getsize(prototype_files.safe_join(name, path))
		return len(snapshots.read_blob(name, sha))

	def refusal(kind: str, count: int, cap: int) -> str:
		if kind == "files":
			message = frappe._(
				"This restore keeps the {0} files invited editors added since, so the prototype would hold {1} files, more than {2}. Delete some files, then restore again."
			)
		elif kind == "bytes":
			message = frappe._(
				"This restore keeps the {0} files invited editors added since, so the prototype would hold {1} bytes, more than {2}. Delete some files, then restore again."
			)
		else:
			message = frappe._(
				"This restore keeps the {0} files invited editors added since, so the prototype would hold {1} folders, more than {2}. Delete some files, then restore again."
			)
		return message.format(kept, count, cap)

	prototype_files.check_tree(
		{path: size(path, sha) for path, sha in target.items()},
		prototype_files.folders_of(target),
		refusal,
	)


def keep_newer_editor_files(current: dict, target: dict) -> dict:
	"""`target` plus the editor files in `current` that it does not hold.

	A restore puts every file of the version back, an editor's included. What it
	never does is delete an editor's file the version predates: that work was
	not in the version, and the new version's tree keeps it.
	"""
	from sketch import sharing

	return {**{p: sha for p, sha in current.items() if sharing.is_editor_path(p)}, **target}


def count_newer_editor_files(current: dict, held: dict) -> int:
	"""How many editor files the restore left alone because the version never held them."""
	from sketch import sharing

	return sum(1 for p in current if sharing.is_editor_path(p) and p not in held)


def _fold(changes: list[dict], path: str, action: str, by: str | None = None) -> None:
	"""Merge one change into the list in place. One path, one entry.

	The collapse rules:
	- added then modified stays `added`
	- added then deleted removes the path (it never existed before this version)
	- modified then deleted becomes `deleted`
	- deleted then added becomes `modified`
	- otherwise the later action wins

	A path keeps the position of the first time it appears.
	"""
	for index, row in enumerate(changes):
		if row.get("path") != path:
			continue

		first = row.get("action")
		if first == ADDED and action == MODIFIED:
			return
		if first == ADDED and action == DELETED:
			changes.pop(index)
			return
		if first == MODIFIED and action == DELETED:
			row["action"] = DELETED
			return
		if first == DELETED and action == ADDED:
			row["action"] = MODIFIED
			return

		row["action"] = action
		return

	changes.append({"path": path, "action": action, **({"by": by} if by else {})})


def _next_sequence(name: str) -> int:
	"""The next 1-based sequence for this Prototype.

	`commit` holds the Prototype row `for update` before it reads anything, so
	no second commit can read this same maximum.
	"""
	last = frappe.db.sql(
		"""select max(sequence) from `tabSketch Prototype Version` where prototype = %s""",
		name,
	)
	return (last[0][0] or 0) + 1


def _manifest_of(name: str, sequence: int) -> dict:
	"""The stored manifest of one version. Raises when it cannot be restored."""
	row = frappe.db.get_value(VERSION, {"prototype": name, "sequence": sequence}, "manifest")
	if row is None:
		frappe.throw(frappe._("No version {0}").format(sequence), frappe.ValidationError)

	manifest = _parse_manifest(row)
	if not manifest:
		frappe.throw(
			frappe._("Version {0} can't be restored. It was recorded before restore existed.").format(
				sequence
			),
			frappe.ValidationError,
		)

	return manifest


def diff(old: dict, new: dict) -> list[dict]:
	"""The rows that take the tree `old` to the tree `new`, sorted by path.

	Each row is {"path", "action"}, in the shape this module already stores.
	"""
	rows = []
	for path in sorted(set(old) | set(new)):
		if path not in old:
			rows.append({"path": path, "action": ADDED})
		elif path not in new:
			rows.append({"path": path, "action": DELETED})
		elif old[path] != new[path]:
			rows.append({"path": path, "action": MODIFIED})

	return rows


def _counts(changes: list[dict]) -> dict:
	return {
		"files_added": _count(changes, ADDED),
		"files_modified": _count(changes, MODIFIED),
		"files_deleted": _count(changes, DELETED),
	}


def _count(changes: list[dict], action: str) -> int:
	return sum(1 for row in changes if row.get("action") == action)


def _parse(raw) -> list:
	"""A stored changes string back as a list. Never raises."""
	if not raw:
		return []

	try:
		changes = json.loads(raw)
	except ValueError:
		return []

	return changes if isinstance(changes, list) else []


def _parse_manifest(raw) -> dict:
	"""A stored manifest string back as a dict. Never raises."""
	try:
		manifest = json.loads(raw or "")
	except ValueError:
		return {}

	return manifest if isinstance(manifest, dict) else {}
