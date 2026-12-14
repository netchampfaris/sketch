# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Where a person's variant folder goes when the person does.

An invited editor's agent writes `src/variants/@<username>/` in someone else's Prototype.
A username is free again once its person is deleted, so their folder cannot keep it: the
next account to take the name would be shown as the author of the old variants, and could
read and delete them as its own.

- **Deleted** (`move_out`). Each folder moves to a folder named `-deleted-<n>`
  (`sharing.DELETED_FOLDER`), one per person per Prototype, and a number is never used
  twice in one Prototype. A username starts with a letter, so no account's folder can be
  one, and nobody's agent can write there. The variants stay suggestions the owner can
  make the default or delete, shown as by "Deleted user" (`sharing.people`). A variant the
  owner adopted is in `adopted/` already and does not move.
- **Merged into someone** (`move_to`). The folder moves into the folder of the person
  merged into, or into a `merged/` folder inside it when a name there is taken.

Each move is one version of the Prototype, so its History shows it and a restore can go
back past it. What points at a moved variant follows it: its threads, its "new" mark and
who has seen it, branch links, and its place in its set (`variant_order.moved`). Every
file the folder ever held is forgotten (`variant_order.forget`), so a later holder of the
username is not taken for the old person (`sharing.stale`).

A restore or an undo of a version from before a move would bring a file back under the
old folder. `rehome` puts it where the move put that folder instead (`_moves_since`).
"""

import os

import frappe

from sketch import (
	badges,
	comments,
	editor_variants,
	prototype_files,
	sharing,
	snapshots,
	variant_branches,
	variant_order,
	versions,
)

PROTOTYPE = "Sketch Prototype"
#: Where a merged person's variants go inside the folder of the person merged into, when a name there is taken.
MERGED = "merged"


def holding(username: str) -> list[str]:
	"""The Prototypes whose tree has a folder for `username`, a seat or not: a teammate the owner took off keeps theirs."""
	if not username or sharing.is_deleted_folder(username):
		return []

	return [
		name
		for name in frappe.get_all(PROTOTYPE, pluck="name", order_by="creation asc")
		if os.path.isdir(os.path.join(prototype_files.prototype_dir(name), sharing.folder(username)))
	]


def count(username: str, names) -> tuple[int, int]:
	"""(their variants in these Prototypes, how many more an owner adopted from them).

	Their variants are the `.vue` files in their folder, the ones `move_out` keeps as
	suggestions. An adopted one sits in adopted/ with them as its author.
	"""
	from sketch import editor_variants

	root, variants, adopted = sharing.folder(username), 0, 0
	for name in names:
		paths = _paths(name)
		variants += sum(1 for path in paths if path.startswith(root) and path.endswith(".vue"))
		# Only a registry that exists: reading a missing one leaves its error in the response's messages.
		if sharing.ADOPTED_FILE in paths:
			registry = editor_variants.read_registry(name)
			adopted += sum(
				1 for row in registry.values() if isinstance(row, dict) and row.get("author") == username
			)

	return variants, adopted


def move_out(username: str) -> list[str]:
	"""Move a deleted person's folder in every Prototype to a `-deleted-<n>` folder. Returns the Prototypes changed."""
	if not username:
		return []

	changed, root = [], sharing.folder(username)
	for name in holding(username):
		into = sharing.folder(free_folder(name))
		moves = {path: _rebase(path, root, into) for path in _paths(name) if path.startswith(root)}
		if move(name, moves, frappe._("Kept a deleted person's variants as suggestions")):
			changed.append(name)

	_forget(root)
	return changed


def move_to(old: str, user: str) -> list[str]:
	"""Move the folder of `old` to the folder of `user` in every Prototype, after a merge. Returns the Prototypes changed.

	`user` gets a username only when a folder moves to it (`user_hooks.ensure_username`).
	The old folder is forgotten either way, as for a delete.
	"""
	from sketch import user_hooks

	if not old:
		return []

	changed, root = [], sharing.folder(old)
	held = holding(old)
	new = held and (frappe.db.get_value("User", user, "username") or user_hooks.ensure_username(user))
	there = sharing.folder(new) if new else ""
	for name in held:
		paths = _paths(name)
		theirs = [p for p in paths if p.startswith(root)]
		taken = {p for p in paths if p.startswith(there)}
		into = there
		if any(_rebase(p, root, there) in taken for p in theirs):
			into = _free_subfolder(there, MERGED, taken)

		moves = {path: _rebase(path, root, into) for path in theirs}
		if move(name, moves, frappe._("Moved a merged account's variants to @{0}").format(new)):
			changed.append(name)

	_forget(root)
	return changed


