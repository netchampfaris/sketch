# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Every `<Variants>` in a Prototype is one row of the canvas's Show list, and each row shows its set.

A set is one tag: its file and its name. The canvas once listed what each route drew as it opened, page by page, so a
set in a component that three pages draw (an app shell's settings dialog) was three rows, and a set the opening render
never drew was no row at all: one in a closed dialog, behind a page state, in another set's option that is not the
default, outside every page (App.vue), or in a tab nobody opened.

Now the canvas reads every tag from the source (`runtime/viewer/boot.js` `catalogOf`), lists each once under the first
page that draws it, and looks for the ones the opening renders missed (`runtime/variants/hosts.ts`): with the page's
dialogs open, then with each state or option picked, then drawn on its own over the page that imports it.

`canvas_set_catalog.mjs` drives the canvas in a real browser. Skips when node, Playwright, the web server or the built
shell is absent. A skip is not a pass.
"""

import json
import os
import unittest

import frappe
from frappe.sessions import delete_session
from frappe.tests import IntegrationTestCase

from sketch.tests import utils
from sketch.tests.test_viewer_api import open_session
from sketch.viewer import SHELL_HTML

SCRIPT = "canvas_set_catalog.mjs"

ROUTER_VIEW = "<script setup>\nimport { RouterView } from 'vue-router'\n</script>\n\n"


def options(name: str, *pairs: tuple[str, str]) -> str:
	"""A `<Variants>` tag whose options each draw one line of words."""
	slots = "".join(f"<template #{slot}><p>{words}</p></template>" for slot, words in pairs)
	return f"<Variants name='{name}'>{slots}</Variants>"


def dialog(title: str) -> str:
	return f"<Dialog v-model:open='settingsOpen' title='{title}'><p>{title} settings</p></Dialog>"


# One component, drawn by three pages through their shell. Its options are dialogs, closed, as in an app's settings.
SHARED = {
	"src/App.vue": ROUTER_VIEW + "<template>\n  <RouterView />\n</template>\n",
	"src/state.ts": "import { ref } from 'vue'\nexport const settingsOpen = ref(false)\n",
	"src/components/Shell.vue": (
		"<script setup>\nimport AppSettings from './AppSettings.vue'\n</script>\n\n"
		"<template>\n  <main><slot /></main>\n  <AppSettings />\n</template>\n"
	),
	"src/components/AppSettings.vue": (
		"<script setup>\nimport { Dialog } from 'frappe-ui'\nimport { Variants } from 'sketch:variants'\n"
		"import { settingsOpen } from '../state'\n</script>\n\n"
		"<template>\n  <Variants name='Settings layout'>\n"
		f"    <template #sidebar>{dialog('Sidebar')}</template>\n"
		f"    <template #tabs>{dialog('Tabs')}</template>\n"
		f"    <template #one-page>{dialog('One page')}</template>\n"
		"  </Variants>\n</template>\n"
	),
	"src/pages/Gallery.vue": (
		"<script setup>\nimport { Variants } from 'sketch:variants'\nimport Shell from '../components/Shell.vue'\n</script>\n\n"
		"<template>\n  <Shell><h1>Gallery page</h1>"
		+ options("Gallery grid", ("cards", "Card grid"), ("list", "List grid"))
		+ "</Shell>\n</template>\n"
	),
	"src/pages/Feed.vue": (
		"<script setup>\nimport { useDemoState } from 'sketch:variants'\nimport Shell from '../components/Shell.vue'\n"
		"const feed = useDemoState('Feed', ['Many items', 'No results'])\n</script>\n\n"
		"<template>\n  <Shell><h1>Feed page {{ feed }}</h1></Shell>\n</template>\n"
	),
	"src/pages/About.vue": (
		"<script setup>\nimport Shell from '../components/Shell.vue'\n</script>\n\n"
		"<template>\n  <Shell><h1>About page</h1></Shell>\n</template>\n"
	),
	"src/router.ts": (
		"import Gallery from './pages/Gallery.vue'\nimport Feed from './pages/Feed.vue'\nimport About from './pages/About.vue'\n\n"
		"export default [\n  { path: '/', component: Gallery },\n  { path: '/feed', component: Feed },\n"
		"  { path: '/about', component: About },\n]\n"
	),
}

# Sets the page does not draw as it opens: in a closed dialog, behind a page state, in an option that is not the
# default, in App.vue outside every page, and in a tab component nobody opened. The Banner's Bold option has a
# component state of its own, drawn outside every page.
HIDDEN = {
	"src/App.vue": (
		"<script setup>\nimport { RouterView } from 'vue-router'\nimport { Variants } from 'sketch:variants'\n"
		"import BoldBanner from './components/BoldBanner.vue'\n</script>\n\n"
		"<template>\n  <Variants name='Banner'><template #slim><p style='width: 240px'>Slim banner</p></template>"
		"<template #bold><BoldBanner /></template></Variants>\n  <RouterView />\n</template>\n"
	),
	"src/components/BoldBanner.vue": (
		"<script setup>\nimport { useDemoState } from 'sketch:variants'\n"
		"const tone = useDemoState('Tone', ['Warm tone', 'Cool tone'], { of: 'Banner/Bold' })\n</script>\n\n"
		"<template>\n  <p style='width: 240px'>Bold banner {{ tone }}</p>\n</template>\n"
	),
	"src/pages/Home.vue": (
		"<script setup>\nimport { ref } from 'vue'\nimport { Dialog, Popover } from 'frappe-ui'\n"
		"import { Variants, useDemoState } from 'sketch:variants'\nimport TabPanel from '../components/TabPanel.vue'\n"
		"const data = useDemoState('Data', ['Many items', 'No results'])\nconst open = ref(false)\nconst tab = ref('one')\n"
		"const later = 'Dynamic name'\nconst confirm = ref(false)\n"
		"</script>\n\n<template>\n  <h1>Home page</h1>\n  <button @click='open = true'>Details</button>\n"
		"  <Dialog v-model:open='open' title='Details'>"
		+ "<Variants name='Dialog body'><template #plain><p>Plain dialog body</p></template><template #rich><div><p>Rich dialog body</p>"
		"<Dialog v-model:open='confirm' title='Confirm'><p>Confirm inside option</p></Dialog></div></template></Variants>"
		+ "</Dialog>\n  <RouterLink to='/issues/new'>New issue</RouterLink>\n  <RouterLink to='/issues/42'>Issue</RouterLink>\n"
		"  <div v-for='row in []'>"
		"<Variants name='Row style'><template #plain><p>{{ row.name }} plain</p></template>"
		"<template #bold><p>{{ row.name }} bold</p></template></Variants></div>\n  <div v-if=\"data === 'No results'\">"
		+ options("Empty illustration", ("calm", "Calm illustration"), ("bright", "Bright illustration"))
		+ "</div>\n  <Variants name='Layout'><template #list><p>List layout</p></template>"
		"<template #grid><div><p>Grid layout</p><Variants name='Grid density'><template #roomy><p>Roomy grid</p></template>"
		"<template #dense><div><p>Dense grid</p>"
		+ options("Dense cell", ("square", "Square cell"), ("round", "Round cell"))
		+ "</div></template></Variants></div></template></Variants>\n  <button @click=\"tab = 'two'\">Two</button>\n"
		"  <div v-if=\"tab === 'two'\"><TabPanel />"
		+ options("Inline tab", ("short", "Short inline tab"), ("long", "Long inline tab"))
		+ "</div>\n  <!-- <Variants name='Commented out'><template #a /><template #b /></Variants> -->\n"
		"  <Popover><template #target><button>Menu</button></template><template #body>"
		+ options("Menu style", ("compact", "Compact menu"), ("roomy", "Roomy menu"))
		+ "</template></Popover>\n"
		"  <div v-if=\"tab === 'three'\"><variants name='Kebab set'><template #a><p>Kebab one</p></template>"
		"<template #b><p>Kebab two</p></template></variants>"
		"<Variants name='Kebab set'><template #a><p>Kebab one</p></template><template #b><p>Kebab two</p></template></Variants>"
		"<Variants :name=\"'Bound name'\"><template #a><p>Bound one</p></template><template #b><p>Bound two</p></template></Variants>"
		"<Variants :name='later'><template #a><p>Dynamic one</p></template><template #b><p>Dynamic two</p></template></Variants>"
		"</div>\n</template>\n"
	),
	"src/components/TabPanel.vue": (
		"<script setup>\nimport { Variants } from 'sketch:variants'\n</script>\n\n<template>\n  "
		+ options("Tab panel", ("cards", "Card panel"), ("table", "Table panel"))
		+ "\n</template>\n"
	),
	"src/pages/IssueDetail.vue": (
		"<script setup>\nimport { useRoute } from 'vue-router'\nimport { Variants } from 'sketch:variants'\n"
		"const route = useRoute()\n</script>\n\n<template>\n  <h1>Issue {{ route.params.id }}</h1>\n"
		"  <Variants name='Issue layout'><template #wide><p>Wide issue {{ route.params.id }}</p></template>"
		"<template #narrow><p>Narrow issue {{ route.params.id }}</p></template></Variants>\n</template>\n"
	),
	# A fixed route beside the one with params: the source links to it first, and it must not stand in for /issues/:id.
	"src/pages/NewIssue.vue": "<template>\n  <h1>New issue page</h1>\n</template>\n",
	"src/router.ts": (
		"import Home from './pages/Home.vue'\nimport IssueDetail from './pages/IssueDetail.vue'\n"
		"import NewIssue from './pages/NewIssue.vue'\n\n"
		"export default [{ path: '/', component: Home }, { path: '/issues/new', component: NewIssue }, "
		"{ path: '/issues/:id', component: IssueDetail }]\n"
	),
}

# What each set's two or three tiles say, in order.
HIDDEN_WORDS = {
	"Banner": ["Slim banner", "Bold banner"],
	"Dialog body": ["Plain dialog body", "Rich dialog body"],
	"Empty illustration": ["Calm illustration", "Bright illustration"],
	"Layout": ["List layout", "Grid layout"],
	"Grid density": ["Roomy grid", "Dense grid"],
	"Dense cell": ["Square cell", "Round cell"],
	"Tab panel": ["Card panel", "Table panel"],
	"Inline tab": ["Short inline tab", "Long inline tab"],
	"Menu style": ["Compact menu", "Roomy menu"],
	"Kebab set": ["Kebab one", "Kebab two"],
	"Bound name": ["Bound one", "Bound two"],
	"Dynamic name": ["Dynamic one", "Dynamic two"],
	# On a route with params, drawn at the path the source links to.
	"Issue layout": ["Wide issue 42", "Narrow issue 42"],
}

# A set outside every page with the name of a page's own set: two rows, each showing its own set. The page's keeps its
# key, so a link written before still opens it.
CLASH = {
	"src/App.vue": (
		"<script setup>\nimport { RouterView } from 'vue-router'\nimport { Variants } from 'sketch:variants'\n</script>\n\n"
		"<template>\n  <Variants name='Layout'><template #top><p style='width: 240px'>Top bar</p></template>"
		"<template #side><p style='width: 240px'>Side bar</p></template></Variants>\n  <RouterView />\n</template>\n"
	),
	"src/pages/Home.vue": (
		"<script setup>\nimport { Variants } from 'sketch:variants'\n</script>\n\n<template>\n  "
		"<Variants name='Layout'><template #list><p style='width: 240px'>List layout</p></template>"
		"<template #grid><p style='width: 240px'>Grid layout</p></template></Variants>\n</template>\n"
	),
	"src/router.ts": "import Home from './pages/Home.vue'\n\nexport default [{ path: '/', component: Home }]\n",
}


class TestCanvasSetCatalog(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()

		reason = utils.node_reason() or utils.webserver_reason()
		if not reason and not os.path.isfile(frappe.get_app_path("sketch", *SHELL_HTML)):
			reason = "the frontend is not built, so there is no shell page"
		if reason:
			raise unittest.SkipTest(reason)

		cls.owner = utils.make_user("cnvcat", "d2tcnvcat")
		cls.addClassCleanup(utils.drop_user, cls.owner)
		viewers = {}
		for slug, tree in (("d2t-cat-shared", SHARED), ("d2t-cat-hidden", HIDDEN), ("d2t-cat-clash", CLASH)):
			doc = utils.make_prototype(cls.owner, slug, files=tree)
			cls.addClassCleanup(utils.drop_prototype, doc.name)
			viewers[slug] = f"/u/{utils.username_of(cls.owner)}/{doc.slug}"
		frappe.db.commit()

		sid, _ = open_session(cls.owner)
		cls.addClassCleanup(delete_session, sid)
		visits = [
			{
				"name": "shared",
				"viewer": viewers["d2t-cat-shared"],
				"hash": "/?canvas=set:gallery/settings-layout",
			},
			# A link written while the set was listed once per page, by a page that no longer lists it.
			{
				"name": "oldLink",
				"viewer": viewers["d2t-cat-shared"],
				"hash": "/feed?canvas=set:feed/settings-layout",
			},
			{"name": "hidden", "viewer": viewers["d2t-cat-hidden"], "hash": "/?canvas=set:home/layout"},
			# The component states of an option of a set outside every page.
			{
				"name": "appStates",
				"viewer": viewers["d2t-cat-hidden"],
				"hash": "/?canvas=opt:home/banner/bold",
			},
			{"name": "clash", "viewer": viewers["d2t-cat-clash"], "hash": "/?canvas=set:home/layout"},
		]
		entry = f"{utils.playwright_root()}/playwright/index.mjs"
		run = utils.run_node(
			SCRIPT, entry, utils.site_host(), str(utils.webserver_port()), sid, json.dumps(visits)
		)
		if run.returncode != 0:
			raise AssertionError(f"{SCRIPT} failed:\n{run.stdout[-4000:]}\n{run.stderr[-4000:]}")
		cls.answer = json.loads(run.stdout)

	def say(self) -> str:
		return json.dumps(self.answer, indent=1)[:8000]

	def rows(self, name: str) -> list[str]:
		return [r["text"] for r in self.answer["visits"][name]["rows"]]

	def click(self, name: str, label: str) -> dict:
		clicks = [c for c in self.answer["visits"][name]["clicks"] if c["clicked"].split(" · ")[0] == label]
		self.assertEqual(len(clicks), 1, self.say())
		return clicks[0]

	def test_a_set_three_pages_draw_is_one_row(self):
		rows = self.rows("shared")
		self.assertEqual(
			[r for r in rows if r.startswith("Settings layout")], ["Settings layout · Gallery"], self.say()
		)
		self.assertEqual(len(rows), len(set(rows)), self.say())
		self.assertIn("Gallery grid · Gallery", rows, self.say())

	def test_the_shared_set_shows_its_options(self):
		texts = [t["text"] for t in self.click("shared", "Settings layout")["tiles"]]
		self.assertEqual(len(texts), 3, self.say())
		for words, text in zip(
			["Sidebar settings", "Tabs settings", "One page settings"], texts, strict=True
		):
			self.assertIn(words, text, self.say())

	def test_an_old_link_by_another_page_still_opens_the_set(self):
		visit = self.answer["visits"]["oldLink"]
		self.assertEqual(
			[r["text"] for r in visit["rows"] if r["selected"]], ["Settings layout · Gallery"], self.say()
		)
		self.assertEqual(len(visit["tiles"]), 3, self.say())

	def test_every_hidden_set_is_one_row(self):
		labels = [r.split(" · ")[0] for r in self.rows("hidden")]
		for name in HIDDEN_WORDS:
			self.assertEqual(labels.count(name), 1, f"{name}\n{self.say()}")

	def test_every_hidden_set_shows_its_options(self):
		for name, words in HIDDEN_WORDS.items():
			with self.subTest(name):
				texts = [t["text"] for t in self.click("hidden", name)["tiles"]]
				self.assertEqual(len(texts), len(words), self.say())
				for want, text in zip(words, texts, strict=True):
					self.assertIn(want, text, self.say())

	def test_an_app_set_option_shows_each_of_its_states(self):
		texts = [t["text"] for t in self.answer["visits"]["appStates"]["tiles"]]
		self.assertEqual(len(texts), 2, self.say())
		for want, text in zip(["Warm tone", "Cool tone"], texts, strict=True):
			self.assertIn(want, text, self.say())

	def test_a_set_nothing_can_draw_stays_listed_and_says_it_needs_its_page(self):
		self.assertIn("Row style", [r.split(" · ")[0] for r in self.rows("hidden")], self.say())
		texts = [t["text"] for t in self.click("hidden", "Row style")["tiles"]]
		self.assertEqual(len(texts), 2, self.say())
		for text in texts:
			self.assertIn("This switcher needs its page to show", text, self.say())
			self.assertIn("Open page", text, self.say())
			self.assertNotIn("Could not", text, self.say())

	def test_a_dialog_inside_an_option_stays_closed(self):
		texts = [t["text"] for t in self.click("hidden", "Dialog body")["tiles"]]
		self.assertNotIn("Confirm inside option", " ".join(texts), self.say())

	def test_a_set_written_twice_is_listed_once(self):
		labels = [r.split(" · ")[0] for r in self.rows("hidden")]
		self.assertNotIn("Commented out", labels, self.say())
		self.assertEqual(len(labels), len(set(labels)), self.say())
		# Home.vue writes Kebab set twice, both hidden: one set, never a "Kebab set 2".
		self.assertIn("Kebab set", labels, self.say())
		self.assertNotIn("Kebab set 2", labels, self.say())

	def test_two_sets_of_one_name_are_two_rows_each_showing_its_own(self):
		visit = self.answer["visits"]["clash"]
		self.assertEqual([r["text"] for r in visit["rows"]], ["Layout · Home", "Layout 2 · Home"], self.say())
		# The link written before names the page's own set.
		self.assertEqual([r["text"] for r in visit["rows"] if r["selected"]], ["Layout · Home"], self.say())
		for label, words in (
			("Layout", ["List layout", "Grid layout"]),
			("Layout 2", ["Top bar", "Side bar"]),
		):
			with self.subTest(label):
				texts = [t["text"] for t in self.click("clash", label)["tiles"]]
				self.assertEqual(len(texts), 2, self.say())
				for want, text in zip(words, texts, strict=True):
					self.assertIn(want, text, self.say())

	def test_no_errors(self):
		self.assertEqual(self.answer["errors"], [], self.say())
