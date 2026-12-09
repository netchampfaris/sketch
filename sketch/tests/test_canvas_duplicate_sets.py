# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Every set and page is one row in the canvas's Show list, and only one row is ever selected.

A page component on three routes (`/`, `/settings` that opens a settings dialog as it mounts, `/demo/new` that opens a
new-prototype dialog), where each dialog declares a state of its own. Neither dialog route lists all the other does, so
both stay pages of their own (`runtime/variants/picker.ts` `foldRoutes`). They once shared the slug "gallery": every set
of the page was listed twice, under one value, and both copies showed selected. Now the page that lists the most keeps
the slug, the other takes its route as a suffix and lists only what it adds, and two rows that would read the same name
their route.

The control is the same tree without the dialog's own state: the routes fold into one page, as before. The third tree
is two page components with one title ("Offboarding"), each with a set. The fourth is one component on two routes that
list as much, where the main route keeps the slug though the other comes first in the router.

`canvas_duplicate_sets.mjs` drives the canvas in a real browser. Skips when node, Playwright, the web server or the built
shell is absent. A skip is not a pass.
"""

import json
import os
import unittest

import frappe
from frappe.sessions import delete_session
from frappe.tests import IntegrationTestCase

from sketch import annotations
from sketch.tests import utils
from sketch.tests.test_viewer_api import open_session
from sketch.viewer import SHELL_HTML

SCRIPT = "canvas_duplicate_sets.mjs"

APP = "<script setup>\nimport { RouterView } from 'vue-router'\n</script>\n\n<template>\n  <RouterView />\n</template>\n"


# A component in a dialog's body that declares a state and shows its value.
DEMO_IN_BODY = (
	"<script>\nimport {{ defineComponent, h }} from 'vue'\nimport {{ useDemoState }} from 'sketch:variants'\n"
	"const {name} = defineComponent({{ setup() {{ const v = useDemoState('{state}', {options}); return () => h('p', v.value) }} }})\n"
	"</script>\n"
)


def gallery_tree(dialog_state: bool) -> dict:
	"""The Gallery page on three routes. /settings opens the settings dialog, which declares Agents and holds the set
	Agent list. With `dialog_state`, the new-prototype dialog declares Answers and holds a set, Step: both exist only on
	/demo/new, where that dialog is open. /settings and /demo/new then list as much, and /settings, first, keeps the
	page's slug."""
	# What the new-prototype dialog holds, in every option.
	inside = (
		"<Answers /><Variants name='Step'><template #one><p>Step one</p></template>"
		"<template #two><p>Step two</p></template></Variants>"
		if dialog_state
		else "<p>New prototype body</p>"
	)
	return {
		"src/App.vue": APP,
		"src/state.ts": "import { ref } from 'vue'\nexport const settingsOpen = ref(false)\n",
		"src/pages/Gallery.vue": (
			"<script setup>\nimport { onMounted, ref } from 'vue'\n"
			"import AppSettings from '../components/AppSettings.vue'\nimport NewDialog from '../components/NewDialog.vue'\n"
			"import { settingsOpen } from '../state'\n"
			"const props = defineProps({ openNew: Boolean, openSettings: Boolean })\n"
			"const newOpen = ref(props.openNew)\n"
			"onMounted(() => { if (props.openSettings) settingsOpen.value = true })\n</script>\n\n"
			"<template>\n  <h1>Gallery page</h1>\n  <AppSettings />\n  <NewDialog v-model:open='newOpen' />\n</template>\n"
		),
		"src/components/AppSettings.vue": (
			"<script setup>\nimport { Variants } from 'sketch:variants'\nimport SettingsDialog from './SettingsDialog.vue'\n</script>\n\n"
			"<template>\n  <Variants name='Settings layout'>\n"
			"    <template #sidebar><SettingsDialog title='Sidebar' /></template>\n"
			"    <template #tabs><SettingsDialog title='Tabs' /></template>\n"
			"    <template #one-page><SettingsDialog title='One page' /></template>\n  </Variants>\n</template>\n"
		),
		"src/components/SettingsDialog.vue": (
			"<script setup>\nimport { Dialog } from 'frappe-ui'\nimport { Variants } from 'sketch:variants'\n"
			"import { settingsOpen } from '../state'\ndefineProps({ title: String })\n</script>\n\n"
			"<template>\n  <Dialog v-model:open='settingsOpen' :title='title'><Agents />\n"
			"    <Variants name='Agent list'><template #rows><p>Rows</p></template><template #cards><p>Cards</p></template></Variants>\n"
			"  </Dialog>\n</template>\n\n"
			+ DEMO_IN_BODY.format(name="Agents", state="Agents", options="['One', 'Many items']")
		),
		"src/components/NewDialog.vue": (
			"<script setup>\nimport { Variants } from 'sketch:variants'\n"
			"import NewOption from './NewOption.vue'\n"
			"const open = defineModel('open', { type: Boolean, default: false })\n</script>\n\n"
			"<template>\n  <Variants name='New prototype'>\n"
			"    <template #two-paths><NewOption v-model:open='open' title='Two paths' /></template>\n"
			"    <template #guided><NewOption v-model:open='open' title='Guided' /></template>\n  </Variants>\n</template>\n"
		),
		"src/components/NewOption.vue": (
			"<script setup>\nimport { Dialog } from 'frappe-ui'\nimport { Variants } from 'sketch:variants'\n"
			"defineProps({ title: String })\nconst open = defineModel('open', { type: Boolean, default: false })\n</script>\n\n"
			f"<template>\n  <Dialog v-model:open='open' :title='title'>\n    <div>{inside}</div>\n  </Dialog>\n</template>\n\n"
			# Declared in the dialog's body, so only a route that opens the dialog lists it.
			+ DEMO_IN_BODY.format(name="Answers", state="Answers", options="['First use', 'Long text']")
		),
		"src/router.ts": (
			"import Gallery from './pages/Gallery.vue'\n\nexport default [\n"
			"  { path: '/', component: Gallery },\n"
			"  { path: '/settings', component: Gallery, props: { openSettings: true } },\n"
			"  { path: '/demo/new', component: Gallery, props: () => ({ openNew: true }) },\n]\n"
		),
	}


