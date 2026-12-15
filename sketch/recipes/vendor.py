"""Vendor a frappe-ui docs recipe into a Sketch recipe tree.

    python sketch/recipes/vendor.py <frappe-ui checkout> deals tickets tasks mail files

Reads `docs/components/recipes/` in a frappe-ui checkout and rewrites
`sketch/recipes/<slug>/src/` from it. Deterministic: the same checkout gives the
same tree. Run it, then `sketch/tests/test_recipes_boot.py`.

What it changes on the way:

- The recipe's own folder (`<slug>/components`, `<slug>/lib`, ...) becomes
  `src/`; the shared `shell/` files it imports become `src/shell/`. Every
  relative import is re-pointed at the new place.
- The docs wrapper (`DealsDesktop.vue`, `Files.vue`, ...) becomes `src/App.vue`
  and `src/router.ts`, because Sketch owns the router (a prototype exports a
  routes array). A recipe with a desktop and a phone page gets one page that
  picks between them by width, so the tree is one prototype for both.
- `useRecipeState` becomes Sketch's `useDemoState`, so a recipe's demo states
  show in the Sketch states pill.
- CSS files become an unscoped `<style>` block in `App.vue`: a prototype has no
  CSS files.
- Names the oldest installed Runtime does not export yet (`SHIMS`) are vendored
  from the checkout's `src/` into `src/shell/`.
"""

import os
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

#: frappe-ui exports a recipe uses that the Runtime may not have yet, and the
#: checkout file that implements each. Vendored into `src/shell/`.
SHIMS = {
	"Tag": ("src/components/Tag/Tag.vue", "Tag.vue"),
	"useLongPress": ("src/composables/useLongPress.ts", "useLongPress.ts"),
}

PHONE_SWITCH = """<script setup>
// One route, two layouts: the phone page below 768px, the desktop page above.
import {{ useMediaQuery }} from '@vueuse/core'
import Desktop from './{desktop}'
import Phone from './{phone}'

const wide = useMediaQuery('(min-width: 768px)')
</script>

<template>
  <Desktop v-if="wide" v-bind="$attrs" />
  <Phone v-else v-bind="$attrs" />
</template>
"""

PLAIN_APP = """<script setup>
import {{ RouterView }} from 'vue-router'
{script}</script>

<template>
  <div class="h-screen w-full overflow-hidden bg-surface-base">
    <RouterView />
  </div>
</template>
"""

#: Per recipe: the docs wrapper(s) and how the routes are made.
#:   routes: list of (path, page under src/pages, props) or "own" when the
#:           recipe folder has its own router.ts.
#:   app:    "plain", or a wrapper file whose script and template become App.vue.
RECIPES = {
	"deals": {
		"switch": ("DealsDesktop.vue", "DealsMobile.vue", "Deals.vue"),
		"routes": [("/", "Deals.vue", False), ("/deals/:id", "Deals.vue", True)],
		"app": "plain",
	},
	"tasks": {
		"switch": ("TasksDesktop.vue", "TasksMobile.vue", "Tasks.vue"),
		"routes": [("/", "Tasks.vue", False), ("/tasks/:id", "Tasks.vue", True)],
		"app": "plain",
		# Who is looking at the list. Noor has no tasks yet; Leo's are all done.
		"app_script": (
			"import { watchEffect } from 'vue'\n"
			"import { useDemoState } from 'sketch:variants'\n"
			"import { list, viewers } from './lib/tasks'\n\n"
			"// Who is looking at the list. Noor has no tasks yet; Leo's are all done.\n"
			"const viewer = useDemoState('Viewing as', viewers)\n"
			"watchEffect(() => (list.viewer = viewer.value))\n"
		),
	},
	"tickets": {
		"routes": [("/", "TicketsDesktop.vue", False), ("/tickets/:id", "TicketsDesktop.vue", True)],
		"app": "plain",
	},
	"mail": {"routes": "own", "app": "Mail.vue"},
	"files": {"routes": "own", "app": "Files.vue"},
}

