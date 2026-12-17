# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""The canvas zooms and pans the way Figma does, and the toolbar shows its keys, in a real browser.

`canvas_zoom_keys.mjs` opens the owner's Viewer on a canvas of eight tiles and reports what each key and gesture did:
⌘ or Ctrl with = and −, Shift+0, Shift+2, Space and middle-button drag, the Z tool and its marquee, and typing in a field
of the live tile. With the focus in the frame and in the shell. It reports the toolbar too: the key on each tab, the one tip
after the 3rd mouse click, and the launcher, a pill until the toolbar was opened once and a faint square after.

Skips when node, Playwright, the web server or the built shell is absent. A skip is not a pass.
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

SCRIPT = "canvas_zoom_keys.mjs"

OPTIONS = ["alpha", "beta", "gamma", "delta", "eps", "zeta", "eta", "theta"]
CARDS = "".join(f"      <template #{o}><div class='rounded-5 border p-6'>Card {o} <input class='border p-1' /></div></template>\n" for o in OPTIONS)

TREE = {
	"src/App.vue": (
		"<script setup lang='ts'>\nimport { RouterView } from 'vue-router'\n</script>\n\n"
		"<template>\n  <div class='min-h-screen w-full bg-surface-base p-8 text-ink-gray-8'>\n"
		"    <RouterView />\n  </div>\n</template>\n"
	),
	"src/pages/Home.vue": (
		"<script setup>\nimport { Variants } from 'sketch:variants'\n</script>\n\n"
		"<template>\n  <div>\n    <h1 class='text-2xl font-semibold'>Home page</h1>\n"
		f"    <Variants name='Cards'>\n{CARDS}    </Variants>\n  </div>\n</template>\n"
	),
	"src/router.ts": (
		"import type { RouteRecordRaw } from 'vue-router'\nimport Home from './pages/Home.vue'\n\n"
		"const routes: RouteRecordRaw[] = [{ path: '/', name: 'Home', component: Home, meta: { title: 'Home' } }]\n\n"
		"export default routes\n"
	),
}


class TestCanvasZoomKeys(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()

		reason = utils.node_reason() or utils.webserver_reason()
		if not reason and not os.path.isfile(frappe.get_app_path("sketch", *SHELL_HTML)):
			reason = "the frontend is not built, so there is no shell page"
		if reason:
			raise unittest.SkipTest(reason)

		cls.owner = utils.make_user("cnvkeys", "d2tcnvkeys")
		cls.addClassCleanup(utils.drop_user, cls.owner)
		cls.doc = utils.make_prototype(cls.owner, "d2t-canvas-zoom-keys", files=TREE)
		cls.addClassCleanup(utils.drop_prototype, cls.doc.name)
		frappe.db.commit()

		sid, _ = open_session(cls.owner)
		cls.addClassCleanup(delete_session, sid)
		viewer = f"/u/{utils.username_of(cls.owner)}/{cls.doc.slug}"
		entry = f"{utils.playwright_root()}/playwright/index.mjs"
		run = utils.run_node(SCRIPT, entry, utils.site_host(), str(utils.webserver_port()), viewer, sid)
		if run.returncode != 0:
			raise AssertionError(f"{SCRIPT} failed:\n{run.stdout[-4000:]}\n{run.stderr[-4000:]}")
		cls.answer = json.loads(run.stdout)

	def say(self) -> str:
		return json.dumps(self.answer, indent=1)[:4000]

	def test_no_errors(self):
		self.assertEqual(self.answer["logs"], [], self.say())

	def test_cmd_or_ctrl_with_equals_and_minus_step_the_canvas_whoever_has_the_focus(self):
		a = self.answer
		self.assertGreater(a["frameIn"], a["fit"], self.say())
		self.assertEqual(a["frameOut"], a["fit"], self.say())
		self.assertGreater(a["shellIn"], a["fit"], self.say())

	def test_shift_0_is_100_percent(self):
		self.assertEqual(self.answer["frame100"], 100, self.say())
		self.assertEqual(self.answer["shell100"], 100, self.say())

	def test_zoom_to_selection_needs_a_live_tile_and_leaves_48px(self):
		a = self.answer
		self.assertEqual(a["selectionWithNoLive"], a["fit"], self.say())
		self.assertEqual(a["selectionLive"], 1, self.say())
		self.assertEqual(a["selection"]["left"], 48, self.say())
		self.assertEqual(a["selection"]["right"], 48, self.say())

	def test_space_drag_pans_over_a_tile_with_a_grab_cursor_and_opens_nothing(self):
		a = self.answer
		self.assertEqual(a["spaceCursor"], "grab", self.say())
		self.assertEqual(a["dragCursor"], "grabbing", self.say())
		self.assertEqual(a["spacePan"], [60, 40], self.say())
		self.assertEqual(a["spaceLive"], 0, self.say())

	def test_middle_button_drag_pans_over_a_tile(self):
		self.assertEqual(self.answer["middlePan"], [-30, -20], self.say())
		self.assertEqual(self.answer["middleLive"], 0, self.say())

	def test_the_z_tool_zooms_in_and_out_two_times_at_the_pointer_and_opens_nothing(self):
		a = self.answer
		self.assertEqual(a["zCursor"], "zoom-in", self.say())
		self.assertEqual(a["zAltCursor"], "zoom-out", self.say())
		self.assertIn(a["zIn"], (a["z0"] * 2, a["z0"] * 2 - 1, a["z0"] * 2 + 1), self.say())
		self.assertEqual(a["zOut"], a["z0"], self.say())
		self.assertEqual(a["zLive"], 0, self.say())

	def test_the_z_marquee_zooms_to_its_box_and_goes(self):
		a = self.answer
		self.assertEqual(a["marquee"], {"w": 300, "h": 120}, self.say())
		self.assertGreater(a["marqueeZoom"], a["z0"], self.say())
		self.assertTrue(a["marqueeGone"], self.say())

	def test_zooming_out_stops_at_the_floor(self):
		self.assertEqual(self.answer["floor"], self.answer["fit"], self.say())

	def test_space_z_plus_and_minus_type_in_a_field(self):
		self.assertEqual(self.answer["typed"], "a z+- b", self.say())
		self.assertEqual(self.answer["zoomWhileTyping"], self.answer["fit"], self.say())

	def test_the_tabs_show_their_keys(self):
		self.assertEqual(self.answer["chips"], ["N", "T", "C"], self.say())

	def test_the_third_mouse_click_on_a_tab_tips_its_key_once(self):
		self.assertEqual(self.answer["tipsSeen"], [0, 0, 1, 0], self.say())
		self.assertEqual(self.answer["tip"], ["Next time, press N to add a note"], self.say())

	def test_the_launcher_is_a_pill_until_the_toolbar_was_opened_then_a_faint_square(self):
		a = self.answer
		self.assertEqual(a["pill"], {"text": "Annotate N", "key": 1, "opacity": "1"}, self.say())
		self.assertEqual(a["square"]["text"], "", self.say())
		self.assertEqual(a["square"]["width"], 32, self.say())
		self.assertEqual(a["square"]["opacity"], "0.6", self.say())
