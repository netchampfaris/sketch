# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""The skills Sketch serves, read from `sketch/skill/<name>/`.

Two ways out, same files:

- The MCP Skills extension (`io.modelcontextprotocol/skills`, SEP-2640):
  `skills/list`, `skills/get` and `resources/read` on `skill://<name>/<path>`
  URIs. Each entry's manifest is computed from the bytes `read` serves, so a
  host's digest check always passes.
- `get_skill`, for clients without the extension: every skill concatenated in
  `GUIDE_ORDER`, with the references that hold what the one-file guide used to
  hold. Any other file is one `get_skill` call away by its path.

A skill folder holds `SKILL.md` and an optional `references/` folder. The
folder name is the skill's `name`, and SEP-2640 requires the two to match, so
`catalog()` refuses a skill whose frontmatter says otherwise.
"""

import hashlib
import os

import frappe
import yaml

SCHEME = "skill://"
EXTENSION = "io.modelcontextprotocol/skills"

#: The order `get_skill` concatenates the skills in: what to settle before
#: building, how to build, how it should look, then the narrower jobs.
GUIDE_ORDER = ("brief", "prototype", "ui-basics", "design", "variants", "review", "contribute")

#: References `get_skill` inlines after their skill: the content the one-file
#: guide carried. Every other reference is listed at the end of the guide.
GUIDE_REFERENCES = {
	"prototype": ("references/components.md", "references/tokens.md"),
	"design": ("references/whole-files.md",),
}

MIME_TYPES = {".md": "text/markdown", ".json": "application/json", ".txt": "text/plain"}


class UnknownSkill(Exception):
	"""A skill or file this server does not serve. JSON-RPC answers -32602."""


def root() -> str:
	return os.path.join(frappe.get_app_path("sketch"), "skill")


def skill_names() -> list[str]:
	"""Every folder under `sketch/skill/` that holds a SKILL.md, sorted."""
	base = root()
	return sorted(
		name
		for name in os.listdir(base)
		if os.path.isfile(os.path.join(base, name, "SKILL.md"))
	)


def files_of(name: str) -> list[str]:
	"""Every file of one skill, as paths relative to its folder, sorted.

	SKILL.md first, so a manifest reads in the order a host loads it.
	"""
	folder = os.path.join(root(), name)
	found = []
	for dirpath, dirnames, filenames in os.walk(folder):
		dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
		for filename in filenames:
			if filename.startswith("."):
				continue
			found.append(os.path.relpath(os.path.join(dirpath, filename), folder).replace(os.sep, "/"))

	return sorted(found, key=lambda path: (path != "SKILL.md", path))


def frontmatter(text: str) -> tuple[dict, str]:
	"""The YAML frontmatter as a dict, and the body after it."""
	if not text.startswith("---\n"):
		raise ValueError("SKILL.md must begin with YAML frontmatter")
	end = text.index("\n---\n", 4)
	meta = yaml.safe_load(text[4:end]) or {}
	if not isinstance(meta, dict):
		raise ValueError("SKILL.md frontmatter must be a mapping")

	return meta, text[end + len("\n---\n") :].lstrip("\n")


def uri(name: str, path: str = "SKILL.md") -> str:
	return f"{SCHEME}{name}/{path}"


def parse_uri(value) -> tuple[str, str]:
	"""(skill name, file path) for a URI this server serves, else UnknownSkill."""
	if not isinstance(value, str) or not value.startswith(SCHEME):
		raise UnknownSkill(f"Unknown skill resource: {value}")
	name, _, path = value[len(SCHEME) :].partition("/")
	if name not in skill_names() or path not in files_of(name):
		raise UnknownSkill(f"Unknown skill resource: {value}")

	return name, path


def read_bytes(name: str, path: str) -> bytes:
	with open(os.path.join(root(), name, path), "rb") as handle:
		return handle.read()


def entry(name: str) -> dict:
	"""One skills/list entry: the SKILL.md URI, its frontmatter, the manifest."""
	meta, _ = frontmatter(read_bytes(name, "SKILL.md").decode("utf-8"))
	if meta.get("name") != name:
		raise ValueError(f"skill folder {name} declares name {meta.get('name')!r}")

	manifest = []
	for path in files_of(name):
		data = read_bytes(name, path)
		manifest.append(
			{
				"uri": uri(name, path),
				"digest": "sha256:" + hashlib.sha256(data).hexdigest(),
				"size": len(data),
			}
		)

	return {"uri": uri(name), "frontmatter": meta, "resources": manifest}


def catalog() -> list[dict]:
	return [entry(name) for name in skill_names()]


def get(value) -> dict:
	"""The entry for a SKILL.md URI. Any other URI is an unknown skill."""
	name, path = parse_uri(value)
	if path != "SKILL.md":
		raise UnknownSkill(f"Not a skill: {value}. Pass the skill's SKILL.md URI.")

	return entry(name)


def mime_type(path: str) -> str:
	return MIME_TYPES.get(os.path.splitext(path)[1], "text/plain")


def read(value) -> dict:
	"""One resources/read content item, text exactly as the manifest hashed it."""
	name, path = parse_uri(value)
	return {"uri": value, "mimeType": mime_type(path), "text": read_bytes(name, path).decode("utf-8")}


def resource_list() -> list[dict]:
	"""Every skill file as a plain resource, for resources/list."""
	resources = []
	for name in skill_names():
		meta, _ = frontmatter(read_bytes(name, "SKILL.md").decode("utf-8"))
		for path in files_of(name):
			item = {
				"uri": uri(name, path),
				"name": name if path == "SKILL.md" else f"{name}/{path}",
				"mimeType": mime_type(path),
				"size": len(read_bytes(name, path)),
			}
			if path == "SKILL.md":
				item["description"] = meta.get("description", "")
			resources.append(item)

	return resources


def guide() -> str:
	"""The whole guide in one text, for `get_skill` with no arguments."""
	names = [name for name in GUIDE_ORDER if name in skill_names()]
	names += [name for name in skill_names() if name not in names]
	parts = [
		"# Sketch skills\n\n"
		"This is every Sketch skill in one text. A client with the MCP Skills "
		f"extension loads each one on its own instead: `{uri('<name>')}`.\n\n"
		+ "\n".join(f"- `{name}`: {skill_description(name)}" for name in names)
	]
	inlined = set()
	for name in names:
		_, body = frontmatter(read_bytes(name, "SKILL.md").decode("utf-8"))
		parts.append(f"<!-- skill: {name} -->\n\n{body.strip()}")
		for path in GUIDE_REFERENCES.get(name, ()):
			inlined.add((name, path))
			parts.append(f"<!-- {name}/{path} -->\n\n{read_bytes(name, path).decode('utf-8').strip()}")

	rest = [
		f"{name}/{path}"
		for name in names
		for path in files_of(name)
		if path != "SKILL.md" and (name, path) not in inlined
	]
	if rest:
		parts.append(
			"## More reference files\n\n"
			"A skill above that names `references/<file>` means one of these. Read it "
			'with `get_skill` and `{"file": "<skill>/references/<file>"}` when the task needs it.\n\n'
			+ "\n".join(f"- `{path}`" for path in rest)
		)

	return "\n\n---\n\n".join(parts) + "\n"


def skill_description(name: str) -> str:
	meta, _ = frontmatter(read_bytes(name, "SKILL.md").decode("utf-8"))
	return str(meta.get("description", "")).split(". ")[0].rstrip(".") + "."


def file_text(path) -> str:
	"""One file by `<skill>/<path>`, for `get_skill` with `file`."""
	if not isinstance(path, str) or "/" not in path:
		raise UnknownSkill(f"Unknown skill file: {path}. Pass the skill name, a slash and the file path, such as design/references/lists.md.")
	if path.startswith("recipes/"):
		return recipe_text(path[len("recipes/") :])
	name, _, rest = path.partition("/")
	return read(uri(name, rest))["text"]


def recipe_text(path: str) -> str:
	"""One file of a vendored Recipe, `<recipe>/src/...`: working code to copy and adapt."""
	base = os.path.realpath(os.path.join(frappe.get_app_path("sketch"), "recipes"))
	full = os.path.realpath(os.path.join(base, path))
	if not full.startswith(base + os.sep) or not os.path.isfile(full) or not full.endswith((".vue", ".ts")):
		raise UnknownSkill(f"Unknown recipe file: recipes/{path}")
	with open(full, encoding="utf-8") as handle:
		return f"<!-- recipes/{path}: working code from a Sketch recipe. Copy it, then rename, re-word and cut it to fit; its ../lib and ../shell imports are the recipe's own, so bring over or rewrite what you use. -->\n\n" + handle.read()
