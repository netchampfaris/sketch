# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""With a tool on, Escape puts the tool down before the page's dialog hears it, in a real browser.

A designer works on a Prototype whose dialog is open, with Note, Comment or Tweak on, and presses Escape to put the
tool down and click through the dialog. Before this the dialog closed first and only the next Escape put the tool
down. Now, while a tool is on, the frame holds Escape back from the page and the shell takes it: our box closes, then
the tool goes off. Only with no tool on does the dialog get Escape; with the dialog gone, the next one closes the
toolbar. The same with the focus in the shell or in the frame.

`escape_tool_first.mjs` drives it and reports the lit tool and the dialog after each press.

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

SCRIPT = "escape_tool_first.mjs"
LABELS = {"note": "Note", "comment": "Comment", "tweak": "Tweak"}

TREE = {
	"src/App.vue": (
		"<script setup lang='ts'>\nimport { RouterView } from 'vue-router'\n</script>\n\n"
		"<template>\n  <div class='min-h-screen w-full bg-surface-base p-8 text-ink-gray-8'>\n"
		"    <RouterView />\n  </div>\n</template>\n"
	),
	"src/pages/Home.vue": (
		"<script setup>\nimport { ref } from 'vue'\nimport { Button, Dialog } from 'frappe-ui'\n"
		"const open = ref(false)\n</script>\n\n"
		"<template>\n  <div class='max-w-xl space-y-4'>\n"
		"    <h1 class='text-2xl font-semibold'>Courses</h1>\n"
		"    <Button label='Open dialog' @click='open = true' />\n"
		"    <Dialog v-model:open='open' title='Edit course'>\n"
		"      <div class='flex flex-col gap-3'><p class='text-base'>Course details</p>"
		"<Button label='Keep' /></div>\n"
		"    </Dialog>\n  </div>\n</template>\n"
	),
	"src/router.ts": (
		"import type { RouteRecordRaw } from 'vue-router'\n"
		"import Home from './pages/Home.vue'\n\n"
		"const routes: RouteRecordRaw[] = [{ path: '/', name: 'Home', component: Home, meta: { title: 'Home' } }]\n\n"
		"export default routes\n"
	),
}


class TestEscapePutsTheToolDownFirst(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()

		reason = utils.node_reason() or utils.webserver_reason()
		if not reason and not os.path.isfile(frappe.get_app_path("sketch", *SHELL_HTML)):
			reason = "the frontend is not built, so there is no shell page"
		if reason:
			raise unittest.SkipTest(reason)

		cls.owner = utils.make_user("esctool", "d2tesctool")
		cls.addClassCleanup(utils.drop_user, cls.owner)
		cls.doc = utils.make_prototype(cls.owner, "d2t-escape-tool", files=TREE, is_public=True)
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

	def say(self, part=None) -> str:
		return json.dumps(self.answer if part is None else part, indent=1)[:4000]

	def test_escape_puts_the_tool_down_and_the_dialog_stays(self):
		for kind, label in LABELS.items():
			for where in ("shell", "frame"):
				run = self.answer["runs"][f"{kind}:{where}"]
				self.assertEqual(run["focus"], where, self.say(run | {"run": f"{kind}:{where}"}))
				self.assertEqual(
					run["log"],
					[
						{"tool": label, "dialog": True, "bar": True},
						{"tool": "", "dialog": True, "bar": True},
						{"tool": "", "dialog": False, "bar": True},
						{"tool": "", "dialog": False, "bar": False},
					],
					self.say(run | {"run": f"{kind}:{where}"}),
				)

	def test_an_open_box_closes_before_the_tool_and_the_dialog(self):
		self.assertEqual(
			self.answer["runs"]["note:box"]["log"],
			[
				{"tool": "Note", "dialog": True, "bar": True, "box": True},
				{"tool": "Note", "dialog": True, "bar": True, "box": False},
				{"tool": "", "dialog": True, "bar": True, "box": False},
				{"tool": "", "dialog": False, "bar": True, "box": False},
				{"tool": "", "dialog": False, "bar": False, "box": False},
			],
			self.say(),
		)

	def test_the_page_threw_nothing(self):
		self.assertEqual(self.answer["errors"], [], self.say())
