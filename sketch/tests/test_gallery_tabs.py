# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""The gallery's tabs "All · Mine · Shared", in a real browser: which one the page opens on, and the address.

`gallery_tabs.mjs` loads My prototypes as three people. The page opens on Mine (no parameter); All is `?tab=all`,
Shared `?tab=shared`, and an old `?tab=mine` still selects Mine. A person with nothing of their own but something
shared opens on All instead, and never sees Mine's empty state on the way. The tabs show from the first prototype, so
a person with nothing shared still sees Shared, and `?tab=shared` opens its empty state. A pick goes into the address,
so a reload keeps it.

Screenshots go to `SKETCH_SHOTS` when it is set. Skips when node, Playwright, the web server or the built frontend is
absent. A skip is not a pass.
"""

import json
import os
import tempfile
import unittest

import frappe
from frappe.sessions import delete_session
from frappe.tests import IntegrationTestCase, set_user

from sketch import api, versions
from sketch.tests import utils
from sketch.tests.test_viewer_api import open_session
from sketch.viewer import SHELL_HTML

SCRIPT = "gallery_tabs.mjs"
TREE = {
	"src/App.vue": "<template>\n  <div class='p-8'>Hello</div>\n</template>\n",
	"src/router.ts": "export default []\n",
}
EMPTY_MINE = "No prototypes of your own yet"
EMPTY_SHARED = "No shared prototypes yet"


class TestGalleryTabs(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()

		reason = utils.node_reason() or utils.webserver_reason()
		if not reason and not os.path.isfile(frappe.get_app_path("sketch", *SHELL_HTML)):
			reason = "the frontend is not built"
		if reason:
			raise unittest.SkipTest(reason)

		cls.both = utils.make_user("tabboth", "d2ttabboth")
		cls.addClassCleanup(utils.drop_user, cls.both)
		cls.shared_only = utils.make_user("tabshared", "d2ttabshared")
		cls.addClassCleanup(utils.drop_user, cls.shared_only)
		cls.own_only = utils.make_user("tabown", "d2ttabown")
		cls.addClassCleanup(utils.drop_user, cls.own_only)

		# "both" owns one; "own-only" owns one and invites "both" and "shared-only" to it.
		mine = utils.make_prototype(cls.both, "d2t-tabs-mine", files=TREE, title="Both's own")
		cls.addClassCleanup(utils.drop_prototype, mine.name)
		theirs = utils.make_prototype(cls.own_only, "d2t-tabs-theirs", files=TREE, title="Shared one")
		cls.addClassCleanup(utils.drop_prototype, theirs.name)
		for doc in (mine, theirs):
			versions.record_created(doc, "Created")
		with set_user(cls.own_only):
			for user in (cls.both, cls.shared_only):
				api.invite_editor(theirs.slug, utils.username_of(user))
		frappe.db.commit()

		sids = []
		for user in (cls.both, cls.shared_only, cls.own_only):
			sid, _ = open_session(user)
			cls.addClassCleanup(delete_session, sid)
			sids.append(sid)
		shots = os.environ.get("SKETCH_SHOTS") or tempfile.mkdtemp(prefix="sketch-tabs-")
		os.makedirs(shots, exist_ok=True)

		run = utils.run_node(
			SCRIPT,
			utils.playwright_entry(utils.playwright_root()),
			utils.site_host(),
			str(utils.webserver_port()),
			*sids,
			shots,
		)
		if run.returncode != 0:
			raise AssertionError(f"{SCRIPT} failed:\n{run.stdout[-4000:]}\n{run.stderr[-4000:]}")
		cls.answer = json.loads(run.stdout)
		with open(os.path.join(shots, "tabs-answer.json"), "w") as out:
			json.dump(cls.answer, out, indent=1)
		if cls.answer.get("fatal"):
			raise AssertionError(f"{SCRIPT} stopped:\n{json.dumps(cls.answer, indent=1)[-6000:]}")

	def say(self) -> str:
		return json.dumps(self.answer, indent=1)[:6000]

	def test_no_parameter_opens_on_mine(self):
		d = self.answer["bothDefault"]
		self.assertEqual((d["search"], d["selected"], d["cards"]), ("", "Mine", 1), self.say())

	def test_the_tabs_keep_their_order_and_counts(self):
		self.assertEqual(self.answer["bothDefault"]["tabs"], ["All 2", "Mine 1", "Shared 1"], self.say())

	def test_tab_all_shows_all(self):
		d = self.answer["bothAll"]
		self.assertEqual((d["selected"], d["cards"]), ("All", 2), self.say())

	def test_an_old_tab_mine_link_still_shows_mine(self):
		d = self.answer["bothMine"]
		self.assertEqual((d["search"], d["selected"], d["cards"]), ("?tab=mine", "Mine", 1), self.say())

	def test_tab_shared_shows_shared(self):
		d = self.answer["bothShared"]
		self.assertEqual((d["selected"], d["cards"]), ("Shared", 1), self.say())

	def test_a_pick_goes_in_the_address_and_a_reload_keeps_it(self):
		kept = self.answer["bothReload"]
		self.assertEqual(kept["All"], {"search": "?tab=all", "after": "All"}, self.say())
		self.assertEqual(kept["Shared"], {"search": "?tab=shared", "after": "Shared"}, self.say())
		self.assertEqual(kept["Mine"], {"search": "", "after": "Mine"}, self.say())

	def test_nothing_of_your_own_opens_on_all_with_no_flash_of_mine(self):
		d = self.answer["sharedOnlyDefault"]
		self.assertEqual((d["search"], d["selected"], d["cards"], d["empty"]), ("", "All", 1, ""), self.say())
		self.assertFalse([s for s in d["seen"] if s.startswith("Mine") or EMPTY_MINE in s], self.say())

	def test_an_explicit_tab_mine_still_shows_the_empty_state(self):
		d = self.answer["sharedOnlyMine"]
		self.assertEqual((d["selected"], d["empty"], d["cards"]), ("Mine", EMPTY_MINE, 0), self.say())

	def test_picking_mine_there_is_written_out_and_kept(self):
		self.assertEqual(
			self.answer["sharedOnlyPickMine"], {"search": "?tab=mine", "after": "Mine"}, self.say()
		)
		self.assertEqual(self.answer["sharedOnlyPickAll"], {"search": ""}, self.say())

	def test_with_nothing_shared_the_tabs_still_show_and_open_on_mine(self):
		d = self.answer["ownOnlyDefault"]
		self.assertEqual(d["tabs"], ["All 1", "Mine 1", "Shared 0"], self.say())
		self.assertEqual(
			(d["search"], d["selected"], d["cards"], d["empty"]), ("", "Mine", 1, ""), self.say()
		)

	def test_tab_shared_with_nothing_shared_says_what_will_show_there(self):
		d = self.answer["ownOnlyStaleShared"]
		self.assertEqual((d["selected"], d["cards"], d["empty"]), ("Shared", 0, EMPTY_SHARED), self.say())

	def test_no_page_errors(self):
		self.assertEqual(self.answer["errors"], [], self.say())
