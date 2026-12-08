# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Which option of a set each option is a take on: its branches, as the canvas draws them.

Lineage lives in the source, where the agent writes it:

- the owner's slots, on the tag: `<Variants name="Deal card" branches="with-avatars: compact, one-line: compact">`,
  each entry `child: parent`, both option values (a slot's name, or a variant's `@arohi/compact`);
- a teammate's or adopted variant, on its own tag: `<variant set="Deal card" name="Value first" from="compact" />`.

The Runtime reads both and forgives anything odd: an entry naming an option the set lacks, one pointing at itself, or a
cycle, leaves that option at the top (runtime/variants/layout.ts `parentsOf`). The server keeps the links tidy when an
option goes or moves, in the same version as the change, so Undo puts them back with it:

- an option deleted: its branches move up a level (to its own parent, or the top), and its own entry goes;
- a teammate's variant adopted: its value changes from `@arohi/x` to `adopted/x`, and every link naming it follows.

Only the attribute changes; the rest of each file stays byte for byte.
"""

import re

from sketch import prototype_files, sharing, versions

BRANCHES_ATTR = re.compile(r"""(\s+)branches\s*=\s*(?:"([^"]*)"|'([^']*)')""")
FROM_ATTR = re.compile(r"""(\s+)from\s*=\s*(?:"([^"]*)"|'([^']*)')""")


def slug_of(text: str) -> str:
	return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")


# ------------------------------------------------------------- the tag's prop


def parse(text: str) -> list[tuple[str, str]]:
	"""`"a: b, c: d"` as [("a", "b"), ("c", "d")]. An entry without both sides is left out."""
	pairs = []
	for part in (text or "").split(","):
		child, sep, parent = part.partition(":")
		child, parent = child.strip(), parent.strip()
		if sep and child and parent:
			pairs.append((child, parent))

	return pairs


def recorded(source: str, entry: dict) -> list[tuple[str, str]]:
	"""The set's `branches` entries, in the order written."""
	start, end = entry["tag"]
	attr = BRANCHES_ATTR.search(source, start, end)
	if not attr:
		return []

	return parse(attr.group(2) if attr.group(2) is not None else attr.group(3))


def with_branches(source: str, entry: dict, pairs: list[tuple[str, str]]) -> str:
	"""`source` with the set's `branches` prop holding `pairs`, or with no prop when there are none."""
	start, end = entry["tag"]
	attr = BRANCHES_ATTR.search(source, start, end)
	text = ", ".join(f"{child}: {parent}" for child, parent in pairs)
	if attr:
		replacement = f'{attr.group(1)}branches="{text}"' if pairs else ""
		return source[: attr.start()] + replacement + source[attr.end() :]

	if not pairs:
		return source

	from sketch.variant_default import DEFAULT_ATTR, NAME_ATTR

	after = DEFAULT_ATTR.search(source, start, end) or NAME_ATTR.search(source, start, end)
	at = after.end() if after else start + len("<Variants")
	return source[:at] + f' branches="{text}"' + source[at:]


def relink_tags(source: str, set_name: str, fix) -> str:
	"""`source` with `fix` applied to the `branches` of every `<Variants>` named `set_name`."""
	from sketch.variant_default import find_sets

	entries = [e for e in find_sets(source, None) if slug_of(e["label"]) == slug_of(set_name)]
	# The last tag first, so the spans of the ones before it hold.
	for entry in sorted(entries, key=lambda e: e["tag"][0], reverse=True):
		pairs = recorded(source, entry)
		fixed = [pair for pair in (fix(child, parent) for child, parent in pairs) if pair]
		if fixed != pairs:
			source = with_branches(source, entry, fixed)

	return source


# ---------------------------------------------------------- a variant's tag


def from_of(source: str) -> str:
	"""The `from` of a variant file's `<variant>` tag, or ""."""
	tag = sharing.VARIANT_TAG.search(source or "")
	attr = tag and FROM_ATTR.search(tag.group(1))
	if not attr:
		return ""

	return (attr.group(2) if attr.group(2) is not None else attr.group(3)).strip()


def with_from(source: str, parent: str | None) -> str:
	"""`source` with its `<variant>` tag's `from` naming `parent`, or with no `from` when `parent` is None."""
	tag = sharing.VARIANT_TAG.search(source)
	attr = FROM_ATTR.search(tag.group(1))
	at = tag.start(1)
	if attr:
		replacement = f'{attr.group(1)}from="{parent}"' if parent else ""
		return source[: at + attr.start()] + replacement + source[at + attr.end() :]

	if not parent:
		return source

	return source[: tag.end(1)].rstrip() + f' from="{parent}" ' + source[tag.end(1) :].lstrip(" ")


