# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""A script Sketch did not write can't fail a Prototype, and the Prototype's own errors still do.

A proxy in front of Sketch can add a script to the frame's document. Cloudflare's bot check appends one before
</body> that reads a hidden frame's document. The frame is sandboxed into an opaque origin, so the read throws a
SecurityError, and boot.js counted it: a healthy Prototype showed "This prototype did not link" and asked the owner
to send an error to their agent that neither of them can fix.

`frame_foreign_scripts.mjs` opens the signed frame document `check` opens, adds that script the way the proxy does,
keeps the renderer's headers so the sandbox holds, and prints what the Runtime reported. The cases:

- healthy, injected: the SecurityError really fires, and the Prototype still renders with status ok.
- healthy, as served: the control. Without the script the same tree is ok, so the first case proves the fix.
- broken, injected: a bad import in the Prototype's own router still shows "This prototype did not link", with that
  error and no other.
- throws, injected: a throw in the Prototype's own timer still counts.
- the probe: made-up errors and rejections, one per rule, so each rule is pinned on its own.

Skips when node, Playwright, the web server or a built Runtime is absent. A skip is not a pass.
`SKETCH_EVIDENCE_DIR`, when set, is where the runs leave their screenshots.
"""

import json
import os
import unittest

from frappe.tests import IntegrationTestCase

from sketch.tests import utils

SCRIPT = "frame_foreign_scripts.mjs"
SECURITY_ERROR = "Blocked a frame with origin"

APP = (
	"<script setup lang='ts'>\nimport { RouterView } from 'vue-router'\n</script>\n\n"
	"<template>\n  <div class='p-8 text-ink-gray-8'><RouterView /></div>\n</template>\n"
)
HOME = "<template>\n  <h1 class='text-2xl font-semibold'>Healthy page</h1>\n</template>\n"
ROUTER = (
	"import Home from './pages/Home.vue'\n\nexport default [{ path: '/', name: 'Home', component: Home }]\n"
)
HEALTHY = {"src/App.vue": APP, "src/pages/Home.vue": HOME, "src/router.ts": ROUTER}
BROKEN = {**HEALTHY, "src/router.ts": ROUTER.replace("./pages/Home.vue", "./pages/Missing.vue")}
THROWS = {
	**HEALTHY,
	"src/pages/Home.vue": (
		"<script setup>\nsetTimeout(() => { null.ownTimer() }, 0)\n</script>\n\n"
		"<template>\n  <h1>Throws later</h1>\n</template>\n"
	),
}


class TestFrameForeignScripts(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()

		reason = utils.node_reason() or utils.webserver_reason()
		if reason:
			raise unittest.SkipTest(reason)

		cls.user = utils.make_user("foreign", "d2tforeign")
		cls.addClassCleanup(utils.drop_user, cls.user)
		cases = []
		for name, files, inject, probe in (
			("healthy", HEALTHY, True, True),
			("control", HEALTHY, False, False),
			("broken", BROKEN, True, False),
			("throws", THROWS, True, False),
		):
			doc = utils.make_prototype(cls.user, f"d2t-foreign-{name}", files=files)
			url = utils.signed_viewer_url(doc)
			cases.append(
				{"name": name, "path": url[len(utils.base_url()) :], "inject": inject, "probe": probe}
			)

		entry = f"{utils.playwright_root()}/playwright/index.mjs"
		args = [entry, utils.site_host(), str(utils.webserver_port()), json.dumps(cases)]
		if os.environ.get("SKETCH_EVIDENCE_DIR"):
			args.append(os.environ["SKETCH_EVIDENCE_DIR"])
		run = utils.run_node(SCRIPT, *args)
		if run.returncode != 0:
			raise AssertionError(f"{SCRIPT} failed:\n{run.stdout[-4000:]}\n{run.stderr[-4000:]}")

		cls.answers = json.loads(run.stdout)

	def case(self, name: str) -> dict:
		answer = self.answers.get(name)
		self.assertIsNotNone(answer, f"{SCRIPT} reported no case named {name}")
		self.assertNotIn("harnessError", answer, f"{name}: {answer.get('harnessError')}")
		self.assertEqual(
			answer["origin"], "null", f"{name}: the frame must be sandboxed: {answer.get('csp')}"
		)
		return answer

	def messages(self, answer: dict) -> list[str]:
		return [str(e.get("message")) for e in answer["errors"]]

	def test_the_injected_script_really_throws(self):
		"""Without the SecurityError on the page, the other cases prove nothing."""
		answer = self.case("healthy")
		self.assertTrue(answer["injectedLine"], "the script was not injected")
		self.assertTrue(
			any(SECURITY_ERROR in e for e in answer["pageErrors"]),
			f"the injected script did not throw: {answer['pageErrors']}",
		)

	def test_a_healthy_prototype_renders_beside_it(self):
		answer = self.case("healthy")
		self.assertEqual(answer["status"], "ok", json.dumps(answer)[:800])
		self.assertEqual(answer["errors"], [])
		self.assertIsNone(answer["heading"])
		self.assertIn("Healthy page", answer["app"])

	def test_the_same_tree_is_ok_without_it(self):
		answer = self.case("control")
		self.assertEqual(answer["status"], "ok", json.dumps(answer)[:800])
		self.assertIn("Healthy page", answer["app"])

	def test_the_prototypes_own_link_error_still_fails(self):
		"""The screen and the error are the same as without the script, and the script's error is not on it."""
		answer = self.case("broken")
		self.assertEqual(answer["status"], "link-failed", json.dumps(answer)[:800])
		self.assertEqual(answer["heading"], "This prototype did not link")
		messages = self.messages(answer)
		self.assertEqual(len(messages), 1, messages)
		self.assertIn('Cannot resolve "./pages/Missing.vue"', messages[0])

	def test_the_prototypes_own_throw_still_counts(self):
		answer = self.case("throws")
		self.assertEqual(answer["status"], "errors", json.dumps(answer)[:800])
		messages = self.messages(answer)
		self.assertEqual(len(messages), 1, messages)
		self.assertIn("ownTimer", messages[0])
		self.assertEqual(answer["errors"][0]["file"], "src/pages/Home.vue")

	def test_each_rule(self):
		for row in self.case("healthy")["probe"]:
			with self.subTest(row["name"]):
				self.assertEqual(row["got"], row["want"], f"{row['name']}: counted={row['got']}")
