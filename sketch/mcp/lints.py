# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Design lints: hand-built markup that a frappe-ui component or a Sketch reference covers.

They come back on `write_files`, the edits and `check`, at the moment of the
mistake, each naming the component to use and the file to read. Heuristics,
not a parser: a lint is a nudge to look, worded so a false one costs a glance.
"""

import re

from sketch import prototype_files

#: Read first, matched to the screen. Returned by `create_prototype`.
MUST_READ = """Read before your first write_files, with get_skill: the whole guide (no arguments: prototype, ui-basics and design), then each screen's reference in design/references/: list or table lists.md and toolbars-and-filters.md; detail record-page.md; dashboard dashboard.md; personal home home.md; form forms-and-wizards.md; settings settings.md; board cards-and-boards.md; calendar calendar.md; chat or inbox chat-and-inbox.md; sign-in, onboarding or a checklist onboarding.md; scores or reviews ratings-and-reviews.md; org chart or flow node-diagrams.md; landing landing.md; every app app-shell.md and empty-and-loading.md.
add_block installs a working board, home, inbox, checklist, score-summary or node-diagram: use it, then edit the copies.

What matters most:
- frappe-ui components and tokens only. Gray first, one accent, one primary action per screen.
- Breadcrumbs in every PageHeader. A narrow-column page (settings-like, a form, one record) opens with the page header in app-shell.md; lists, boards and split views do not.
- Say how much: counts on nav items and section titles ("Needs review 14"), "3 of 8 done" with a Progress, what is left.
- A number carries its context: a delta, a period, or the action that changes it.
- Charts from frappe-ui/charts only, each in a ChartCard with its title inside.
- Every list has a First use and a No results state, switchable with useDemoState."""

RAW_PALETTE = re.compile(
	r"\b(?:bg|text|border|ring|divide|fill|stroke)-(?:gray|slate|zinc|neutral|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose)-\d{2,3}\b"
)


def template_of(text: str) -> str:
	start, end = text.find("<template"), text.rfind("</template>")
	return text[start:end] if start != -1 and end != -1 else ""


CHART_TAG = re.compile(
	r"^(Bar|Line|Area|Donut|Funnel|PercentageBar|Heatmap|CalendarHeatmap|Scatter|Sankey)Chart$"
)
TAG = re.compile(r"<(/?)([A-Za-z][\w.-]*)((?:[^>\"']|\"[^\"]*\"|'[^']*')*?)(/?)>")


def bare_charts(tpl: str) -> int:
	"""Charts with no ChartCard, and no element with a plain `border` class, among their 3 nearest ancestors."""
	stack, bare = [], 0
	for m in TAG.finditer(tpl):
		close, name, attrs, selfclose = m.groups()
		if close:
			while stack and stack.pop()[0] != name:
				pass
			continue
		if CHART_TAG.match(name) and not any(card for _, card in stack[-3:]):
			bare += 1
		if not selfclose:
			klass = " ".join(re.findall(r'class="([^"]*)"', attrs))
			stack.append((name, name == "ChartCard" or bool(re.search(r"(?<![:\w-])border(?![-\w])", klass))))
	return bare


def lint_file(path: str, text: str) -> list[str]:
	if not path.endswith(".vue"):
		return []
	tpl = template_of(text)
	found = []

	def add(message: str) -> None:
		found.append(f"{path}: {message}")

	if "<table" in tpl:
		add(
			"a <table>. Use the List family from frappe-ui/list (List, ListHeader, ListRows, ListRow, ListCell). Read design/references/lists.md."
		)
	if re.search(r"fixed inset-0|bg-black/\d", tpl):
		add(
			"a hand-built overlay. Use Dialog with v-model:open, or dialog.confirm / dialog.prompt, or BottomSheet on a phone."
		)
	raw = re.findall(r"<(input|select|textarea)\b", tpl)
	if raw:
		add(
			f"{len(raw)} raw <{'/'.join(sorted(set(raw)))}>. Use FormControl, TextInput, Select, Textarea, Checkbox or Switch (design/references/forms-and-wizards.md; a composer: chat-and-inbox.md)."
		)
	buttons = len(re.findall(r"<button\b", tpl))
	if buttons > 3:
		add(
			f"{buttons} raw <button>. Use Button (variant ghost/subtle/solid) for actions; a whole clickable row may stay a button."
		)
	if (
		re.search(
			r"absolute[^\"]*\bz-\d+[^\"]*shadow-(md|lg|xl)|shadow-(md|lg|xl)[^\"]*absolute[^\"]*\bz-\d+", tpl
		)
		and "Dropdown" not in text
		and "Popover" not in text
	):
		add("a hand-built floating menu or panel. Use Dropdown, Popover or HoverCard.")
	if RAW_PALETTE.search(text) or re.search(r"#[0-9a-fA-F]{6}\b", tpl):
		add(
			"raw colours (hex or bg-gray-100 style). Use tokens: text-ink-*, bg-surface-*, border-outline-* (prototype/references/tokens.md)."
		)
	big_numbers = len(
		re.findall(
			r'class="[^"]*\btext-(?:xl|2xl|3xl|4xl)\b[^"]*\btabular-nums\b|class="[^"]*\btabular-nums\b[^"]*\btext-(?:xl|2xl|3xl|4xl)\b',
			tpl,
		)
	)
	if big_numbers and "NumberCard" not in text:
		add(
			"a hand-built KPI or stat tile. On a dashboard use NumberCard from frappe-ui/charts (design/references/dashboard.md). A personal home's strip, where each number has its own Button, is fine (design/references/home.md)."
		)
	if (
		re.search(r':style="\{\s*(height|width):[^}]*%', tpl)
		and "frappe-ui/charts" not in text
		and "Progress" not in text
	):
		add(
			"bars drawn from divs. Use BarChart (or LineChart, DonutChart) from frappe-ui/charts inside a ChartCard. Read design/references/dashboard.md."
		)
	bare = bare_charts(tpl)
	if bare:
		add(
			f'{bare} chart(s) drawn bare on the page. Put each in <ChartCard class="h-72"> from frappe-ui/charts, with the title as the chart\'s own title prop, inside the card. Read design/references/dashboard.md.'
		)
	if re.search(r"(^|/)pages/[^/]*settings", path, re.I) and not re.search(
		r"\bSettings(Dialog|Panel|Row)\b", text
	):
		add(
			"a settings screen without the SettingsDialog family. Use the SettingsDialog family. Read design/references/settings.md."
		)
	if re.search(r'shrink-0[^"]*bg-surface-gray-1|bg-surface-gray-1[^"]*shrink-0', tpl):
		cards = re.findall(r'class="([^"]*\bp-3\b[^"]*)"', tpl)
		if any(re.search(r"(?<![:\w-])shadow(-sm|-md)?(?![-\w])", c) and "rotate" not in c for c in cards):
			add(
				"a board card with a shadow at rest. Per design/references/cards-and-boards.md a card is `rounded-6 border bg-surface-elevation-1 p-3`, `hover:shadow-sm` only."
			)
	return found


def lint(name: str, paths: list[str]) -> list[str]:
	found = []
	for path in paths:
		try:
			text = prototype_files.read_text(name, path)["content"]
		except Exception:
			continue
		found += lint_file(path, text)
	return found


def lint_tree(name: str) -> list[str]:
	return lint(name, [f["path"] for f in prototype_files.list_files(name)])


def note(found: list[str]) -> str:
	if not found:
		return ""
	return (
		"\n\nDesign lints (a frappe-ui component or a Sketch reference covers these; fix them or say why not):\n"
		+ "\n".join(f"- {line}" for line in found)
	)