def _forget(root: str) -> None:
	"""Forget every file under folder `root` in every Prototype: a deleted or merged person's, moved or not."""
	for name in variant_order.naming(root):
		_keep(name)
		variant_order.forget(name, [path for path in variant_order.first_held(name) if path.startswith(root)])
	badges.forget_folder(root)


def move_left_behind(name: str) -> list:
	"""Move the files people deleted before `move_out` existed left in this Prototype. Returns the versions made.

	A file is theirs when nobody holds its folder's username now, or when the account
	that holds it is newer than the file's first version (`variant_order.first_held`).
	A file whose first version was pruned before its time was kept is theirs unless the
	folder surely is the holder's (`sharing.stale`). A file no version holds yet is the
	holder's: their agent wrote it and has not committed. One version per person, so no
	write is larger than their folder. The files of theirs that are gone already are
	forgotten too, so they don't make the holder look older than their account.
	"""
	held = variant_order.first_held(name)
	on_disk = set(_paths(name))
	paths = [
		p
		for p in on_disk | set(held)
		if sharing.is_editor_path(p) and not sharing.is_deleted_folder(sharing.author_of_path(p))
	]
	if not paths:
		return []

	since = sharing.holders({sharing.author_of_path(p) for p in paths})
	theirs: dict[str, list[str]] = {}
	for path in paths:
		who = sharing.author_of_path(path)
		if _left_behind(name, path, who, since, held):
			theirs.setdefault(who, []).append(path)

	made = []
	for who, files in sorted(theirs.items()):
		root, into = sharing.folder(who), sharing.folder(free_folder(name))
		moves = {path: _rebase(path, root, into) for path in sorted(files) if path in on_disk}
		version = move(name, moves, frappe._("Kept a deleted person's variants as suggestions"))
		if version:
			made.append(version)
		_keep(name)
		variant_order.forget(name, [path for path in files if path not in on_disk])

	return made


def _left_behind(name: str, path: str, who: str, since: dict, held: dict) -> bool:
	if who not in since:
		return True

	if path not in held:
		return False

	if sharing.parse_time(held[path]) is None:
		return not sharing.surely_theirs(name, who, since[who])

	return not sharing.belongs(who, held[path], since)


def free_folder(name: str, taken=()) -> str:
	"""The first `-deleted-<n>` folder name this Prototype never held, nor `taken`.

	A number dismissed since stays used: its threads, and a restore, still name it.
	"""
	paths = [*_paths(name), *variant_order.first_held(name)]
	held = {sharing.author_of_path(p) for p in paths} | set(taken)
	n = 1
	while f"{sharing.DELETED_FOLDER}{n}" in held:
		n += 1

	return f"{sharing.DELETED_FOLDER}{n}"


def _free_subfolder(root: str, base: str, taken: set) -> str:
	n, sub = 1, base
	while any(p.startswith(f"{root}{sub}/") for p in taken):
		n += 1
		sub = f"{base}-{n}"

	return f"{root}{sub}/"


def _paths(name: str) -> list[str]:
	return [row["path"] for row in prototype_files.list_files(name)]


def _rebase(path: str, root: str, into: str) -> str:
	"""`path` under folder `root`, as it reads under folder `into`."""
	return into + path[len(root) :]


