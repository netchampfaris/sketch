# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""/feed?owner=<username> with a feed that loads in batches, in a real browser.

One owner with thirty public Prototypes, so their whole set is more than one
batch, and one with two. `feed_owner.mjs` opens the address, scrolls, picks and
clears an owner, and reads what the page drew. The people list and the header's
count are the server's totals, not the cards loaded, and the first batch is read
once even though the address needs the people list first.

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

SCRIPT = "feed_owner.mjs"
MANY = 30
FEW = 2
TREE = {"src/App.vue": "<template><h1>owned</h1></template>\n"}


class TestFeedOwner(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()

		reason = utils.node_reason() or utils.webserver_reason()
		if not reason and not os.path.isfile(frappe.get_app_path("sketch", "www", "sketch.html")):
			reason = "the frontend is not built, so there is no feed page"
		if reason:
			raise unittest.SkipTest(reason)

		cls.many = utils.make_user("ownmany", "d2townmany")
		cls.few = utils.make_user("ownfew", "d2townfew")
		cls.addClassCleanup(utils.drop_user, cls.many)
		cls.addClassCleanup(utils.drop_user, cls.few)
		ahead = now_datetime() + timedelta(days=2)
		for who, count, label in ((cls.many, MANY, "many"), (cls.few, FEW, "few")):
			for index in range(count):
				doc = utils.make_prototype(
					who, f"d2t-own-{label}-{index:02d}", files=TREE, is_public=True, title=f"d2t own {label} {index:02d}"
				)
				stamp = ahead + timedelta(minutes=index + (0 if label == "many" else 100))
				frappe.db.set_value("Sketch Prototype", doc.name, "tree_modified", stamp)
		frappe.db.commit()

		sid, _ = open_session(cls.many)
		cls.addClassCleanup(delete_session, sid)
		entry = f"{utils.playwright_root()}/playwright/index.mjs"
		run = utils.run_node(SCRIPT, entry, utils.site_host(), str(utils.webserver_port()), sid, "d2townmany", "d2townfew")
		if run.returncode != 0:
			raise AssertionError(f"{SCRIPT} failed:\n{run.stdout[-4000:]}\n{run.stderr[-4000:]}")
		cls.seen = json.loads(run.stdout)

	def say(self) -> str:
		return json.dumps(self.seen, indent=1)[:4000]

	def test_a_signed_out_visitor_with_an_owner_gets_the_picker_and_their_whole_set(self):
		guest = self.seen["guest"]
		self.assertEqual(guest["toolbar"], 1, self.say())
		self.assertEqual(guest["header"], ["Sketch Test ownmany", "30 public prototypes"], self.say())
		self.assertEqual(guest["first"], 24, self.say())
		self.assertEqual(guest["end"], MANY, self.say())
		self.assertEqual(guest["unique"], MANY, self.say())
		self.assertEqual(guest["onlyThatOwner"], True, self.say())

	def test_the_first_batch_is_read_once(self):
		self.assertEqual(self.seen["guest"]["firstReads"], 1, self.say())

	def test_an_owner_with_a_few_has_one_short_batch_and_asks_for_nothing_more(self):
		few = self.seen["few"]
		self.assertEqual(few["cards"], FEW, self.say())
		self.assertEqual(few["header"], ["Sketch Test ownfew", "2 public prototypes"], self.say())
		self.assertEqual(few["reads"], 1, self.say())

	def test_an_owner_nobody_has_is_ignored(self):
		unknown = self.seen["unknown"]
		self.assertEqual(unknown["first"], 24, self.say())
		self.assertEqual(unknown["header"], 0, self.say())
		self.assertEqual(unknown["toolbar"], 0, self.say())

	def test_a_search_with_an_owner_asks_the_server_for_both(self):
		self.assertEqual(self.seen["member"]["searchAndOwner"], ["d2t own many 07"], self.say())

	def test_picking_an_owner_writes_the_address_and_everyone_takes_it_out(self):
		member = self.seen["member"]
		self.assertEqual(member["pickedUrl"], "/feed?owner=d2townmany", self.say())
		self.assertEqual(member["pickedEnd"], MANY, self.say())
		self.assertEqual(member["clearedUrl"], "/feed", self.say())
		self.assertEqual(member["clearedFirst"], 24, self.say())

	def test_the_phone_width_has_no_side_scroll(self):
		self.assertFalse(self.seen["phoneOverflow"], self.say())

	def test_no_page_errors(self):
		self.assertEqual(self.seen["errors"], [], self.say())
