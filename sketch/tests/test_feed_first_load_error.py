# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""/feed when its first batch fails: an error empty state with Try again, in a real browser.

The failure is made in the browser (`feed_first_load_error.mjs` answers the
listing with a 500), so the server stays as it is. Three public Prototypes a
day ahead of everything else give Try again something to load.

Skips when node, Playwright, the web server or the built frontend is absent. A
skip is not a pass.
"""

import json
import os
import unittest
from datetime import timedelta

import frappe
from frappe.sessions import delete_session
from frappe.tests import IntegrationTestCase
from frappe.utils import now_datetime

from sketch.tests import utils
from sketch.tests.test_viewer_api import open_session

SCRIPT = "feed_first_load_error.mjs"
TREE = {"src/App.vue": "<template><h1>retry</h1></template>\n"}
SEARCH = "d2t retry 01"


class TestFeedFirstLoadError(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()

		reason = utils.node_reason() or utils.webserver_reason()
		if not reason and not os.path.isfile(frappe.get_app_path("sketch", "www", "sketch.html")):
			reason = "the frontend is not built, so there is no feed page"
		if reason:
			raise unittest.SkipTest(reason)

		cls.owner = utils.make_user("retry", "d2tretry")
		cls.addClassCleanup(utils.drop_user, cls.owner)
		ahead = now_datetime() + timedelta(days=2)
		for index in range(3):
			doc = utils.make_prototype(
				cls.owner,
				f"d2t-retry-{index:02d}",
				files=TREE,
				is_public=True,
				title=f"d2t retry {index:02d}",
			)
			frappe.db.set_value(
				"Sketch Prototype", doc.name, "tree_modified", ahead + timedelta(minutes=index)
			)
		frappe.db.commit()

		sid, _ = open_session(cls.owner)
		cls.addClassCleanup(delete_session, sid)
		entry = f"{utils.playwright_root()}/playwright/index.mjs"
		args = [entry, utils.site_host(), str(utils.webserver_port()), sid, SEARCH]
		if os.environ.get("SKETCH_FEED_SHOTS"):
			args.append(os.environ["SKETCH_FEED_SHOTS"])
		run = utils.run_node(SCRIPT, *args)
		if run.returncode != 0:
			raise AssertionError(f"{SCRIPT} failed:\n{run.stdout[-4000:]}\n{run.stderr[-4000:]}")
		cls.seen = json.loads(run.stdout)

	def say(self) -> str:
		return json.dumps(self.seen, indent=1)[:4000]

	def assert_error_state(self, seen: dict):
		self.assertTrue(seen["shown"], self.say())
		self.assertEqual(seen["line"], 1, self.say())
		self.assertEqual(seen["retry"], 1, self.say())
		self.assertEqual(seen["emptyCopy"], 0, self.say())
		self.assertEqual(seen["inlineRow"], 0, self.say())
		self.assertEqual(seen["cards"], 0, self.say())

	def assert_retry_loads(self, seen: dict):
		self.assertGreater(seen["placeholders"], 0, self.say())
		self.assertGreater(seen["cards"], 0, self.say())
		self.assertEqual(seen["errorAfter"], 0, self.say())
		self.assertTrue(seen["toolbarSteady"], self.say())

	def assert_box(self, seen: dict, padding: str):
		"""A dashed box where the grid starts: its edges, the thumbnail's radius, no fill."""
		box = seen["box"]
		self.assertEqual(box["borderStyle"], "dashed", self.say())
		self.assertEqual(box["borderWidth"], "1px", self.say())
		self.assertEqual(box["background"], "rgba(0, 0, 0, 0)", self.say())
		self.assertEqual(box["radius"], self.seen["thumbRadius"], self.say())
		self.assertEqual(box["paddingTop"], padding, self.say())
		self.assertEqual((box["left"], box["right"]), (0, 0), self.say())
		# The title and its line are one block; the button stands apart. Subtle, so it has a fill; 28px, never 32.
		self.assertEqual(
			(box["iconToTitle"], box["titleToLine"], box["lineToButton"]), (12, 4, 16), self.say()
		)
		self.assertEqual(box["buttonHeight"], 28, self.say())
		self.assertNotEqual(box["buttonFill"], "rgba(0, 0, 0, 0)", self.say())

	def test_a_signed_out_first_load_that_fails_says_so(self):
		self.assert_error_state(self.seen["guest"])
		self.assert_box(self.seen["guest"], "64px")
		# Signed out, the feed has no toolbar when it has cards either.
		self.assertEqual(self.seen["guest"]["toolbar"], 0, self.say())

	def test_signed_in_the_toolbar_stays_and_a_failed_people_list_disables_the_picker(self):
		self.assert_error_state(self.seen["member"])
		self.assert_box(self.seen["member"], "64px")
		self.assertEqual(self.seen["member"]["toolbar"], 1, self.say())
		self.assertTrue(self.seen["member"]["searchEnabled"], self.say())
		self.assertTrue(self.seen["memberPickerDisabled"], self.say())

	def test_try_again_brings_the_people_list_back(self):
		self.assert_retry_loads(self.seen["memberRetry"])
		self.assertFalse(self.seen["memberPickerAfter"], self.say())

	def test_try_again_shows_placeholders_then_cards(self):
		self.assert_retry_loads(self.seen["guestRetry"])

	def test_the_same_at_phone_width_signed_in(self):
		self.assert_error_state(self.seen["phone"])
		self.assert_box(self.seen["phone"], "48px")
		self.assertEqual(self.seen["phone"]["toolbar"], 1, self.say())
		self.assert_retry_loads(self.seen["phoneRetry"])
		self.assertFalse(self.seen["phoneOverflow"], self.say())

	def test_a_search_whose_first_batch_fails_shows_the_error_state(self):
		self.assert_error_state(self.seen["search"])
		self.assertEqual(self.seen["search"]["toolbar"], 1, self.say())
		self.assert_retry_loads(self.seen["searchRetry"])
		self.assertEqual(self.seen["searchCards"], [SEARCH], self.say())

	def test_no_page_errors(self):
		self.assertEqual(self.seen["errors"], [], self.say())