def move(name: str, moves: dict, prompt: str):
	"""Move files ({old path: new path}) as one version, with everything that points at them. Returns the version.

	A rename (`prototype_files.move_files`): no quota counts a file twice or refuses
	it. Each file keeps its modified time, and so does a file whose branch link is
	relinked, so the Prototype's "Updated" time stays: its owner changed nothing. One
	file gets a nanosecond more than the newest, so an open Viewer and the thumbnail
	still see a change (`prototype_files.revision`). A rollback of the transaction
	undoes the renames and the relinks (`_keep`). The version is marked
	`versions.MOVED_FOLDER`, so a restore finds where the files went (`rehome`).
	"""
	if not moves:
		return None

	doc = frappe.get_doc(PROTOTYPE, name)
	versions.lock(name)
	kept = _keep(name)
	times = prototype_files.file_times(name)
	# Whatever is pending on these files is filed first, under its author's name.
	versions.commit_before(doc, frappe._("Changes before variants moved"), list(moves))
	prototype_files.move_files(name, moves)
	kept["steps"].append(("move", dict(moves)))
	for old in moves:
		kept["times"].setdefault(old, times.get(old))
	for old, new in moves.items():
		versions.note(name, old, versions.DELETED)
		versions.note(name, new, versions.ADDED)

	for old, new in moves.items():
		if old.endswith(".vue"):
			was, now = editor_variants.option_of(old), editor_variants.option_of(new)
			follow(name, old, new)
			meta = editor_variants.meta_at(name, new)
			if meta:
				changes = variant_branches.when_renamed(name, was, now, meta)
				_keep_files(name, kept, changes)
				variant_branches.write(name, changes)

	_keep_times(name, times, moves)
	version = versions.commit(doc, prompt, source="App", action=versions.MOVED_FOLDER)
	variant_order.moved(name, moves)
	return version


def _keep_times(name: str, times: dict, moves: dict) -> None:
	"""Every file keeps the time it had before the move; one moved file gets a nanosecond more than the newest."""
	root = prototype_files.prototype_dir(name)
	for path, at in times.items():
		absolute = os.path.join(root, moves.get(path, path))
		if os.path.isfile(absolute):
			os.utime(absolute, ns=(at, at))
	if times:
		newest = max(times.values()) + 1
		os.utime(os.path.join(root, min(moves.values())), ns=(newest, newest))
	prototype_files.sync_tree_modified(name)


# -------------------------------------------------------------------- rollback

_KEPT = "sketch_variant_folders_kept"


def _keep(name: str) -> dict:
	"""What this transaction changed on disk in a Prototype, so a rollback can undo it. Returns its entry.

	Files and `first-seen.json` are on disk, outside the transaction: a rollback (a
	merge core refused, a later Prototype that failed, the patch's savepoint) would
	leave them moved with no version that says so. The entry notes `first-seen.json`
	as it was, and `move` adds each rename and the text of each file it relinks. A
	rollback undoes those and nothing else (`_put_back_all`), before the database lets
	go of the Prototype's row, so no other writer's work is in the way.
	"""
	kept = getattr(frappe.local, _KEPT, None)
	if kept is None:
		kept = {}
		setattr(frappe.local, _KEPT, kept)
		frappe.db.before_rollback.add(_put_back_all)
		frappe.db.after_commit.add(_drop_kept)
	if name not in kept:
		kept[name] = {"seen": _read_bytes(variant_order.state_path(name)), "steps": [], "times": {}}
	return kept[name]


def _keep_files(name: str, kept: dict, paths) -> None:
	root = prototype_files.prototype_dir(name)
	for path in paths:
		absolute = os.path.join(root, path)
		kept["steps"].append(("file", path, _read_bytes(absolute)))
		kept["times"].setdefault(path, os.stat(absolute).st_mtime_ns if os.path.isfile(absolute) else None)


def _drop_kept() -> None:
	setattr(frappe.local, _KEPT, None)


def _put_back_all() -> None:
	kept = getattr(frappe.local, _KEPT, None) or {}
	_drop_kept()
	for name, state in kept.items():
		_put_back(name, state)


def put_back(name: str) -> None:
	"""Undo what this transaction did to one Prototype's files: its savepoint is about to roll back."""
	kept = getattr(frappe.local, _KEPT, None) or {}
	if name in kept:
		_put_back(name, kept.pop(name))