def set_page(title: str, set_name: str, state: bool) -> str:
	"""A page with one set, and with `state` a page state too."""
	return (
		"<script setup>\nimport { Variants, useDemoState } from 'sketch:variants'\n"
		f"{'const s = useDemoState(' + repr('Status') + ', [' + repr('Open') + ', ' + repr('Closed') + '])' if state else ''}\n"
		"</script>\n\n"
		f"<template>\n  <h1>{title}</h1>\n  <Variants name='{set_name}'>\n"
		f"    <template #a><p>{title} A</p></template>\n    <template #b><p>{title} B</p></template>\n"
		"  </Variants>\n</template>\n"
	)


SAME_TITLE = {
	"src/App.vue": APP,
	"src/pages/Offboarding.vue": set_page("Offboarding", "Layout", state=True),
	"src/pages/Leavers.vue": set_page("Leavers", "Layout", state=False),
	"src/router.ts": (
		"import Offboarding from './pages/Offboarding.vue'\nimport Leavers from './pages/Leavers.vue'\n\nexport default [\n"
		"  { path: '/offboarding', component: Offboarding, meta: { title: 'Offboarding' } },\n"
		"  { path: '/offboarding/leavers', component: Leavers, meta: { title: 'Offboarding' } },\n]\n"
	),
}


def two_sets(first: str, second: str) -> str:
	"""Two sets, `second` drawn above `first`, so the Demo card lists it first while the canvas lists `first` first."""
	return (
		"<div style='display: flex; flex-direction: column-reverse'>"
		f"<Variants name='{first}'><template #a><p>{first} A</p></template><template #b><p>{first} B</p></template></Variants>"
		f"<Variants name='{second}'><template #a><p>{second} A</p></template><template #b><p>{second} B</p></template></Variants>"
		"</div>"
	)


LONE = "<Variants name='Lone'><template #only><p>Lone</p></template></Variants>"