IMPORT = re.compile(r"""((?:import|export)\b[^'"]*?\bfrom\s*|import\s*)(['"])(\.{1,2}/[^'"]+)\2""")
CSS_IMPORT = re.compile(r"""^import\s+['"](\.{1,2}/[^'"]+\.css)['"]\s*;?\n""", re.M)
RECIPE_STATE = re.compile(r"\buseRecipeState\b")
EXTENSIONS = ("", ".ts", ".js", ".vue", "/index.ts")


def resolve(source: Path, spec: str, root: Path) -> Path:
	"""The file a relative import names, as a path under `root`."""
	base = (source.parent / spec).resolve()
	for ext in EXTENSIONS:
		candidate = Path(str(base) + ext)
		if candidate.is_file():
			return candidate.relative_to(root)
	raise FileNotFoundError(f"{source.relative_to(root)} imports {spec}, which is missing")


def destination(rel: Path, slug: str) -> Path:
	"""Where a checkout file lands in the Sketch tree."""
	parts = rel.parts
	if parts[0] == slug:
		return Path("src", *parts[1:])
	if parts[0] == "shell":
		return Path("src", "shell", *parts[1:])
	raise ValueError(f"{rel} is outside {slug}/ and shell/")


def relative(from_file: Path, to_file: Path, keep_ext: bool) -> str:
	spec = os.path.relpath(to_file, from_file.parent).replace(os.sep, "/")
	if not spec.startswith("."):
		spec = "./" + spec
	if not keep_ext and to_file.suffix in (".ts", ".js"):
		spec = spec[: -len(to_file.suffix)]
	return spec


def shim_imports(text: str, dest: Path) -> str:
	"""Point a frappe-ui name the Runtime lacks at its vendored copy."""

	def fix(match):
		names = [n.strip() for n in match.group(1).split(",") if n.strip()]
		keep = [n for n in names if n not in SHIMS]
		moved = [n for n in names if n in SHIMS]
		if not moved:
			return match.group(0)
		lines = []
		if keep:
			lines.append("import { " + ", ".join(keep) + " } from 'frappe-ui'")
		for name in moved:
			target = Path("src", "shell", SHIMS[name][1])
			spec = relative(dest, target, keep_ext=target.suffix == ".vue")
			lines.append(f"import {name} from '{spec}'" if target.suffix == ".vue" else f"import {{ {name} }} from '{spec}'")
		return "\n".join(lines)

	return re.sub(r"import\s*\{([^}]*)\}\s*from\s*'frappe-ui'", fix, text)


