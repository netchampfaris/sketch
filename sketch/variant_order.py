# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""When each option of a Variants set first appeared, so the Runtime can show them oldest first.

A set's options keep their place: making one the default never moves it
(sketch/variant_default.py). The place is the version that first held the
option: an owner's slot, the first version whose `<Variants name="…">` had that
`<template #key>`; a teammate's variant, the first version that held its file.
Adopting a teammate's variant moves its file byte for byte, so a new variant
file whose content left another variant file in the same version keeps that
file's place.

It is all read from version history, so a Prototype made before this existed
gets its places from the versions it already has. The result is kept in the
snapshot store (`first-seen.json`), beside the blobs it was read from, and only
versions newer than the last one read are read again. A place, once known, is
never forgotten: a prune or a restore cannot move an option. A prune reads the
versions it deletes first (`versions.prune`). Only a person who is deleted or
merged has their files forgotten (`forget`), so the next holder of the username
starts clean.

Each file also keeps when its first version was made (`first_held`), which says
whose a teammate's folder is (`sharing.stale`) after a prune has deleted that version.

What no version holds yet (the agent wrote it and has not committed) has no
place, and the Runtime puts it last.
"""

import json
import os

import frappe

from sketch import editor_variants, snapshots, variant_default, versions

FILE = "first-seen.json"
SHAPE = 1


def first_seen(name: str) -> dict:
	"""{"slots": {file: {set: {key: sequence}}}, "extras": {option: sequence}, "files": {file: sequence}}."""
	state = catch_up(name)
	return {"slots": state["slots"], "extras": state["extras"], "files": state["files"]}


def first_held(name: str) -> dict:
	"""{file: when the first version that held it was made}, for every file `first_seen` knows.

	None for a file whose first version was pruned before its time was kept.
	"""
	state = catch_up(name)
	return {path: state["files_at"].get(path) for path in state["files"]}


def moved(name: str, moves: dict) -> None:
	"""Files moved ({old path: new path}, `sketch.variant_folders.move`): each variant keeps its place.

	The version that moved them is folded in first. A moved file may not keep its
	bytes (a branch link in it changed), so its place is carried by path. Its old
	path is forgotten: a later holder of the username whose folder it was would
	otherwise look older than their account (`sharing.stale`).
	"""
	state = catch_up(name)
	for old, new in moves.items():
		state["files"].pop(old, None)
		state["files_at"].pop(old, None)
		if old.endswith(".vue") and editor_variants.is_variant_path(old):
			place = state["extras"].pop(editor_variants.option_of(old), None)
			if place is not None:
				state["extras"][editor_variants.option_of(new)] = place
	_write(name, state)


def forget(name: str, paths) -> None:
	"""Forget these files: a deleted or merged person's, so a later holder of the username starts clean (`sharing.stale`).

	The versions not read yet are folded in first, so none of them brings a path back.
	"""
	state = catch_up(name)
	known = [path for path in paths if path in state["files"] or path in state["files_at"]]
	for path in known:
		state["files"].pop(path, None)
		state["files_at"].pop(path, None)
		if path.endswith(".vue") and editor_variants.is_variant_path(path):
			# A new variant of the same name goes last, not where the old one was.
			state["extras"].pop(editor_variants.option_of(path), None)
	if known:
		_write(name, state)


def naming(root: str) -> list[str]:
	"""The Prototypes whose history names a file under `root`: a version holds one, or `first-seen.json` kept one.

	`first-seen.json` keeps the files of versions a prune deleted, so it is read too.
	"""
	held = f"%{root}%"
	names = set(
		frappe.get_all(
			versions.VERSION, filters={"manifest": ["like", held]}, pluck="prototype", distinct=True
		)
	)
	for name in frappe.get_all(versions.PROTOTYPE, pluck="name"):
		if name not in names and any(path.startswith(root) for path in _read(name)["files"]):
			names.add(name)

	return sorted(names)


def catch_up(name: str) -> dict:
	"""Fold every version newer than the last one read into `first-seen.json`, and write it. Returns the state.

	A prune calls it before it deletes versions (`versions.prune`), so what they held is kept.
	"""
	state = _read(name)
	rows = frappe.get_all(
		versions.VERSION,
		filters={"prototype": name, "sequence": [">", state["upto"]]},
		fields=["sequence", "manifest", "changes", "creation"],
		order_by="sequence asc",
	)
	for row in rows:
		filed = {r.get("path") for r in versions._parse(row.changes) if r.get("action") != versions.DELETED}
		_read_version(name, state, row.sequence, versions._parse_manifest(row.manifest), filed, row.creation)

	timed = _time_files(name, state)
	if rows or timed:
		_write(name, state)

	return state


def _time_files(name: str, state: dict) -> bool:
	"""Give a time to each file read before times were kept, from its first version. Returns whether any changed."""
	untimed = {path: sequence for path, sequence in state["files"].items() if path not in state["files_at"]}
	if not untimed:
		return False

	made = dict(
		frappe.get_all(
			versions.VERSION,
			filters={"prototype": name, "sequence": ["in", list(set(untimed.values()))]},
			fields=["sequence", "creation"],
			as_list=True,
		)
	)
	for path, sequence in untimed.items():
		state["files_at"][path] = str(made[sequence]) if sequence in made else None

	return True


def _read_version(name: str, state: dict, sequence: int, manifest: dict, filed: set, made=None) -> None:
	"""Fold one version into `state`. A version stored before manifests existed only moves `upto`.

	Only the files the version filed count: its manifest is the whole tree on disk, which holds what a
	teammate's agent wrote and has not committed yet.
	"""
	state["upto"] = max(state["upto"], int(sequence))
	if not manifest:
		return

	now = {path: sha for path, sha in manifest.items() if path.endswith(".vue")}
	was = state["manifest"]
	gone = {
		sha: path for path, sha in was.items() if path not in now and editor_variants.is_variant_path(path)
	}
	for path, sha in now.items():
		if path not in filed:
			continue

		if path not in state["files"]:
			state["files"][path] = sequence
			if made:
				state.setdefault("files_at", {})[path] = str(made)
		if editor_variants.is_variant_path(path):
			moved = gone.get(sha)
			origin = state["extras"].get(editor_variants.option_of(moved)) if moved else None
			state["extras"].setdefault(editor_variants.option_of(path), origin or sequence)
			continue

		try:
			source = snapshots.read_blob(name, sha).decode("utf-8", errors="replace")
		except frappe.ValidationError:
			continue

		if "<Variants" not in source:
			continue

		for entry in variant_default.find_sets(source, None):
			known = state["slots"].setdefault(path, {}).setdefault(entry["label"], {})
			for slot in entry["slots"]:
				if slot["key"] != "default":
					known.setdefault(slot["key"], sequence)

	state["manifest"] = {
		**{p: sha for p, sha in was.items() if p in now},
		**{p: now[p] for p in filed if p in now},
	}


def state_path(name: str) -> str:
	"""Where `first-seen.json` is kept."""
	return _path(name)


def _path(name: str) -> str:
	return os.path.join(snapshots.store_dir(name), FILE)


def _read(name: str) -> dict:
	try:
		with open(_path(name), encoding="utf-8") as handle:
			state = json.load(handle)
		if isinstance(state, dict) and state.get("shape") == SHAPE:
			# Kept from before times were: `_time_files` fills them in.
			state.setdefault("files_at", {})
			return state
	except (OSError, ValueError):
		pass

	return {"shape": SHAPE, "upto": 0, "manifest": {}, "slots": {}, "extras": {}, "files": {}, "files_at": {}}


def _write(name: str, state: dict) -> None:
	snapshots._write_atomic(_path(name), json.dumps(state, sort_keys=True).encode("utf-8"))