# One component on two routes that list two sets each, none shared. /board/edit passes props and comes first in the
# router, but /board is the main page, so /board keeps the slug "board". /other and /board/edit each hold a set with one
# option under one key, "lone".
MAIN_ROUTE = {
	"src/App.vue": APP,
	"src/pages/Board.vue": (
		"<script setup>\nimport { Variants } from 'sketch:variants'\ndefineProps({ edit: Boolean })\n</script>\n\n"
		f"<template>\n  <h1>Board</h1>\n  <div v-if='edit'>{two_sets('Edit form', 'Edit fields')}{LONE}</div>\n"
		f"  <div v-else>{two_sets('Board layout', 'Board columns')}</div>\n</template>\n"
	),
	"src/pages/Other.vue": (
		"<script setup>\nimport { Variants } from 'sketch:variants'\n</script>\n\n"
		f"<template>\n  <h1>Other</h1>\n  {LONE}\n</template>\n"
	),
	"src/router.ts": (
		"import Board from './pages/Board.vue'\nimport Other from './pages/Other.vue'\n\nexport default [\n"
		"  { path: '/board/edit', component: Board, props: { edit: true } },\n"
		"  { path: '/board', component: Board },\n"
		"  { path: '/other', component: Other },\n]\n"
	),
}


def old_note() -> dict:
	"""A tile note made before the fix on /demo/new, on a set the main page (/settings) now lists for it."""
	return {
		"id": "demonew",
		"route": "/demo/new",
		"viewport": "1280x800",
		"selector": "",
		"component": "",
		"componentChain": [],
		"element": "",
		"text": "",
		"offset": {"x": 0.5, "y": 0.5},
		"rect": {"x": 0, "y": 0, "w": 0, "h": 0},
		"tile": {
			"kind": "set",
			"view": "set:gallery/new-prototype",
			"page": "Gallery",
			"group": "New prototype",
			"groupKey": "new-prototype",
			"option": "guided",
			"optionLabel": "Guided",
		},
		"note": "made on demo new",
		"createdAt": 1794857063006,
	}


