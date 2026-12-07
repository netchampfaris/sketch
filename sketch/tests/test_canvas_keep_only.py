# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Keep only this on the canvas, in a real browser: the tile menu asks first, in the confirm Delete variant uses.

`canvas_keep_only.mjs` drives the owner's Viewer. The confirm counts the options that go ("the other option", "the
other 3 options") and the open comments on them, never on the kept one. Cancel, Escape and a click outside leave the
file alone; the red button saves once, shows it is saving and cannot be dismissed meanwhile; the toast offers Undo as
before. A failure says why. An invited editor is not offered it.

Screenshots go to `SKETCH_SHOTS` when it is set. Skips when node, Playwright, the web server or the built shell is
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
from sketch.tests import test_canvas_delete_variant as canvas
from sketch.tests import utils
from sketch.tests.test_viewer_api import open_session
from sketch.viewer import SHELL_HTML

SCRIPT = "canvas_keep_only.mjs"
HOME = canvas.TREE["src/pages/Home.vue"]
TWO = canvas.TREE["src/pages/Two.vue"]


class TestKeepOnlyOnTheCanvas(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()

		reason = utils.node_reason() or utils.webserver_reason()
		if not reason and not os.path.isfile(frappe.get_app_path("sketch", *SHELL_HTML)):
			reason = "the frontend is not built, so there is no shell page"
		if reason:
			raise unittest.SkipTest(reason)

		cls.owner = utils.make_user("cnvkeep", "d2tcnvkeep")
		cls.addClassCleanup(utils.drop_user, cls.owner)
		cls.editor = utils.make_user("cnvkeeped", "d2tcnvkeeped")
		cls.addClassCleanup(utils.drop_user, cls.editor)
		cls.doc = utils.make_prototype(cls.owner, "d2t-canvas-keep", files=canvas.TREE, is_public=True)
		cls.addClassCleanup(utils.drop_prototype, cls.doc.name)
		versions.record_created(cls.doc, "Created")
		with set_user(cls.owner):
			api.invite_editor(cls.doc.slug, utils.username_of(cls.editor))
		frappe.db.commit()

		owner_sid, csrf = open_session(cls.owner)
		cls.addClassCleanup(delete_session, owner_sid)
		editor_sid, _ = open_session(cls.editor)
		cls.addClassCleanup(delete_session, editor_sid)
		shots = os.environ.get("SKETCH_SHOTS") or tempfile.mkdtemp(prefix="sketch-keep-")
		os.makedirs(shots, exist_ok=True)

		run = utils.run_node(
			SCRIPT,
			f"{utils.playwright_root()}/playwright/index.mjs",
			utils.site_host(),
			str(utils.webserver_port()),
			f"/u/{utils.username_of(cls.owner)}/{cls.doc.slug}",
			cls.doc.slug,
			cls.doc.name,
			owner_sid,
			csrf,
			editor_sid,
			shots,
		)
		if run.returncode != 0:
			raise AssertionError(f"{SCRIPT} failed:\n{run.stdout[-4000:]}\n{run.stderr[-4000:]}")
		cls.answer = json.loads(run.stdout)
		with open(os.path.join(shots, "keep-answer.json"), "w") as out:
			json.dump(cls.answer, out, indent=1)
		if cls.answer.get("fatal"):
			raise AssertionError(f"{SCRIPT} stopped:\n{json.dumps(cls.answer, indent=1)[-6000:]}")

	def say(self) -> str:
		return json.dumps(self.answer, indent=1)[:6000]

	def test_the_menu_still_offers_keep_only_this(self):
		self.assertIn("Keep only this", self.answer["menu"], self.say())

	def test_the_confirm_counts_the_others_and_their_comments(self):
		self.assertEqual(self.answer["threadMade"], 200, self.say())
		d = self.answer["withComments"]
		self.assertEqual(d["title"], "Keep only “Totals”?", self.say())
		self.assertEqual(
			d["message"],
			"This removes the other 3 options from Spend summary. You can undo right after. "
			"1 comment on Bars will be marked resolved.",
			self.say(),
		)

	def test_comments_on_two_options_name_both_in_canvas_order(self):
		self.assertEqual(self.answer["moreMade"], [200, 200], self.say())
		self.assertEqual(
			self.answer["two"]["message"],
			"This removes the other 3 options from Spend summary. You can undo right after. "
			"3 comments on Bars and Timeline will be marked resolved.",
			self.say(),
		)

	def test_comments_on_three_or_more_options_say_the_removed_options(self):
		self.assertEqual(self.answer["longMade"], 200, self.say())
		self.assertEqual(
			self.answer["three"]["message"],
			"This removes the other 3 options from Spend summary. You can undo right after. "
			"4 comments on the removed options will be marked resolved.",
			self.say(),
		)

	def test_delete_names_a_long_option_and_still_wraps(self):
		d = self.answer["deleteLong"]
		self.assertEqual(
			d["message"],
			"This removes it from Spend summary. You can undo right after. "
			"1 comment on A very long option name that keeps going and going so the dialog title has to wrap "
			"will be marked resolved.",
			self.say(),
		)
		self.assertFalse(d["titleOverflows"] or d["dialogOverflows"] or d["messageOverflows"], self.say())

	def test_a_long_name_truncates_on_one_line_and_keeps_the_full_name(self):
		for case in ("keepLong", "phoneLong", "deleteLong"):
			d = self.answer[case]
			with self.subTest(case=case):
				self.assertEqual(d["titleLines"], 1, self.say())
				self.assertTrue(d["nameTruncated"], self.say())
				self.assertTrue(d["tailInside"], self.say())
				self.assertGreaterEqual(d["closeGap"], 12, "the title keeps 12px clear of the close button")
				self.assertFalse(d["titleOverflows"] or d["dialogOverflows"], self.say())
				self.assertEqual(d["accessibleName"], d["title"], self.say())
				self.assertIn("A very long option name that keeps going and going", d["title"], self.say())
		self.assertTrue(self.answer["keepLong"]["title"].startswith("Keep only “"), self.say())

	def test_a_short_name_reads_whole_at_phone_width(self):
		d = self.answer["phoneShort"]
		self.assertEqual(d["title"], "Keep only “Bars”?", self.say())
		self.assertEqual(d["accessibleName"], d["title"], self.say())
		self.assertEqual((d["titleLines"], d["nameTruncated"], d["tailInside"]), (1, False, True), self.say())

	def test_the_kept_options_own_comment_is_not_counted(self):
		d = self.answer["keepBars"]
		self.assertEqual(d["title"], "Keep only “Bars”?", self.say())
		self.assertEqual(
			d["message"],
			"This removes the other 3 options from Spend summary. You can undo right after.",
			self.say(),
		)

	def test_one_other_reads_the_other_option(self):
		self.assertEqual(
			self.answer["one"]["message"],
			"This removes the other option from Layout. You can undo right after.",
			self.say(),
		)

	def test_cancel_has_the_focus_and_the_buttons_are_28px(self):
		for d in (self.answer["withComments"], self.answer["keepBars"], self.answer["one"]):
			self.assertEqual(d["focused"], "Cancel", self.say())
			self.assertEqual([b["label"] for b in d["buttons"]], ["Cancel", "Keep only this"], self.say())
			self.assertTrue(all(b["h"] == 28 for b in d["buttons"]), self.say())

	def test_cancel_escape_and_a_click_outside_leave_the_file_alone(self):
		for case in ("escapeCancels", "outsideCancels", "cancelCancels"):
			self.assertTrue(self.answer[case], f"{case}\n{self.say()}")
		self.assertEqual(self.answer["untouched"], HOME, self.say())

	def test_the_delete_key_still_asks_to_delete(self):
		self.assertEqual(self.answer["keyAsks"], "Delete “Bars”?", self.say())

	def test_confirm_keeps_one_and_undo_brings_the_others_back(self):
		k = self.answer["keptMany"]
		self.assertIn("Kept Totals, removed 3 others", " ".join(k["toasts"]), self.say())
		self.assertIn("Undo", " ".join(k["toasts"]), self.say())
		self.assertEqual(k["captions"], ["Totals"], self.say())
		self.assertNotIn("#bars", k["source"], self.say())
		u = self.answer["undoneMany"]
		self.assertEqual(u["captions"], self.answer["captions"], self.say())
		self.assertEqual(u["source"], HOME, self.say())

	def test_it_shows_it_is_saving_and_saves_once(self):
		self.assertEqual(self.answer["loadingShown"], "true", self.say())
		self.assertEqual(self.answer["posts"], 1, "a second press while saving does nothing")
		self.assertTrue(self.answer["openWhileSaving"], "Escape does not close it while it saves")
		self.assertTrue(self.answer["openAfterOutside"], "a click outside does not close it while it saves")
		k = self.answer["keptOne"]
		self.assertIn("Kept Compact, removed 1 other", " ".join(k["toasts"]), self.say())
		self.assertNotIn("#roomy", k["source"], self.say())
		self.assertNotEqual(k["source"], TWO, self.say())

	def test_a_failure_says_why_and_keeps_everything(self):
		r = self.answer["refused"]
		self.assertIn("Couldn't keep only this. Spend summary is busy.", r["toasts"][0], self.say())
		self.assertTrue(r["closed"], self.say())
		self.assertEqual(r["source"], HOME, self.say())

	def test_an_editor_is_not_offered_it(self):
		self.assertIn("Open page", self.answer["editorMenu"], self.say())
		self.assertNotIn("Keep only this", self.answer["editorMenu"], self.say())