# ----------------------------------------------------------------- the rules


def moved_up(option: str, parent: str | None):
	"""The fix for `option` going: its own entry goes, and its branches hang from its parent, or from nothing."""

	def fix(child, was):
		if child == option:
			return None

		if was == option:
			return (child, parent) if parent and parent != child else None

		return (child, was)

	return fix


def renamed(old: str, new: str):
	"""The fix for an option whose value changes: every link naming it names the new value."""
	return lambda child, parent: (new if child == old else child, new if parent == old else parent)


# -------------------------------------------------------------- the tree


def _read(prototype: str, path: str) -> str:
	with open(prototype_files.safe_join(prototype, path), encoding="utf-8", newline="") as handle:
		return handle.read()


def _variant_files(prototype: str, target: dict) -> dict:
	"""{path: source} of every variant file, an editor's or an adopted one, of the set or component `target`."""
	from sketch import editor_variants

	out = {}
	for row in prototype_files.list_files(prototype):
		path = row["path"]
		if not (path.endswith(".vue") and editor_variants.is_variant_path(path)):
			continue

		source = _read(prototype, path)
		try:
			meta = sharing.variant_meta(source)
		except Exception:
			continue

		if meta and editor_variants.targets_same(meta, target):
			out[path] = source

	return out


def _host_files(prototype: str) -> dict:
	"""{path: source} of the owner's .vue files that record branches on a tag."""
	from sketch import editor_variants

	out = {}
	for row in prototype_files.list_files(prototype):
		path = row["path"]
		if path.endswith(".vue") and not editor_variants.is_variant_path(path):
			source = _read(prototype, path)
			if "branches" in source:
				out[path] = source

	return out


def parent_of(option: str, hosts: dict, variants: dict, set_name: str) -> str | None:
	"""The option `option` is a take on, as the Runtime reads it: a variant's own `from` first, else the tag's entry."""
	from sketch import editor_variants

	if editor_variants.is_extra(option):
		own = from_of(variants.get(editor_variants.path_of(option), ""))
		if own:
			return own

	from sketch.variant_default import find_sets

	for source in hosts.values():
		for entry in find_sets(source, None):
			if slug_of(entry["label"]) == slug_of(set_name):
				for child, parent in recorded(source, entry):
					if child == option:
						return parent

	return None


def plan(hosts: dict, variants: dict, set_name: str, fix, skip: str = "") -> dict:
	"""{path: new source} for each file whose links `fix` changes. `skip` is a file that is going anyway."""
	from sketch import editor_variants

	out = {}
	for path, source in hosts.items():
		changed = relink_tags(source, set_name, fix)
		if changed != source:
			out[path] = changed

	for path, source in variants.items():
		parent = from_of(source)
		if path == skip or not parent:
			continue

		pair = fix(editor_variants.option_of(path), parent)
		now = pair[1] if pair else None
		if now != parent:
			out[path] = with_from(source, now)

	return out


def when_gone(prototype: str, option: str, target: dict, host: tuple[str, str] | None = None) -> dict:
	"""{path: new source} that moves `option`'s branches up a level once it goes.

	`target` is the set ({"set", "component"}) the option belongs to. `host` is the owner's file and its new text when
	the option is a slot of it; a variant's set may be named in any of the owner's files.
	"""
	set_name = target.get("set") or ""
	variants = _variant_files(prototype, target)
	hosts = {} if target.get("component") else _host_files(prototype)
	if host:
		hosts = {host[0]: host[1]}

	fix = moved_up(option, parent_of(option, hosts, variants, set_name))
	from sketch import editor_variants

	skip = editor_variants.path_of(option) if editor_variants.is_extra(option) else ""
	return plan(hosts, variants, set_name, fix, skip)


def when_renamed(prototype: str, old: str, new: str, target: dict) -> dict:
	"""{path: new source} that points every link naming `old` at `new`."""
	from sketch import editor_variants

	hosts = {} if target.get("component") else _host_files(prototype)
	variants = _variant_files(prototype, target)
	return plan(hosts, variants, target.get("set") or "", renamed(old, new), editor_variants.path_of(old))


def write(prototype: str, changes: dict, by: str | None = None) -> None:
	"""Write the relinked files, each noted for the version the caller commits."""
	for path, content in changes.items():
		prototype_files.write_files(prototype, [{"path": path, "content": content}])
		versions.note(prototype, path, versions.MODIFIED, by)
