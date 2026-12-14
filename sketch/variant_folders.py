# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Where a person's variant folder goes when the person does.

An invited editor's agent writes `src/variants/@<username>/` in someone else's Prototype.
A username is free again once its person is deleted, so their folder cannot keep it: the
next account to take the name would be shown as the author of the old variants, and could
read and delete them as its own.

- **Deleted** (`move_out`). Each folder moves to a folder named `-deleted-<n>`
  (`sharing.DELETED_FOLDER`), one per person per Prototype. A username starts with a letter, so no
  account's folder can be one, and nobody's agent can write there.
  The variants stay suggestions the owner can make the default or delete, shown as by
  "Deleted user" (`sharing.people`). A variant the owner adopted is in `adopted/`
  already and does not move.
- **Merged into someone** (`move_to`). The folder moves into the folder of the person
  merged into, or into a `merged/` folder inside it when a name there is taken.

Each move is one version of the Prototype, so its History shows it and a restore can go
back past it. What points at a moved variant follows it: its threads, its "new" mark and
who has seen it, branch links, and its place in its set (`variant_order.moved`).

A restore or an undo of a version from before the person went would bring the old folder
back under the free username. `rehome` sends those files to a `-deleted-<n>` folder
instead, and drops one whose copy is already in the tree.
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

	return changed


def move_left_behind(name: str):
	"""Move the files a person deleted before `move_out` existed left in this Prototype. Returns the version, or None.

	A file is theirs when nobody holds its folder's username now, or when the account
	that holds it is newer than the file's first version (`variant_order.first_held`).
	A file whose first version was pruned before its time was kept is theirs unless the
	folder surely is the holder's (`sharing.stale`). A file no version holds yet is the
	holder's: their agent wrote it and has not committed.
	"""
	paths = [
		p
		for p in _paths(name)
		if sharing.is_editor_path(p) and not sharing.is_deleted_folder(sharing.author_of_path(p))
	]
	if not paths:
		return None

	since = sharing.holders({sharing.author_of_path(p) for p in paths})
	held = variant_order.first_held(name)
	theirs: dict[str, list[str]] = {}
	for path in paths:
		who = sharing.author_of_path(path)
		if _left_behind(name, path, who, since, held):
			theirs.setdefault(who, []).append(path)

	moves, taken = {}, set()
	for who, files in sorted(theirs.items()):
		folder = free_folder(name, taken)
		taken.add(folder)
		moves.update({path: _rebase(path, sharing.folder(who), sharing.folder(folder)) for path in files})

	return move(name, moves, frappe._("Kept a deleted person's variants as suggestions"))


def _left_behind(name: str, path: str, who: str, since: dict, held: dict) -> bool:
	if who not in since:
		return True

	if path not in held:
		return False

	if sharing.parse_time(held[path]) is None:
		return not sharing.surely_theirs(name, who, since[who])

	return not sharing.belongs(who, held[path], since)


def move_to(old: str, new: str) -> list[str]:
	"""Move the folder of `old` to the folder of `new` in every Prototype, after a merge. Returns the Prototypes changed."""
	changed = []
	for name in holding(old):
		paths = _paths(name)
		root, there = sharing.folder(old), sharing.folder(new)
		theirs = [p for p in paths if p.startswith(root)]
		taken = {p for p in paths if p.startswith(there)}
		into = there
		if any(_rebase(p, root, there) in taken for p in theirs):
			into = _free_subfolder(there, MERGED, taken)

		moves = {path: _rebase(path, root, into) for path in theirs}
		if move(name, moves, frappe._("Moved a merged account's variants to @{0}").format(new)):
			changed.append(name)

	return changed


def free_folder(name: str, taken=()) -> str:
	"""The first `-deleted-<n>` folder name this Prototype's tree does not hold, nor `taken`."""
	held = {sharing.author_of_path(p) for p in _paths(name)} | set(taken)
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
	copies and no quota counts a file twice.
	"""
	if not moves:
		return None

	doc = frappe.get_doc(PROTOTYPE, name)
	versions.lock(name)
	# Whatever is pending on these files is filed first, under its author's name.
	versions.commit_before(doc, frappe._("Changes before variants moved"), list(moves))
	sources = {f["path"]: f["content"] for f in prototype_files.read_files(name, list(moves))}
	for old in moves:
		prototype_files.delete_file(name, old)
		versions.note(name, old, versions.DELETED)
	prototype_files.write_files(name, [{"path": new, "content": sources[old]} for old, new in moves.items()])
	for new in moves.values():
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
	return version


def follow(name: str, old: str, new: str) -> None:
	"""What points at a variant file points at it at `new`: threads, its "new" stamp, and who has seen it."""
	comments.move_tile_option(name, editor_variants.option_of(old), editor_variants.option_of(new))
	badges.moved(name, old, new)


# -------------------------------------------------------------------- restore and undo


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


def rehome(name: str, target: dict, current: dict, made) -> tuple[dict, dict]:
	"""A tree to restore ({path: sha}) with no file back in a departed person's folder: (tree, {old path: new path}).

	`target` is the version's tree as the restore would leave it, `current` the tree now,
	`made` when that version was made. A file that comes back into a departed person's
	folder (`departed_paths`) goes to a `-deleted-<n>` folder, one per person, unless another variant
	folder of the tree keeps the same bytes already: the move that followed the delete
	put them there. A file of the folder's present holder stays where it is.
	"""
	back = [path for path, sha in target.items() if current.get(path) != sha]
	departed = departed_paths(back, made)
	if not departed:
		return target, {}

	out = {path: sha for path, sha in target.items() if path not in departed}
	for path in departed:
		if path in current:
			# The present holder's own file at that path stays.
			out[path] = current[path]

	kept = {sha for path, sha in out.items() if sharing.is_editor_path(path)}
	folders: dict[str, str] = {}
	taken = {sharing.author_of_path(p) for p in (*out, *current)}
	moved = {}
	for path in sorted(departed):
		if target[path] in kept:
			continue

		who = sharing.author_of_path(path)
		if who not in folders:
			folders[who] = free_folder(name, taken | set(folders.values()))
		new = _rebase(path, sharing.folder(who), sharing.folder(folders[who]))
		out[new] = target[path]
		moved[path] = new

	return out, moved