def _put_back(name: str, state: dict) -> None:
	try:
		root = prototype_files.prototype_dir(name)
		if os.path.isdir(root):
			# Last step first: a relinked file may be a moved one, at its new path.
			for step in reversed(state["steps"]):
				if step[0] == "file":
					_put_file(root, step[1], step[2])
				else:
					_unmove(name, root, step[1])
			for path, at in state["times"].items():
				if at is not None and os.path.isfile(os.path.join(root, path)):
					os.utime(os.path.join(root, path), ns=(at, at))
			prototype_files.sync_tree_modified(name)

		seen = variant_order.state_path(name)
		if state["seen"] is None:
			if os.path.exists(seen):
				os.remove(seen)
		else:
			snapshots._write_atomic(seen, state["seen"])
	except Exception:
		frappe.logger("sketch").error(
			f"could not put back the variants of {name} after a rollback", exc_info=True
		)


def _put_file(root: str, path: str, data) -> None:
	absolute = os.path.join(root, path)
	if data is None:
		if os.path.isfile(absolute):
			os.remove(absolute)
	else:
		snapshots._write_atomic(absolute, data)


def _unmove(name: str, root: str, moves: dict) -> None:
	for old, new in moves.items():
		source, target = os.path.join(root, new), os.path.join(root, old)
		if os.path.isfile(source) and not os.path.lexists(target):
			os.makedirs(os.path.dirname(target), exist_ok=True)
			os.replace(source, target)
			prototype_files._prune_empty_dirs(name, os.path.dirname(source))


def _read_bytes(path: str):
	try:
		with open(path, "rb") as handle:
			return handle.read()
	except OSError:
		return None


def follow(name: str, old: str, new: str) -> None:
	"""What points at a variant file points at it at `new`: threads, its "new" stamp, and who has seen it."""
	comments.move_tile_option(name, editor_variants.option_of(old), editor_variants.option_of(new))
	badges.moved(name, old, new)


# -------------------------------------------------------------------- restore and undo


def _moves_since(name: str, sequence: int) -> dict[str, str]:
	"""{old path: new path} for every file a move after version `sequence` took out of its folder.

	A move is a version marked `versions.MOVED_FOLDER` (`move`): it deletes files under
	one person's folder and adds the same names under one other folder. A path moved
	twice (merged, then deleted) maps to where it is now.
	"""
	rows = frappe.get_all(
		versions.VERSION,
		filters={"prototype": name, "sequence": [">", sequence], "action": versions.MOVED_FOLDER},
		fields=["changes"],
		order_by="sequence asc",
	)
	out: dict[str, str] = {}
	for row in rows:
		changes = versions._parse(row.changes)
		added = [r.get("path") for r in changes if r.get("action") == versions.ADDED]
		for change in changes:
			path = change.get("path")
			if change.get("action") != versions.DELETED or not sharing.is_editor_path(path):
				continue

			root = _root(path)
			rest = path[len(root) :]
			into = [p[: -len(rest)] for p in added if p.endswith("/" + rest) and not p.startswith(root)]
			if len(into) == 1:
				out.update({old: into[0] + rest for old, new in out.items() if new == path})
				out.setdefault(path, into[0] + rest)

	return out


def _departed_paths(name: str, paths, sequence: int, made) -> set[str]:
	"""The editor paths of version `sequence` (made at `made`) whose folder was a person's who is gone.

	A folder is when its username is not the work of the account that holds it now
	(`sharing.belongs`): nobody holds it, or that account is newer than the file. The
	file is as old as the first of the unbroken run of versions up to `sequence` that
	held it (`_held_since`): a version from after the next holder came can still hold
	the old person's file, and a file that left and came back is the new one.
	A `-deleted-<n>` folder is nobody's and stays where it is.
	"""
	folders = {path: sharing.author_of_path(path) for path in paths if sharing.is_editor_path(path)}
	folders = {path: who for path, who in folders.items() if who and not sharing.is_deleted_folder(who)}
	since = sharing.holders(set(folders.values()))
	gone = {path for path, who in folders.items() if not sharing.belongs(who, made, since)}
	ask = [path for path in folders if path not in gone]
	held = _held_since(name, ask, sequence, made) if ask else {}
	return gone | {path for path in ask if not sharing.belongs(folders[path], held[path], since)}


