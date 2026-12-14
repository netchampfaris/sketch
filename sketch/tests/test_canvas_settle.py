# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""An offscreen render waits for its page to settle before its picture is taken.

Run in a real browser page with the shipped source (`canvas_settle.mjs` bundles `runtime/variants/settle.ts`; no server
is needed). A page with nothing pending is taken at once. One that is loading (a frappe-ui Skeleton, `aria-busy`), or has
a timeout of 1000ms or less or a fetch running that it started during the render, is taken once that is over, and never
later than 1000ms after the render started. What a render leaves running when it ends never touches the next render.

Skips when node, Playwright or esbuild (from a built Runtime's node_modules) is absent. A skip is not a pass.
"""

import json
import os
import unittest

from frappe.tests import IntegrationTestCase

from sketch.tests import test_canvas_tiles_hug, utils

SCRIPT = "canvas_settle.mjs"
CAP = 1000
# Well under a frame or two: what "at once" means here.
AT_ONCE = 50
# How late a timer or a frame may land on a busy machine.
SLACK = 150


class TestCanvasSettle(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		reason = utils.node_reason()
		inputs = test_canvas_tiles_hug.bundle_inputs()
		if reason is None and inputs is None:
			reason = (
				"esbuild is not installed under runtime/versions/*/node_modules; run runtime/build-all.sh"
			)

		if reason:
			raise unittest.SkipTest(reason)

		entry = os.path.join(utils.playwright_root(), "playwright", "index.mjs")
		run = utils.run_node(SCRIPT, entry, *inputs)
		if run.returncode:
			raise AssertionError(f"{SCRIPT} failed: {run.stderr[-1500:]}")

		cls.answer = json.loads(run.stdout.strip().splitlines()[-1])

	def test_the_page_ran_without_errors(self):
		self.assertEqual(self.answer["errors"], [])

	def test_a_page_with_nothing_pending_settles_at_once(self):
		self.assertLess(self.answer["idle"], AT_ONCE)

	def test_a_loading_page_settles_once_its_content_is_in(self):
		for case in ("skeleton", "ariaBusy"):
			result = self.answer[case]
			self.assertTrue(result["content"], case)
			self.assertGreaterEqual(result["ms"], 450, case)
			self.assertLess(result["ms"], 450 + SLACK, case)

	def test_a_fetch_holds_the_page_until_it_finishes(self):
		result = self.answer["fetch"]
		self.assertTrue(result["done"])
		self.assertGreaterEqual(result["ms"], 300)
		self.assertLess(result["ms"], 300 + SLACK)

	def test_a_timeout_that_keeps_rearming_stops_at_the_cap(self):
		self.assertGreaterEqual(self.answer["rearming"], CAP - AT_ONCE)
		self.assertLess(self.answer["rearming"], CAP + SLACK)

	def test_a_timeout_longer_than_the_cap_is_not_waited_for(self):
		self.assertLess(self.answer["long"], AT_ONCE)

	def test_what_a_render_leaves_running_never_touches_the_next(self):
		result = self.answer["isolation"]
		self.assertLess(result["first"], AT_ONCE, "the next render starts with nothing pending")
		self.assertEqual(
			result["late"], {"fetched": True, "fired": True}, "the first render's work did finish meanwhile"
		)
		self.assertLess(result["afterLate"], AT_ONCE, "its late finish does not make the next render wait")
		self.assertGreaterEqual(result["held"], 200, "a stale stop does not end the next render's counting")
		self.assertLess(result["held"], 200 + SLACK)
