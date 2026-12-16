# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""/feed loads its next batch as the reader scrolls, in a real browser.

Sixty public Prototypes, three batches, whose stamp is a day ahead, so they lead Newest
whatever else the shared test site holds. Popular, the default tab, puts anything liked
above them, so the checks count cards and never read their order. `feed_scroll.mjs` opens /feed signed
in, scrolls, holds one batch to see its placeholders, fails one to see the
retry row, and searches for a card that was never on screen.

`SKETCH_FEED_SHOTS` names a folder for the screenshots it takes on the way.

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

SCRIPT = "feed_scroll.mjs"
COUNT = 60
TREE = {"src/App.vue": "<template><h1>scrolled</h1></template>\n"}


class TestFeedLoadsOnScroll(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()

		reason = utils.node_reason() or utils.webserver_reason()
		if not reason and not os.path.isfile(frappe.get_app_path("sketch", "www", "sketch.html")):
			reason = "the frontend is not built, so there is no feed page"
		if reason:
			raise unittest.SkipTest(reason)

		cls.owner = utils.make_user("scroll", "d2tscroll")
		cls.addClassCleanup(utils.drop_user, cls.owner)
		ahead = now_datetime() + timedelta(days=1)
		for index in range(COUNT):
			doc = utils.make_prototype(
				cls.owner,
				f"d2t-scroll-{index:02d}",
				files=TREE,
				is_public=True,
				title=f"d2t scroll {index:02d}",
			)
			stamp = ahead + timedelta(minutes=index)
			frappe.db.set_value("Sketch Prototype", doc.name, "tree_modified", stamp)
		frappe.db.commit()

		sid, _ = open_session(cls.owner)
		cls.addClassCleanup(delete_session, sid)
		entry = f"{utils.playwright_root()}/playwright/index.mjs"
		args = [entry, utils.site_host(), str(utils.webserver_port()), sid, "d2t scroll 00"]
		if os.environ.get("SKETCH_FEED_SHOTS"):
			args.append(os.environ["SKETCH_FEED_SHOTS"])
		run = utils.run_node(SCRIPT, *args)
		if run.returncode != 0:
			raise AssertionError(f"{SCRIPT} failed:\n{run.stdout[-4000:]}\n{run.stderr[-4000:]}")
		cls.seen = json.loads(run.stdout)

	def say(self) -> str:
		return json.dumps(self.seen, indent=1)[:4000]

	def test_the_first_paint_is_one_batch(self):
		self.assertEqual(self.seen["first"], 24, self.say())
		self.assertEqual(self.seen["firstReads"], 1, self.say())

	def test_a_signed_out_visitor_gets_the_same_first_batch(self):
		self.assertEqual(self.seen["guestFirst"], 24, self.say())
		self.assertEqual(self.seen["guestToolbar"], 0, self.say())

	def test_scrolling_shows_placeholders_then_the_next_batch(self):
		self.assertGreater(self.seen["placeholdersWhileLoading"], 0, self.say())
		self.assertGreater(self.seen["second"], 24, self.say())
		self.assertEqual(self.seen["placeholdersAfter"], 0, self.say())

	def test_a_failed_batch_keeps_the_cards_and_offers_a_retry(self):
		self.assertTrue(self.seen["failedShown"], self.say())
		self.assertEqual(self.seen["tryAgain"], 1, self.say())
		self.assertEqual(self.seen["cardsAfterFailure"], self.seen["second"], self.say())
		self.assertFalse(self.seen["failedAfterRetry"], self.say())
		self.assertGreater(self.seen["cardsAfterRetry"], self.seen["second"], self.say())

	def test_the_end_of_the_list_asks_for_nothing_more(self):
		self.assertEqual(self.seen["readsAfterEnd"], 0, self.say())
		self.assertEqual(self.seen["endPlaceholders"], 0, self.say())
		self.assertEqual(self.seen["uniqueCards"], self.seen["endCards"], self.say())

	def test_search_asks_the_server(self):
		self.assertTrue(self.seen["searchUsedServer"], self.say())
		self.assertEqual(self.seen["searchCards"], ["d2t scroll 00"], self.say())

	def test_a_search_with_no_match_says_so_and_keeps_the_search(self):
		self.assertEqual(self.seen["noResults"], 1, self.say())
		self.assertEqual(self.seen["noResultsToolbar"], 1, self.say())

	def test_nothing_public_shows_the_empty_state(self):
		self.assertEqual(self.seen["firstUse"], 1, self.say())
		self.assertEqual(self.seen["firstUsePlaceholders"], 0, self.say())

	def test_the_phone_width_has_no_side_scroll(self):
		self.assertFalse(self.seen["phoneOverflow"], self.say())

	def test_no_page_errors(self):
		self.assertEqual(self.seen["errors"], [], self.say())
