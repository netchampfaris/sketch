# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Blocks: vetted, working sets of files that `add_block` copies into a Prototype.

A block lives in `sketch/blocks/<name>/`: its files and a `block.json` with a
title, a one-line description and a short usage snippet. It installs under
`src/components/blocks/<name>/`, keeping its own file names, so its relative
imports hold. The agent then edits the copies; nothing is retyped.
"""

import json
from functools import cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "blocks"
MANIFEST = "block.json"


def names() -> list[str]:
	if not ROOT.is_dir():
		return []

	return sorted(entry.name for entry in ROOT.iterdir() if (entry / MANIFEST).is_file())


@cache
def manifest(name: str) -> dict:
	return json.loads((ROOT / name / MANIFEST).read_text(encoding="utf-8"))


def files_of(name: str) -> dict[str, str]:
	"""{file name: source} for one block, without its manifest. Blocks are flat folders."""
	return {
		path.name: path.read_text(encoding="utf-8")
		for path in sorted((ROOT / name).iterdir())
		if path.is_file() and path.name != MANIFEST
	}


def folder(name: str) -> str:
	return f"src/components/blocks/{name}"


def catalog() -> str:
	"""One line per block, for the tool description."""
	return "\n".join(f"- {name}: {manifest(name)['description']}" for name in names())