def convert(checkout: Path, slug: str) -> dict[str, str]:
	recipes = checkout / "docs" / "components" / "recipes"
	config = RECIPES[slug]
	tree: dict[str, str] = {}
	css: list[str] = []
	pending = sorted(p for p in (recipes / slug).rglob("*") if p.is_file() and p.suffix in (".vue", ".ts", ".js"))
	if config["app"] != "plain":
		pending.append(recipes / config["app"])
	seen = set()
	while pending:
		source = pending.pop(0)
		rel = source.relative_to(recipes)
		if rel in seen:
			continue
		seen.add(rel)
		text = source.read_text(encoding="utf-8")
		is_app = rel == Path(config["app"])
		dest = Path("src", "App.vue") if is_app else destination(rel, slug)
		if rel.parts[0] == "shell" and rel.name == "recipeState.ts":
			text = "// Sketch shows these in the states pill.\nexport { useDemoState as useRecipeState } from 'sketch:variants'\n"
		for spec in CSS_IMPORT.findall(text):
			css.append((source.parent / spec).resolve().read_text(encoding="utf-8"))
		text = CSS_IMPORT.sub("", text)

		def rewrite(match):
			prefix, quote, spec = match.groups()
			target_rel = resolve(source, spec, recipes)
			if target_rel.name == "recipeRoutes.ts":
				return match.group(0)
			pending.append(recipes / target_rel)
			keep_ext = Path(spec).suffix in (".vue", ".js", ".ts")
			return f"{prefix}{quote}{relative(dest, destination(target_rel, slug), keep_ext)}{quote}"

		text = IMPORT.sub(rewrite, text)
		text = shim_imports(text, dest)
		if is_app:
			text = re.sub(r"^import \{ useRecipeRoutes \}[^\n]*\n", "", text, flags=re.M)
			text = re.sub(r"^import routes from [^\n]*\n", "", text, flags=re.M)
			text = re.sub(r"^\s*useRecipeRoutes\(routes\)\n", "", text, flags=re.M)
		tree[str(dest)] = text

	used = "\n".join(tree.values())
	for name, (path, filename) in SHIMS.items():
		if re.search(rf"\b{name}\b", used) and f"src/shell/{filename}" not in tree:
			tree[f"src/shell/{filename}"] = shim_source(checkout / path, name)

	if "switch" in config:
		desktop, phone, page = config["switch"]
		tree[f"src/pages/{page}"] = PHONE_SWITCH.format(desktop=desktop, phone=phone)
	if config["routes"] != "own":
		tree["src/router.ts"] = routes_file(config["routes"])
	if config["app"] == "plain":
		tree["src/App.vue"] = PLAIN_APP.format(script=config.get("app_script", ""))
	if css:
		tree["src/App.vue"] += "\n<style>\n" + "\n".join(c.strip() + "\n" for c in css) + "</style>\n"

	for path, text in tree.items():
		assert "recipeRoutes" not in text or path.endswith("recipeRoutes.ts"), path
	return {path: text for path, text in sorted(tree.items()) if not path.endswith("recipeRoutes.ts")}


def routes_file(routes) -> str:
	pages = sorted({page for _, page, _ in routes})
	lines = ["// The Runtime creates the router in hash mode. A prototype exports routes only."]
	lines += [f"import {Path(p).stem} from './pages/{p}'" for p in pages]
	lines += ["", "export default ["]
	for path, page, props in routes:
		extra = ", props: true" if props else ""
		lines.append(f"  {{ path: '{path}', component: {Path(page).stem}{extra} }},")
	lines.append("]")
	return "\n".join(lines) + "\n"


def shim_source(path: Path, name: str) -> str:
	text = path.read_text(encoding="utf-8")
	header = f"// Vendored from frappe-ui {path.parent.name}: the Runtime this recipe pins may not export `{name}` yet.\n"
	if path.suffix == ".vue":
		# `resolvePropValue` is a frappe-ui internal: a lookup with a fallback.
		text = text.replace(
			"import { resolvePropValue } from '../../utils/resolvePropValue'\n",
			"const resolvePropValue = (table, value, fallback) => (value in table ? table[value] : fallback)\n",
		)
		text = re.sub(r"import type \{[^}]*\} from '\./types'\n", "", text)
		text = re.sub(r"defineProps<TagProps>\(\)", "defineProps<{ theme?: string; size?: string; variant?: string; label?: string | number; dismissible?: boolean; disabled?: boolean }>()", text)
		text = re.sub(r"defineEmits<TagEmits>\(\)", "defineEmits(['dismiss'])", text)
		text = text.replace("defineSlots<TagSlots>()\n", "").replace("defineExpose<TagExposed>(", "defineExpose(")
		return text.replace("<script lang=\"ts\" setup>\n", "<script lang=\"ts\" setup>\n" + header, 1)
	return header + text


def main(argv):
	checkout = Path(argv[0]).resolve()
	for slug in argv[1:]:
		tree = convert(checkout, slug)
		out = HERE / slug / "src"
		shutil.rmtree(out, ignore_errors=True)
		for path, text in tree.items():
			target = HERE / slug / path
			target.parent.mkdir(parents=True, exist_ok=True)
			target.write_text(text, encoding="utf-8")
		print(f"{slug}: {len(tree)} files")


if __name__ == "__main__":
	main(sys.argv[1:])
