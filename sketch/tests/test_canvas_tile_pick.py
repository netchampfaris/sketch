# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""With Note or Comment on the canvas, a tile is picked from the way the plain page is, in a real browser.

On the plain page the element under the pointer is outlined and named ("CompactCard · Button"), and a pin keeps which
of the Prototype's components drew it, its file, its words and its path, so the agent reads where to change. On a tile
there used to be no outline at all, and a pin kept only its spot on the tile: the agent read "Pinned 15% across, 75%
down the tile". A tile's drawing is a snapshot (runtime/variants/snapshot.ts), a copy with no Vue components behind it,
so nothing could name what was under the pointer.

`canvas_tile_pick.mjs` hovers and pins the same elements on the plain page and on tiles: the Approve button's label, a
Badge and a table cell, on a non-default option's tile, on a zoomed-out canvas, and in a set whose options are dialogs.

Skips when node, Playwright, the web server or the built shell is absent. A skip is not a pass.
"""

import json
import os
import unittest

import frappe
from frappe.sessions import delete_session
from frappe.tests import IntegrationTestCase, set_user

from sketch import annotations
from sketch.mcp import tools
from sketch.tests import utils
from sketch.tests.test_viewer_api import open_session
from sketch.viewer import SHELL_HTML

SCRIPT = "canvas_tile_pick.mjs"


def card(name: str, width: int) -> str:
	return (
		"<script setup>\nimport { Badge, Button } from 'frappe-ui'\n</script>\n\n<template>\n"
		f"  <div class='w-[{width}px] rounded-lg border border-outline-gray-2 p-4'>\n"
		f"    <div class='flex items-center gap-2'><h2 class='text-lg font-semibold'>{name} card</h2>"
		"<Badge label='Open' theme='green' /></div>\n"
		"    <table class='mt-3 w-full text-sm'><tbody>"
		"<tr><td class='border px-2 py-1'>Alpha</td><td class='border px-2 py-1'>42</td></tr>"
		"<tr><td class='border px-2 py-1'>Beta</td><td class='border px-2 py-1'>7</td></tr></tbody></table>\n"
		"    <div class='mt-3'><Button variant='solid' label='Approve' /></div>\n  </div>\n</template>\n"
	)


def dialog(title: str) -> str:
	return (
		"<script setup>\nimport { Dialog } from 'frappe-ui'\n"
		"const open = defineModel('open', { type: Boolean, default: false })\n</script>\n\n"
		f"<template>\n  <Dialog v-model:open='open' title='{title}'>\n"
		f"    <p class='text-p-base'>{title} body</p>\n  </Dialog>\n</template>\n"
	)


TREE = {
	"src/App.vue": (
		"<script setup>\nimport { RouterView } from 'vue-router'\n</script>\n\n"
		"<template>\n  <div class='min-h-screen w-full bg-surface-base p-8 text-ink-gray-8'><RouterView /></div>\n</template>\n"
	),
	"src/components/CompactCard.vue": card("Compact", 320),
	"src/components/RoomyCard.vue": card("Roomy", 420),
	"src/components/NewSimple.vue": dialog("Simple start"),
	"src/components/NewRecipe.vue": dialog("From a recipe"),
	"src/pages/Home.vue": (
		"<script setup>\nimport { ref } from 'vue'\nimport { Variants } from 'sketch:variants'\n"
		"import CompactCard from '../components/CompactCard.vue'\nimport RoomyCard from '../components/RoomyCard.vue'\n"
		"import NewSimple from '../components/NewSimple.vue'\nimport NewRecipe from '../components/NewRecipe.vue'\n"
		"const open = ref(false)\n</script>\n\n"
		"<template>\n  <h1 class='text-xl'>Home</h1>\n"
		"  <Variants name='Card'><template #compact><CompactCard /></template><template #roomy><RoomyCard /></template></Variants>\n"
		"  <Variants name='New item'><template #simple><NewSimple v-model:open='open' /></template>"
		"<template #recipe><NewRecipe v-model:open='open' /></template></Variants>\n</template>\n"
	),
	"src/router.ts": "import Home from './pages/Home.vue'\n\nexport default [{ path: '/', component: Home }]\n",
}


class TestCanvasTilePick(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()

		reason = utils.node_reason() or utils.webserver_reason()
		if not reason and not os.path.isfile(frappe.get_app_path("sketch", *SHELL_HTML)):
			reason = "the frontend is not built, so there is no shell page"
		if reason:
			raise unittest.SkipTest(reason)

		cls.owner = utils.make_user("tilepick", "d2ttilepick")
		cls.addClassCleanup(utils.drop_user, cls.owner)
		cls.doc = utils.make_prototype(cls.owner, "d2t-tile-pick", files=TREE, is_public=True)
		cls.addClassCleanup(utils.drop_prototype, cls.doc.name)
		frappe.db.commit()

		sid, _ = open_session(cls.owner)
		cls.addClassCleanup(delete_session, sid)
		viewer = f"/u/{utils.username_of(cls.owner)}/{cls.doc.slug}"
		entry = f"{utils.playwright_root()}/playwright/index.mjs"
		args = [entry, utils.site_host(), str(utils.webserver_port()), viewer, sid]
		if os.environ.get("SKETCH_EVIDENCE"):
			args.append(os.environ["SKETCH_EVIDENCE"])
		run = utils.run_node(SCRIPT, *args)
		if run.returncode != 0:
			raise AssertionError(f"{SCRIPT} failed:\n{run.stdout[-4000:]}\n{run.stderr[-4000:]}")
		cls.answer = json.loads(run.stdout)
		# The browser's saves came through the web server: a fresh read sees them.
		frappe.db.rollback()

	def say(self, part=None) -> str:
		return json.dumps(self.answer if part is None else part, indent=1)[:4000]

	def assertOutlines(self, hover, label=None):
		"""The shell's hover outline is on the element's own box, within a pixel and a half, and named."""
		self.assertIsNotNone(hover["outline"], self.say(hover))
		for k in ("x", "y", "w", "h"):
			self.assertAlmostEqual(hover["outline"][k], hover["element"][k], delta=1.5, msg=self.say(hover))
		if label is not None:
			self.assertEqual(hover["outline"]["label"], label, self.say(hover))

	def tile_note(self) -> dict:
		return next(
			n for n in annotations.read(self.doc.name)["notes"] if n["note"] == "tile note on approve"
		)

	def test_the_pages_ran_without_errors(self):
		self.assertEqual(self.answer["errors"], [], self.say())

	def test_the_page_outlines_the_innermost_element_and_names_its_component(self):
		"""The reference the tiles must match: the Button's label, named after the card that wrote it."""
		self.assertOutlines(self.answer["page"]["approve"], "CompactCard · Button")

	def test_a_tile_outlines_the_same_element_the_page_does(self):
		tile = self.answer["tile"]
		self.assertOutlines(tile["approve"], "RoomyCard · Button")
		self.assertOutlines(tile["badge"], "RoomyCard · Badge")
		self.assertOutlines(tile["cell"], "RoomyCard")

	def test_a_zoomed_out_tile_outlines_the_element_where_it_is_drawn(self):
		zoomed = self.answer["zoomed"]
		self.assertLess(zoomed["zoom"], self.answer["tile"]["zoom"], self.say())
		self.assertOutlines(zoomed["cell"], "RoomyCard")

	def test_a_tile_of_a_dialog_names_the_option_that_draws_it(self):
		self.assertOutlines(self.answer["dialog"]["body"], "NewRecipe")

	def test_a_tile_note_keeps_the_component_and_its_tile(self):
		note = self.tile_note()
		self.assertEqual(note["component"], "RoomyCard", self.say(note))
		self.assertEqual(note["file"], "src/components/RoomyCard.vue", self.say(note))
		self.assertEqual(note["componentChain"][-2:], ["Home", "RoomyCard"], self.say(note))
		self.assertTrue(note["element"].startswith("span"), self.say(note))
		self.assertEqual(note["text"], "Approve", self.say(note))
		self.assertEqual(
			(note["tile"]["groupKey"], note["tile"]["option"]), ("card", "roomy"), self.say(note)
		)
		self.assertTrue(note["target"]["selector"], self.say(note))

	def test_the_agent_reads_the_component_of_a_tile_note(self):
		with set_user(self.owner):
			got = tools.do_get_annotations({"prototype": self.doc.slug}).structured
		note = next(n for n in got["notes"] if n["note"] == "tile note on approve")
		self.assertEqual(note["component"], "RoomyCard")
		self.assertEqual(note["where"], "Canvas · Home › Card › option Roomy")
		canvas = got["prompt"].split("## Canvas · Home › Card › option Roomy", 1)
		self.assertEqual(len(canvas), 2, got["prompt"])
		self.assertIn("RoomyCard (src/components/RoomyCard.vue)", canvas[1], got["prompt"])
		self.assertIn('Element: span "Approve"', canvas[1], got["prompt"])

	def test_a_tile_comment_keeps_the_component(self):
		anchor = json.loads(
			frappe.get_value(
				"Sketch Comment", {"prototype": self.doc.name, "text": "tile comment on badge"}, "anchor"
			)
		)
		self.assertEqual(anchor["component"], "RoomyCard", self.say(anchor))
		self.assertEqual(anchor["file"], "src/components/RoomyCard.vue", self.say(anchor))
		self.assertEqual(anchor["text"], "Open", self.say(anchor))
		self.assertEqual(anchor["tile"]["option"], "roomy", self.say(anchor))

	def test_after_a_reload_the_pin_is_on_the_element(self):
		pin, box = self.answer["reloaded"]["pin"], self.answer["reloaded"]["approve"]
		self.assertIsNotNone(pin, self.say())
		self.assertTrue(box["x"] - 1 <= pin["x"] <= box["x"] + box["w"] + 1, self.say())
		self.assertTrue(box["y"] - 1 <= pin["y"] <= box["y"] + box["h"] + 1, self.say())