class TestCanvasDuplicateSets(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()

		reason = utils.node_reason() or utils.webserver_reason()
		if not reason and not os.path.isfile(frappe.get_app_path("sketch", *SHELL_HTML)):
			reason = "the frontend is not built, so there is no shell page"
		if reason:
			raise unittest.SkipTest(reason)

		cls.owner = utils.make_user("cnvdup", "d2tcnvdup")
		cls.addClassCleanup(utils.drop_user, cls.owner)
		viewers = {}
		for slug, tree in (
			("d2t-dup-sets", gallery_tree(True)),
			("d2t-dup-control", gallery_tree(False)),
			("d2t-dup-title", SAME_TITLE),
			("d2t-dup-main", MAIN_ROUTE),
		):
			doc = utils.make_prototype(cls.owner, slug, files=tree)
			cls.addClassCleanup(utils.drop_prototype, doc.name)
			if slug == "d2t-dup-sets":
				annotations.save(doc.name, json.dumps({"notes": [old_note()]}), annotations.epoch(doc.name))
			viewers[slug] = f"/u/{utils.username_of(cls.owner)}/{doc.slug}"
		frappe.db.commit()

		sid, _ = open_session(cls.owner)
		cls.addClassCleanup(delete_session, sid)
		visits = [
			{
				"name": "dup",
				"viewer": viewers["d2t-dup-sets"],
				"hash": "/?canvas=set:gallery/settings-layout",
				"clickAll": True,
			},
			# Links written before the fix: the shared set, and a set only /demo/new lists, by the slug they had then.
			{
				"name": "oldShared",
				"viewer": viewers["d2t-dup-sets"],
				"hash": "/?canvas=set:gallery/new-prototype",
			},
			{"name": "oldStep", "viewer": viewers["d2t-dup-sets"], "hash": "/?canvas=set:gallery/step"},
			{
				"name": "oldStepOpt",
				"viewer": viewers["d2t-dup-sets"],
				"hash": "/?canvas=opt:gallery/step/one",
				"empty": True,
			},
			# A view that names nothing, opened on the renamed route: the canvas falls back to a set of the page.
			{
				"name": "fromDemo",
				"viewer": viewers["d2t-dup-sets"],
				"hash": "/demo/new?canvas=set:nothing/here",
			},
			# The same on the plain route, which folded into /settings and lists nothing of its own.
			{"name": "fromHome", "viewer": viewers["d2t-dup-sets"], "hash": "/?canvas=set:nothing/here"},
			{
				"name": "control",
				"viewer": viewers["d2t-dup-control"],
				"hash": "/?canvas=set:gallery/settings-layout",
			},
			{
				"name": "title",
				"viewer": viewers["d2t-dup-title"],
				"hash": "/offboarding?canvas=set:offboarding/layout",
				"clickAll": True,
			},
			# The Demo card's Open canvas on /board before the canvas has named its pages: the card's first set, Board columns.
			{"name": "demoFirstOpen", "viewer": viewers["d2t-dup-main"], "hash": "/board", "demoOpen": True},
			# The same on /demo/new, a route that adds a set: the card's first set is one the main page lists, not its own Step.
			{"name": "demoAdding", "viewer": viewers["d2t-dup-sets"], "hash": "/demo/new", "demoOpen": True},
			# A link written before the fix, by the main page's slug and a set only /board lists.
			{
				"name": "mainOld",
				"viewer": viewers["d2t-dup-main"],
				"hash": "/board?canvas=set:board/board-layout",
				"clickAll": True,
			},
			# A link to /other's one-option set: the same key on /board/edit counts for nothing there.
			# Fresh: the canvas keeps a lone set only while the link it opened on names it.
			{
				"name": "lone",
				"viewer": viewers["d2t-dup-main"],
				"hash": "/other?canvas=set:other/lone",
				"fresh": True,
			},
			# Last: it leaves the Note tool in hand.
			{
				"name": "oldPin",
				"viewer": viewers["d2t-dup-sets"],
				"hash": "/?canvas=set:gallery/new-prototype",
				"notePin": "made on demo new",
			},
		]
		entry = f"{utils.playwright_root()}/playwright/index.mjs"
		run = utils.run_node(
			SCRIPT, entry, utils.site_host(), str(utils.webserver_port()), sid, json.dumps(visits)
		)
		if run.returncode != 0:
			raise AssertionError(f"{SCRIPT} failed:\n{run.stdout[-4000:]}\n{run.stderr[-4000:]}")
		cls.answer = json.loads(run.stdout)

	def say(self) -> str:
		return json.dumps(self.answer, indent=1)[:6000]

	def rows(self, name: str) -> list[str]:
		return [r["text"] for r in self.answer["visits"][name]["rows"]]

	def selected(self, name: str) -> list[str]:
		return [r["text"] for r in self.answer["visits"][name]["rows"] if r["selected"]]

	def test_a_page_on_routes_that_each_add_something_lists_each_set_once(self):
		rows = self.rows("dup")
		sets = [
			"Settings layout · Gallery",
			"New prototype · Gallery",
			"Agent list · Gallery",
			"Step · Gallery",
		]
		self.assertCountEqual(rows[:4], sets, self.say())
		self.assertEqual(rows[4:], ["Gallery · /settings", "Gallery · /demo/new"], self.say())

	def test_the_control_folds_into_one_page(self):
		# /demo/new lists nothing /settings does not: it folds in, and the page is one row of states.
		rows = self.rows("control")
		self.assertCountEqual(
			rows[:3],
			["Settings layout · Gallery", "New prototype · Gallery", "Agent list · Gallery"],
			self.say(),
		)
		self.assertEqual(rows[3:], ["Gallery"], self.say())

	def test_two_pages_with_one_title_name_their_routes(self):
		self.assertEqual(
			self.rows("title"),
			[
				"Layout · Offboarding · /offboarding",
				"Layout · Offboarding · /offboarding/leavers",
				"Offboarding",
			],
			self.say(),
		)

	def test_only_one_row_is_ever_selected(self):
		for name in ("dup", "title"):
			visit = self.answer["visits"][name]
			self.assertEqual(len(self.selected(name)), 1, self.say())
			for click in visit["clicks"]:
				self.assertEqual(click["selected"], [click["clicked"]], self.say())
				self.assertGreater(click["tiles"], 0, self.say())

	def test_two_pages_with_one_title_show_their_own_set(self):
		clicks = {c["clicked"]: c for c in self.answer["visits"]["title"]["clicks"]}
		# Each row opens its own page's set: the old slug stays with the page that lists the most.
		self.assertEqual(self.selected("title"), ["Layout · Offboarding · /offboarding"], self.say())
		for row, view, route in (
			("Layout · Offboarding · /offboarding", "set:offboarding/layout", "/offboarding|"),
			(
				"Layout · Offboarding · /offboarding/leavers",
				"set:offboarding-offboarding-leavers/layout",
				"/offboarding/leavers|",
			),
		):
			click = clicks[row]
			self.assertRegex(click["hash"], rf"canvas={view}(&|$)", self.say())
			self.assertTrue(click["tileIds"], self.say())
			self.assertTrue(all(t.startswith(route) for t in click["tileIds"]), self.say())

	def test_a_pin_on_a_set_the_main_page_now_lists_stays_on_it(self):
		self.assertEqual(self.answer["visits"]["oldPin"]["notePins"], 1, self.say())

	def test_old_canvas_links_still_open(self):
		self.assertEqual(self.selected("oldShared"), ["New prototype · Gallery"], self.say())
		self.assertEqual(len(self.answer["visits"]["oldShared"]["tiles"]), 2, self.say())
		self.assertEqual(self.selected("oldStep"), ["Step · Gallery"], self.say())
		self.assertEqual(len(self.answer["visits"]["oldStep"]["tiles"]), 2, self.say())
		# One option's states view of the set only /demo/new lists, by its old slug: the canvas keeps the link (a view it
		# cannot find falls back to another) and says the option has no states built.
		self.assertIn("opt:gallery/step/one", self.answer["visits"]["oldStepOpt"]["hash"], self.say())
		self.assertEqual(self.answer["visits"]["oldStepOpt"]["emptyText"], 1, self.say())

	def test_a_first_open_lands_on_a_set_of_the_page(self):
		for name in ("fromDemo", "fromHome"):
			self.assertRegex(
				self.answer["visits"][name]["hash"], r"canvas=set:gallery(-demo-new)?/", self.say()
			)
			self.assertEqual(len(self.selected(name)), 1, self.say())

	def test_the_main_route_keeps_the_slug_over_a_first_route_that_lists_as_much(self):
		self.assertEqual(self.selected("mainOld"), ["Board layout · Board"], self.say())
		clicks = {c["clicked"]: c for c in self.answer["visits"]["mainOld"]["clicks"]}
		for row, view, route in (
			("Board layout · Board", "set:board/board-layout", "/board|"),
			("Edit form · Board", "set:board-board-edit/edit-form", "/board/edit|"),
		):
			click = clicks[row]
			self.assertRegex(click["hash"], rf"canvas={view}(&|$)", self.say())
			self.assertTrue(click["tileIds"], self.say())
			self.assertTrue(all(t.startswith(route) for t in click["tileIds"]), self.say())

	def test_the_demo_card_opens_its_first_set_before_the_canvas_has_loaded(self):
		self.assertEqual(self.selected("demoFirstOpen"), ["Board columns · Board"], self.say())
		self.assertRegex(
			self.answer["visits"]["demoFirstOpen"]["hash"], r"canvas=set:board/board-columns(&|$)", self.say()
		)

	def test_the_demo_card_on_an_adding_route_opens_the_main_pages_set(self):
		self.assertEqual(self.selected("demoAdding"), ["Settings layout · Gallery"], self.say())
		self.assertRegex(self.answer["visits"]["demoAdding"]["hash"], r"canvas=set:gallery/", self.say())

	def test_a_one_option_set_counts_only_on_the_page_the_link_names(self):
		self.assertEqual(self.selected("lone"), ["Lone · Other"], self.say())
		self.assertNotIn("Lone · Board", self.rows("lone"), self.say())

	def test_no_errors(self):
		self.assertEqual(self.answer["errors"], [], self.say())
