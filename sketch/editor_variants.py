# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""What the owner does with an invited editor's variants, and what an editor does with their own.

An editor's agent writes `src/variants/@<username>/<name>.vue`, a component with a
`<variant>` tag (`sketch.sharing.variant_meta`). The Runtime shows it as one more option
of the set it targets, labelled with its author. Three things can happen to it after that,
all of them here, all of them recorded as a version so they can be undone:

- **Make default** (the owner). Sketch moves the file into the owner's own tree,
  `src/variants/adopted/`, and writes the author into `src/variants/adopted.json`. The
  option is then the owner's to edit and keeps "Made by <author>". The registry says which
  option leads, and the Runtime reads it. Only a branch link that names the variant
  changes in the owner's source, to its new value (`sketch.variant_branches`).
- **Delete** (the owner, any variant; an editor, their own).
- **Undo** of either.

An option value is the file's path under `src/variants/`, without `.vue`: `@arohi/compact`
or `adopted/compact`. It is a name in a URL and a toast, never a place to write: every
path built from it is checked against the folder it must be in.
"""

import json
import posixpath
import re

import frappe

from sketch import comments, prototype_files, sharing, snapshots, variant_branches, versions

OPTION = re.compile(r"(?:@[a-z0-9-]+|adopted)/[A-Za-z0-9][A-Za-z0-9._/-]*")


def slug_of(text: str) -> str:
	return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")


def is_extra(option: str) -> bool:
	"""True when an option value names a file under src/variants/ rather than a slot."""
	return isinstance(option, str) and bool(OPTION.fullmatch(option)) and ".." not in option.split("/")


def path_of(option: str) -> str:
	if not is_extra(option):
		frappe.throw(frappe._("That is not a variant a person added."), frappe.ValidationError)

	return f"{sharing.VARIANTS_ROOT}/{option}.vue"


def option_of(path: str) -> str:
	return path[len(sharing.VARIANTS_ROOT) + 1 : -len(".vue")]


def is_variant_path(path: str) -> bool:
	"""True for a variant file's path: an editor's, or one the owner adopted."""
	return sharing.is_editor_path(path) or path.startswith(sharing.ADOPTED_DIR)


def meta_at(name: str, path: str) -> dict | None:
	"""The `<variant>` tag of one file, or None when the file is gone, has none, or has one that cannot work."""
	try:
		return sharing.variant_meta(prototype_files.read_files(name, [path])[0]["content"])
	except frappe.ValidationError:
		return None


def label_at(name: str, path: str) -> str:
	"""The option's name: its `<variant name>`, or its file name."""
	return (meta_at(name, path) or {}).get("name") or path.rsplit("/", 1)[-1].removesuffix(".vue")


# ------------------------------------------------------------------- registry


def read_registry(name: str) -> dict:
	try:
		raw = prototype_files.read_files(name, [sharing.ADOPTED_FILE])[0]["content"]
	except frappe.ValidationError:
		return {}

	return sharing.read_adopted({sharing.ADOPTED_FILE: raw})


def write_registry(name: str, registry: dict) -> None:
	"""The registry as the server writes it. An empty registry is no file at all."""
	if not registry:
		try:
			prototype_files.delete_file(name, sharing.ADOPTED_FILE)
		except frappe.ValidationError:
			pass
		return

	text = json.dumps(registry, indent=1, sort_keys=True) + "\n"
	prototype_files.write_files(name, [{"path": sharing.ADOPTED_FILE, "content": text}])


def targets_same(meta: dict, other: dict) -> bool:
	"""Two variants lead the same set when they name the same set or the same component."""
	if meta["component"] or other["component"]:
		return meta["component"] == other["component"]

	return slug_of(meta["set"]) == slug_of(other["set"])


def leaders(name: str, host_file: str, set_name: str, keep: str | None = None) -> list[str]:
	"""The adopted variants that lead this set now."""
	paths = [
		path
		for path, row in read_registry(name).items()
		if path != keep and isinstance(row, dict) and row.get("default")
	]
	return _of_set(name, host_file, set_name, paths)


def targeting(name: str, host_file: str, set_name: str) -> list[str]:
	"""Every variant file, an editor's or an adopted one, that is an option of this set.

	A file whose `<variant>` tag cannot be read is left out: nothing says which set it is for.
	"""
	paths = [
		row["path"]
		for row in prototype_files.list_files(name)
		if row["path"].endswith(".vue") and is_variant_path(row["path"])
	]
	return _of_set(name, host_file, set_name, paths)


