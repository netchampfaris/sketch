# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Each Demo pill row carries an icon that says what it is: a person, a Variants set, or another state.

`useDemoState` takes `{ kind: 'role' | 'state' }`; left out, a person's name ("Role", "View as", "Persona", "User") is
a role and anything else a state (`runtime/variants/state.ts` kindOf). The frame sends it in the model, and
`runtime/shell/DemoPill.vue` draws `lucide-user-round`, `lucide-layers` or `lucide-toggle-right` before the title.

`demo_pill_icons.mjs` drives the Viewer in a real browser, light, dark and at phone width. Skips when node, Playwright,
the web server or the built shell is absent. A skip is not a pass. Set SKETCH_SHOTS to a folder to keep screenshots.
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

SCRIPT = "demo_pill_icons.mjs"
LONG = "Which onboarding checklist the new hire sees first"

TREE = {
	"src/App.vue": (
		"<script setup lang='ts'>\nimport { RouterView } from 'vue-router'\nimport { useDemoState } from 'sketch:variants'\n"
		"const role = useDemoState('Role', ['Admin', 'Member', 'Guest'])\n</script>\n\n"
		"<template>\n  <main class='min-h-screen bg-surface-base p-8 text-ink-gray-8'><p>Role {{ role }}</p><RouterView /></main>\n</template>\n"
	),
	"src/pages/Home.vue": (
		"<script setup>\nimport { Variants, useDemoState } from 'sketch:variants'\n"
		"const approver = useDemoState('Approver', ['Manager', 'HR'], { kind: 'role' })\n"
		"const plan = useDemoState('Plan', ['Free', 'Pro', 'Enterprise'])\n"
		"const notRole = useDemoState('User', ['Some', 'None'], { kind: 'state' })\n"
		f"const long = useDemoState('{LONG}', ['Empty', 'Half done', 'All done'])\n"
		"</script>\n\n"
		"<template>\n  <h1 class='text-2xl font-semibold'>Home</h1>\n"
		"  <p>{{ approver }} {{ plan }} {{ notRole }} {{ long }}</p>\n"
		"  <Variants name='Home layout'>\n"
		"    <template #grid><div class='rounded border p-4'>Grid</div></template>\n"
		"    <template #list><div class='rounded border p-4'>List</div></template>\n"
		"  </Variants>\n</template>\n"
	),
	"src/router.ts": (
		"import type { RouteRecordRaw } from 'vue-router'\nimport Home from './pages/Home.vue'\n\n"
		"const routes: RouteRecordRaw[] = [{ path: '/', component: Home }]\n\nexport default routes\n"
	),
}

EXPECTED = [
	("Role", "lucide-user-round"),
	("Approver", "lucide-user-round"),
	("Plan", "lucide-toggle-right"),
	("User", "lucide-toggle-right"),
	(LONG, "lucide-toggle-right"),
	("Home layout", "lucide-layers"),
]


class TestDemoPillIcons(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()

		reason = utils.node_reason() or utils.webserver_reason()
		if not reason and not os.path.isfile(frappe.get_app_path("sketch", *SHELL_HTML)):
			reason = "the frontend is not built, so there is no shell page"
		if reason:
			raise unittest.SkipTest(reason)

		cls.owner = utils.make_user("pillicon", "d2tpillicon")
		cls.addClassCleanup(utils.drop_user, cls.owner)
		cls.doc = utils.make_prototype(cls.owner, "d2t-demo-pill-icons", files=TREE)
		cls.addClassCleanup(utils.drop_prototype, cls.doc.name)
		frappe.db.commit()

		sid, _ = open_session(cls.owner)
		cls.addClassCleanup(delete_session, sid)
		viewer = f"/u/{utils.username_of(cls.owner)}/{cls.doc.slug}"
		entry = f"{utils.playwright_root()}/playwright/index.mjs"
		args = [entry, utils.site_host(), str(utils.webserver_port()), viewer, sid]
		if os.environ.get("SKETCH_SHOTS"):
			args.append(os.environ["SKETCH_SHOTS"])
		run = utils.run_node(SCRIPT, *args)
		if run.returncode != 0:
			raise AssertionError(f"{SCRIPT} failed:\n{run.stdout[-4000:]}\n{run.stderr[-4000:]}")
		cls.answer = json.loads(run.stdout)

	def say(self) -> str:
		return json.dumps(self.answer, indent=1)[:6000]

	def test_each_row_has_the_icon_of_its_kind(self):
		for look in ("light", "dark", "phone"):
			got = [(r["title"], r["icon"]) for r in self.answer[look]]
			self.assertEqual(got, EXPECTED, f"{look}\n{self.say()}")

	def test_the_icon_is_16px_and_drawn(self):
		for look in ("light", "dark", "phone"):
			for r in self.answer[look]:
				self.assertEqual((r["iconBox"]["w"], r["iconBox"]["h"]), (16, 16), f"{look} {r['title']}\n{self.say()}")
				self.assertIn("url(", r["mask"], f"{look} {r['title']}")

	def test_the_icon_is_in_the_labels_ink(self):
		# lucide icons are masks painted in currentColor: the label's muted ink, in both themes.
		for look in ("light", "dark"):
			for r in self.answer[look]:
				self.assertEqual(r["color"], r["labelColor"], f"{look} {r['title']}")
		self.assertNotEqual(self.answer["light"][0]["color"], self.answer["dark"][0]["color"])

	def test_the_icon_sits_on_the_titles_first_line(self):
		for look in ("light", "dark", "phone"):
			for r in self.answer[look]:
				i, t = r["iconBox"], r["titleBox"]
				first_line_mid = t["y"] + r["lineHeight"] / 2
				self.assertLess(abs(i["y"] + i["h"] / 2 - first_line_mid), 1.5, f"{look} {r['title']}\n{self.say()}")
				self.assertLessEqual(i["x"] + i["w"], t["x"], f"{look} {r['title']}")

	def test_a_long_title_wraps_on_a_phone_and_the_icon_keeps_its_size(self):
		long = next(r for r in self.answer["phone"] if r["title"] == LONG)
		self.assertGreater(long["titleBox"]["h"], long["lineHeight"] * 1.5, self.say())
		self.assertEqual(long["iconBox"]["w"], 16)

	def test_no_errors(self):
		self.assertEqual(self.answer["errors"], [], self.say())