def _held_since(name: str, paths, sequence: int, made, page: int = 50) -> dict:
	"""{path: when the first version of the unbroken run up to `sequence` that holds it was made}.

	Read newest first, a page at a time, and only until every path's run has ended.
	A pruned version leaves no gap: the run goes on over it.
	"""
	first = dict.fromkeys(paths, made)
	open_ = set(paths)
	start = 0
	while open_:
		rows = frappe.get_all(
			versions.VERSION,
			filters={"prototype": name, "sequence": ["<=", sequence]},
			fields=["manifest", "creation"],
			order_by="sequence desc",
			limit_start=start,
			limit_page_length=page,
		)
		for row in rows:
			manifest = versions._parse_manifest(row.manifest)
			for path in list(open_):
				if path in manifest:
					first[path] = row.creation
				else:
					open_.discard(path)
			if not open_:
				break
		if len(rows) < page:
			break
		start += page

	return first


def _leaving(name: str, paths, sequence: int) -> tuple[set, dict]:
	"""Which of `paths`, as version `sequence` held them, can't come back where they were: (paths, earlier moves).

	A file a later move took out of its folder (`_moves_since`), and a file of a departed
	person's folder (`_departed_paths`).
	"""
	paths = [path for path in paths if sharing.is_editor_path(path)]
	if not paths:
		return set(), {}

	made = frappe.db.get_value(versions.VERSION, {"prototype": name, "sequence": sequence}, "creation")
	earlier = _moves_since(name, sequence)
	return {path for path in paths if path in earlier} | _departed_paths(name, paths, sequence, made), earlier


def cannot_come_back(name: str, paths, sequence: int) -> bool:
	"""Would writing `paths` as version `sequence` held them put a file in a folder a move emptied, or a departed person's?"""
	return bool(_leaving(name, paths, sequence)[0])


def rehome(name: str, target: dict, current: dict, sequence: int) -> tuple[dict, dict]:
	"""A tree to restore ({path: sha}) with no file back in a folder a person left: (tree, {old path: new path}).

	`target` is version `sequence`'s tree as the restore would leave it, `current` the tree
	now. A file a later move took out of its folder comes back where that move put it, so
	it is the same suggestion with its threads. A file of a departed person's folder that
	no move took (it was gone already) goes where the move put the rest of that folder,
	or to a new `-deleted-<n>` folder, one per person. A file of the folder's present
	holder stays where it is, and so does a file already where one would go: the one
	coming back goes beside it, in a `merged/` folder.
	"""
	back = [path for path, sha in target.items() if current.get(path) != sha]
	leaving, earlier = _leaving(name, back, sequence)
	if not leaving:
		return target, {}

	# Where each moved folder went: a file of it that no move took goes there too.
	went = {}
	for old, new in earlier.items():
		rest = old[len(_root(old)) :]
		went.setdefault(_root(old), new[: -len(rest)])

	out = {path: sha for path, sha in target.items() if path not in leaving}
	for path in leaving:
		if path in current:
			# The present holder's own file at that path stays.
			out[path] = current[path]

	fresh: dict[str, str] = {}
	spill: dict[str, str] = {}
	taken = {sharing.author_of_path(p) for p in (*out, *current)}
	rehomed = {}
	for path in sorted(leaving):
		root = _root(path)
		if path in earlier:
			new = earlier[path]
		elif root in went:
			new = _rebase(path, root, went[root])
			if new in out or new in current:
				# Someone's file is there already: it stays, and this one goes beside it.
				if root not in spill:
					spill[root] = _free_subfolder(went[root], MERGED, {*out, *current})
				new = _rebase(path, root, spill[root])
		else:
			if root not in fresh:
				fresh[root] = free_folder(name, taken | set(fresh.values()))
			new = _rebase(path, root, sharing.folder(fresh[root]))
		out[new] = target[path]
		rehomed[path] = new

	return out, rehomed


def _root(path: str) -> str:
	return sharing.folder(sharing.author_of_path(path))
