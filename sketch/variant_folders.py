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
old folder. `rehome` puts it where the move put that folder instead (`moves_since`).
"""

import os

import frappe

from sketch import (
	badges,
	comments,
	editor_variants,
	prototype_files,
	sharing,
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


def move_out(username: str) -> list[str]:
	"""Move a deleted person's folder in every Prototype to a `-deleted-<n>` folder. Returns the Prototypes changed."""
	changed, root = [], sharing.folder(username)
	for name in holding(username):
		into = sharing.folder(free_folder(name))
		moves = {path: _rebase(path, root, into) for path in _paths(name) if path.startswith(root)}
		if move(name, moves, frappe._("Kept a deleted person's variants as suggestions")):
			changed.append(name)

	_forget(root)
	return changed


def move_to(old: str, new: str) -> list[str]:
	"""Move the folder of `old` to the folder of `new` in every Prototype, after a merge. Returns the Prototypes changed."""
	changed, root, there = [], sharing.folder(old), sharing.folder(new)
	for name in holding(old):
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
	"""Forget every file `root` ever held, in every Prototype: the ones that moved, and the ones adopted or deleted before."""
	for name in variant_order.naming(root):
		variant_order.forget(name, [path for path in variant_order.first_held(name) if path.startswith(root)])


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

	The files are deleted before they are written, so the tree never holds both
	copies and no quota counts a file twice. A write the quotas refuse puts them back
	and raises. The Prototype's "Updated" time stays: its owner changed nothing.
	"""
	if not moves:
		return None

	doc = frappe.get_doc(PROTOTYPE, name)
	versions.lock(name)
	updated = frappe.db.get_value(PROTOTYPE, name, "tree_modified")
	# Whatever is pending on these files is filed first, under its author's name.
	versions.commit_before(doc, frappe._("Changes before variants moved"), list(moves))
	sources = {f["path"]: f["content"] for f in prototype_files.read_files(name, list(moves))}
	for old in moves:
		prototype_files.delete_file(name, old)
	try:
		prototype_files.write_files(
			name, [{"path": new, "content": sources[old]} for old, new in moves.items()]
		)
	except Exception:
		prototype_files.write_files(name, [{"path": old, "content": sources[old]} for old in moves])
		raise

	for old, new in moves.items():
		versions.note(name, old, versions.DELETED)
		versions.note(name, new, versions.ADDED)

	for old, new in moves.items():
		if old.endswith(".vue"):
			was, now = editor_variants.option_of(old), editor_variants.option_of(new)
			follow(name, old, new)
			meta = editor_variants.meta_at(name, new)
			if meta:
				variant_branches.write(name, variant_branches.when_renamed(name, was, now, meta))

	version = versions.commit(doc, prompt, source="App")
	variant_order.moved(name, moves)
	frappe.db.set_value(PROTOTYPE, name, "tree_modified", updated, update_modified=False)
	return version


def follow(name: str, old: str, new: str) -> None:
	"""What points at a variant file points at it at `new`: threads, its "new" stamp, and who has seen it."""
	comments.move_tile_option(name, editor_variants.option_of(old), editor_variants.option_of(new))
	badges.moved(name, old, new)


# -------------------------------------------------------------------- restore and undo


def moves_since(name: str, sequence: int) -> dict[str, str]:
	"""{old path: new path} for every editor file a move after version `sequence` took out of its folder.

	A move (`move`) is a version the App made, of no action of the owner's, that deletes
	files under one person's folder and adds the same names under one other folder. A
	path moved twice (merged, then deleted) maps to where it is now.
	"""
	rows = frappe.get_all(
		versions.VERSION,
		filters={
			"prototype": name,
			"sequence": [">", sequence],
			"kind": versions.REQUEST,
			"source": "App",
			"action": ["is", "not set"],
			"changes": ["like", "%src/variants/@%"],
		},
		fields=["changes"],
		order_by="sequence asc",
	)
	out: dict[str, str] = {}
	for row in rows:
		changes = versions._parse(row.changes)
		added = {
			r.get("path")
			for r in changes
			if r.get("action") == versions.ADDED and sharing.is_editor_path(r.get("path"))
		}
		for change in changes:
			path = change.get("path")
			if change.get("action") != versions.DELETED or not sharing.is_editor_path(path):
				continue

			root = sharing.folder(sharing.author_of_path(path))
			rest = path[len(root) :]
			into = [p[: -len(rest)] for p in added if p.endswith("/" + rest) and not p.startswith(root)]
			if len(into) == 1:
				out.update({old: into[0] + rest for old, new in out.items() if new == path})
				out.setdefault(path, into[0] + rest)

	return out


def departed_paths(paths, made) -> set[str]:
	"""The editor paths of a version made at `made` whose folder was a person's who is gone.

	A folder is when its username is not the work of the account that holds it now
	(`sharing.belongs`): nobody holds it, or that account is newer than the version.
	A `-deleted-<n>` folder is nobody's and stays where it is.
	"""
	folders = {path: sharing.author_of_path(path) for path in paths if sharing.is_editor_path(path)}
	folders = {path: who for path, who in folders.items() if who and not sharing.is_deleted_folder(who)}
	since = sharing.holders(set(folders.values()))
	return {path for path, who in folders.items() if not sharing.belongs(who, made, since)}


def cannot_come_back(name: str, paths, sequence: int) -> bool:
	"""Would writing `paths` as version `sequence` held them put a file in a folder a move emptied, or a departed person's?"""
	made = frappe.db.get_value(versions.VERSION, {"prototype": name, "sequence": sequence}, "creation")
	moved = moves_since(name, sequence)
	return any(path in moved for path in paths) or bool(departed_paths(paths, made))


def rehome(name: str, target: dict, current: dict, sequence: int) -> tuple[dict, dict]:
	"""A tree to restore ({path: sha}) with no file back in a folder a person left: (tree, {old path: new path}).

	`target` is version `sequence`'s tree as the restore would leave it, `current` the tree
	now. A file a later move took out of its folder (`moves_since`) comes back where that
	move put it, so it is the same suggestion with its threads. A file of a departed
	person's folder that no move took (it was gone already) goes to a new `-deleted-<n>`
	folder, one per person. A file of the folder's present holder stays where it is.
	"""
	made = frappe.db.get_value(versions.VERSION, {"prototype": name, "sequence": sequence}, "creation")
	back = [path for path, sha in target.items() if current.get(path) != sha and sharing.is_editor_path(path)]
	moved = moves_since(name, sequence) if back else {}
	leaving = {path for path in back if path in moved} | departed_paths(back, made)
	if not leaving:
		return target, {}

	# Where each moved folder went: a file of it that no move took goes there too.
	went = {}
	for old, new in moved.items():
		rest = old[len(_root(old)) :]
		went.setdefault(_root(old), new[: -len(rest)])

	out = {path: sha for path, sha in target.items() if path not in leaving}
	for path in leaving:
		if path in current:
			# The present holder's own file at that path stays.
			out[path] = current[path]

	fresh: dict[str, str] = {}
	taken = {sharing.author_of_path(p) for p in (*out, *current)}
	moves = {}
	for path in sorted(leaving):
		root = _root(path)
		if path in moved:
			new = moved[path]
		elif root in went:
			new = _rebase(path, root, went[root])
		else:
			if root not in fresh:
				fresh[root] = free_folder(name, taken | set(fresh.values()))
			new = _rebase(path, root, sharing.folder(fresh[root]))
		out[new] = target[path]
		moves[path] = new

	return out, moves


def _root(path: str) -> str:
	return sharing.folder(sharing.author_of_path(path))