def _of_set(name: str, host_file: str, set_name: str, paths: list[str]) -> list[str]:
	"""The paths whose `<variant>` tag targets this set."""
	probe = {
		"set": set_name,
		"component": host_file if _is_component_host(name, host_file, set_name) else "",
		"name": "",
	}
	found = []
	for path in paths:
		meta = meta_at(name, path)
		if meta and targets_same(meta, probe):
			found.append(path)

	return found


def clear_defaults(name: str, host_file: str, set_name: str, keep: str | None = None) -> bool:
	"""Stop every adopted variant of this set from leading it. True when one did."""
	found = leaders(name, host_file, set_name, keep)
	if not found:
		return False

	registry = read_registry(name)
	for path in found:
		registry[path]["default"] = False

	write_registry(name, registry)
	return True


def _is_component_host(name: str, file: str, set_name: str) -> bool:
	"""True when `file` holds no `<Variants name="{set_name}">`, so its set is the component wrapped around it."""
	from sketch import variant_default

	try:
		source = prototype_files.read_files(name, [file])[0]["content"]
	except frappe.ValidationError:
		return False

	return not variant_default.find_sets(source, set_name)


# --------------------------------------------------------------------- adopt


def adoptable(doc, host_file: str, set_name: str, option: str) -> dict:
	"""What adopting `option` would move, after every check. Writes nothing."""
	source_path = path_of(option)
	if not sharing.is_editor_path(source_path):
		frappe.throw(frappe._("“{0}” is already the owner's.").format(option), frappe.ValidationError)

	versions.lock(doc.name)
	try:
		source = prototype_files.read_files(doc.name, [source_path])[0]["content"]
	except frappe.ValidationError:
		frappe.throw(frappe._("That variant is gone. Reload the page."), frappe.ValidationError)

	meta = sharing.variant_meta(source)
	if not meta:
		frappe.throw(frappe._("That file does not declare a <variant>."), frappe.ValidationError)

	_check_target(doc.name, meta, host_file, set_name)
	author = sharing.author_of_path(source_path)
	if author not in sharing.authors([source_path]) or author in sharing.stale(doc.name, {author}):
		frappe.throw(frappe._("The author of that variant is not a Sketch user."), frappe.ValidationError)

	return {"path": source_path, "source": source, "meta": meta, "author": author}


def move_in(doc, host_file: str, set_name: str, found: dict) -> str:
	"""Move an adoptable variant into the owner's tree as the set's default. Returns its new path.

	The caller commits. Everything it changes is noted for that version.
	"""
	destination = _destination(doc.name, found)
	clear_defaults(doc.name, host_file, set_name)
	registry = read_registry(doc.name)
	registry[destination] = {
		"author": found["author"],
		"default": True,
		"at": str(frappe.utils.now_datetime()),
		# Where it came from, so an undo or a restore that puts it back moves its threads back (`follow`).
		"from": found["path"],
	}

	prototype_files.write_files(doc.name, [{"path": destination, "content": found["source"]}])
	prototype_files.delete_file(doc.name, found["path"])
	write_registry(doc.name, registry)
	versions.note(doc.name, destination, versions.ADDED)
	versions.note(doc.name, found["path"], versions.DELETED)
	versions.note(doc.name, sharing.ADOPTED_FILE, versions.MODIFIED)
	# The threads pinned to its tile follow it to its new option.
	comments.move_tile_option(doc.name, option_of(found["path"]), option_of(destination))
	return destination


def undo_adopt(doc, sequence: int, prompt: str) -> dict:
	"""Undo version `sequence`, which adopted editors' variants, as `versions.undo` does. Their threads go back too."""
	result = versions.undo(doc, sequence, prompt)
	follow(doc.name, versions._manifest_of(doc.name, sequence), versions._manifest_of(doc.name, sequence - 1))
	return result


def follow(name: str, old: dict, new: dict) -> None:
	"""Threads follow each variant a change of tree moved between an editor's folder and `adopted/`.

	`old` and `new` are the manifests ({path: sha}) before and after an undo or a restore.
	An adoption's registry entry names the editor's file it came from (`move_in`). When the
	adopted file goes and that file comes back, the threads go back to the editor's option;
	the other way round, they go to the adopted one. An entry without `from` was adopted
	before threads moved with an adoption, so its threads never moved and stay.
	"""
	for adopted, source in _adoptions(name, old):
		if adopted in old and adopted not in new and source in new and source not in old:
			comments.move_tile_option(name, option_of(adopted), option_of(source))

	for adopted, source in _adoptions(name, new):
		if adopted in new and adopted not in old and source in old and source not in new:
			comments.move_tile_option(name, option_of(source), option_of(adopted))


def _adoptions(name: str, manifest: dict) -> list[tuple[str, str]]:
	"""(adopted path, editor's path it came from) of each adoption the manifest's registry records with its `from`."""
	sha = manifest.get(sharing.ADOPTED_FILE)
	if not sha:
		return []

	registry = sharing.read_adopted({sharing.ADOPTED_FILE: snapshots.read_blob(name, sha).decode("utf-8")})
	return [
		(path, entry["from"])
		for path, entry in registry.items()
		if isinstance(entry, dict)
		and path.startswith(sharing.ADOPTED_DIR)
		and path.endswith(".vue")
		and isinstance(entry.get("from"), str)
		and sharing.is_editor_path(entry["from"])
		and entry["from"].endswith(".vue")
	]


def _destination(name: str, found: dict) -> str:
	"""Where an adoptable variant's file moves to in the owner's tree."""
	stem = found["path"].rsplit("/", 1)[1][: -len(".vue")]
	return _free_path(name, f"{sharing.ADOPTED_DIR}{stem}.vue")


IMPORT = re.compile(r"""(\bfrom\s*|\bimport\s*\(?\s*)(["'])(\.{1,2}(?:/[^"']*)?)\2""")


def as_component(source: str, from_path: str, to_path: str) -> str:
	"""A variant's source as the file `to_path`: its `<variant>` tag gone, its relative imports still pointing where they did."""
	tag = sharing.variant_tag(source)
	source = (source[: tag.start()] + source[tag.end() :] if tag else source).lstrip("\r\n")
	here = posixpath.dirname(from_path)
	there = posixpath.dirname(to_path)

	def point(match):
		relative = posixpath.relpath(posixpath.normpath(posixpath.join(here, match.group(3))), there)
		return f"{match.group(1)}{match.group(2)}{relative if relative.startswith('.') else './' + relative}{match.group(2)}"

	return IMPORT.sub(point, source)


def replacement(doc, host_file: str, set_name: str, option: str) -> dict:
	"""A variant of a wrapped component, as the source that replaces the component's own file. Writes nothing.

	Returns `source` and `label`. An editor's variant is checked as for adoption; an adopted one is the owner's already.
	"""
	path = path_of(option)
	if sharing.is_editor_path(path):
		found = adoptable(doc, host_file, set_name, option)
		return {"source": as_component(found["source"], path, host_file), "label": found["meta"]["name"]}

	versions.lock(doc.name)
	try:
		source = prototype_files.read_files(doc.name, [path])[0]["content"]
	except frappe.ValidationError:
		frappe.throw(frappe._("That variant is gone. Reload the page."), frappe.ValidationError)

	return {"source": as_component(source, path, host_file), "label": label_at(doc.name, path)}


def adopt(doc, host_file: str, set_name: str, option: str) -> dict:
	"""Make an editor's variant the default of its set, as the owner's own file."""
	found = adoptable(doc, host_file, set_name, option)
	# Its value changes with its folder: every branch link naming it follows, in the same version.
	links = variant_branches.when_renamed(doc.name, option, option_of(_destination(doc.name, found)), found["meta"])
	versions.commit_before(doc, "Changes before the default was changed", [found["path"], *links])
	destination = move_in(doc, host_file, set_name, found)
	variant_branches.write(doc.name, links)
	label = found["meta"]["name"]
	version = commit_default(doc, label, set_name)
	return {
		"file": host_file,
		"name": set_name,
		"set": set_name,
		"option": option_of(destination),
		"label": label,
		"sequence": version.sequence if version else None,
	}


def lead_adopted(doc, host_file: str, set_name: str, option: str) -> dict:
	"""Make a variant the owner adopted earlier the default of its set again. Only the registry changes."""
	path = path_of(option)
	versions.lock(doc.name)
	registry = read_registry(doc.name)
	meta = meta_at(doc.name, path)
	if path not in registry or not meta:
		frappe.throw(frappe._("That variant is gone. Reload the page."), frappe.ValidationError)

	_check_target(doc.name, meta, host_file, set_name)
	if registry[path].get("default"):
		frappe.throw(frappe._('"{0}" is already the default for {1}.').format(meta["name"], set_name), frappe.ValidationError)

	if versions.pending(doc.name):
		versions.commit(doc, "Changes before the default was changed", source="App")

	clear_defaults(doc.name, host_file, set_name)
	registry = read_registry(doc.name)
	registry[path]["default"] = True
	write_registry(doc.name, registry)
	versions.note(doc.name, sharing.ADOPTED_FILE, versions.MODIFIED)
	version = commit_default(doc, meta["name"], set_name)
	return {
		"file": host_file,
		"name": set_name,
		"set": set_name,
		"option": option,
		"label": meta["name"],
		"sequence": version.sequence if version else None,
	}


def commit_default(doc, label: str, set_name: str):
	"""The version a Make default ends with, marked so `variant_default.undo_default` takes it."""
	return versions.commit(
		doc,
		f"Made \u201c{label}\u201d the default for {set_name}",
		source="App",
		action=versions.MADE_DEFAULT,
		label=label,
	)


def _check_target(name: str, meta: dict, host_file: str, set_name: str) -> None:
	"""The variant must belong to the set it is being made the default of."""
	if meta["component"]:
		if meta["component"] != host_file:
			frappe.throw(frappe._("That variant belongs to another component."), frappe.ValidationError)
		return

	if slug_of(meta["set"]) != slug_of(set_name):
		frappe.throw(frappe._("That variant belongs to another set."), frappe.ValidationError)


def _free_path(name: str, path: str) -> str:
	"""`path`, or the same name with -2, -3 … when a file is already there."""
	existing = {row["path"] for row in prototype_files.list_files(name)}
	if path not in existing:
		return path

	stem = path[: -len(".vue")]
	n = 2
	while f"{stem}-{n}.vue" in existing:
		n += 1

	return f"{stem}-{n}.vue"


# -------------------------------------------------------------------- delete


def delete(doc, username: str, is_owner: bool, option: str) -> dict:
	"""Delete one variant file. The owner may delete any; an editor, their own."""
	path = path_of(option)
	owner_of_file = sharing.author_of_path(path)
	if not is_owner and owner_of_file != username:
		frappe.throw(frappe._("You can delete your own variants only."), frappe.PermissionError)

	versions.lock(doc.name)
	by = None if is_owner else username
	try:
		prototype_files.read_files(doc.name, [path])
	except frappe.ValidationError:
		frappe.throw(frappe._("That variant is already gone."), frappe.ValidationError)

	# A broken tag still deletes; it just has no label, and no set for its branches to stay in.
	meta = meta_at(doc.name, path) or {}
	label = label_at(doc.name, path)
	# Its branches move up a level, wherever their link is written: the owner's tag or another variant's `from`.
	links = variant_branches.when_gone(doc.name, option, meta) if meta else {}
	versions.commit_before(doc, "Changes before a variant was deleted", [path, *links], by)

	prototype_files.delete_file(doc.name, path)
	versions.note(doc.name, path, versions.DELETED, by)
	variant_branches.write(doc.name, links, by)
	registry = read_registry(doc.name)
	if path in registry:
		registry.pop(path)
		write_registry(doc.name, registry)
		versions.note(doc.name, sharing.ADOPTED_FILE, versions.MODIFIED, by)

	version = versions.commit(
		doc, f"Deleted the variant “{label}”", source="App", by=by, action=versions.DELETED_VARIANT, label=label
	)
	return {
		"file": path,
		"set": _set_of(meta),
		"option": option,
		"label": label,
		"sequence": version.sequence if version else None,
	}


def undo_delete(doc, username: str, is_owner: bool, sequence, option: str) -> dict:
	"""Bring a deleted variant back. An editor may undo their own deletions only."""
	sequence = _int(sequence)
	done = versions.action_of(doc.name, sequence)
	if not done or done.action != versions.DELETED_VARIANT:
		frappe.throw(frappe._("That version did not delete a variant."), frappe.ValidationError)

	if not is_owner and (done.author or "") != username:
		frappe.throw(frappe._("You can undo your own deletions only."), frappe.PermissionError)

	by = None if is_owner else username
	path = path_of(option)
	result = versions.undo(doc, sequence, f"Undid deleting the variant “{done.label}”", by)
	return {
		"file": path,
		"set": _set_of(meta_at(doc.name, path) or {}),
		"option": option,
		"label": done.label,
		**result,
	}


def _set_of(meta: dict) -> str:
	"""The set a variant joins: its `set`, or the component it wraps."""
	return meta.get("set") or meta.get("component") or ""


def _int(value) -> int:
	try:
		return int(value)
	except (TypeError, ValueError):
		frappe.throw(frappe._("sequence must be a version number"), frappe.ValidationError)
