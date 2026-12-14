# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""A pin saved before pins kept their layer still sits on its element, in a real browser.

Such a pin was named after the wrapper its element rendered inside (a Section), where a pin now is named after the
component that wrote it (the Cases page), and its words were read with the pointer on it, so they may hold words that
show only on hover. Requiring both to agree dropped every old pin on slot content inside a wrapper. Now an old pin's
path finds its element by itself; its words only choose between look-alikes when the path misses, or keep a path whose
element's words changed to where that element was (a path that now finds something else, far from there, still finds
nothing).

`old_pins.mjs` drives the page. Skips when node, Playwright, the web server or the built shell is absent. A skip is not
a pass.
"""

import json
import os
import unittest

import frappe
from frappe.sessions import delete_session
from frappe.tests import IntegrationTestCase

from sketch import annotations, comments
from sketch.tests import utils
from sketch.tests.test_note_names import TREE
from sketch.tests.test_viewer_api import open_session
from sketch.viewer import SHELL_HTML

SCRIPT = "old_pins.mjs"


def old_anchor(el: dict, text: str, component: str = "Section") -> dict:
	"""An anchor as the toolbar saved one then: no `layer`, named after the wrapper."""
	return {
		"route": "/",
		"viewport": "1280x800",
		"selector": el["selector"],
		"component": component,
		"componentChain": ["App", "Cases", component],
		"element": el["element"],
		"text": text,
		"offset": {"x": 0.2, "y": 0.5},
		"rect": el["rect"],
	}


class TestOldPins(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()

		reason = utils.node_reason() or utils.webserver_reason()
		if not reason and not os.path.isfile(frappe.get_app_path("sketch", *SHELL_HTML)):
			reason = "the frontend is not built, so there is no shell page"
		if reason:
			raise unittest.SkipTest(reason)

		cls.owner = utils.make_user("oldpins", "d2toldpins")
		cls.addClassCleanup(utils.drop_user, cls.owner)
		cls.doc = utils.make_prototype(cls.owner, "d2t-old-pins", files=TREE, is_public=True)
		cls.addClassCleanup(utils.drop_prototype, cls.doc.name)
		frappe.db.commit()

		sid, _ = open_session(cls.owner)
		cls.addClassCleanup(delete_session, sid)
		els = cls.run_phase(sid, "measure")["els"]
		heading = els["Cards"]

		owner = comments.Actor(utils.username_of(cls.owner), cls.owner, True)
		comments.add_thread(
			cls.doc.name, owner, old_anchor(els["Brand refresh"], "Brand refresh"), "old name"
		)
		# Read with the pointer on the card: a word only hover shows.
		comments.add_thread(
			cls.doc.name, owner, old_anchor(els["Quarterly plan"], "Quarterly plan Open"), "hover words"
		)
		# The path finds the heading, but these words were never its and the pin was made far from it.
		far = {**heading, "rect": {"x": 900, "y": 700, "w": 200, "h": 20}}
		comments.add_thread(cls.doc.name, owner, old_anchor(far, "Billing settings"), "far look-alike")
		note = {
			**old_anchor(els["Support macros"], "Support macros"),
			"id": "oldnote",
			"note": "old note",
			"createdAt": 1794857063006,
		}
		annotations.save(cls.doc.name, json.dumps({"notes": [note]}), annotations.epoch(cls.doc.name))
		frappe.db.commit()

		cls.answer = cls.run_phase(sid, "pins")
		frappe.db.rollback()

	@classmethod
	def run_phase(cls, sid: str, phase: str) -> dict:
		entry = f"{utils.playwright_root()}/playwright/index.mjs"
		viewer = f"/u/{utils.username_of(cls.owner)}/{cls.doc.slug}"
		args = [entry, utils.site_host(), str(utils.webserver_port()), sid, viewer, phase]
		if os.environ.get("SKETCH_EVIDENCE"):
			args.append(os.environ["SKETCH_EVIDENCE"])
		run = utils.run_node(SCRIPT, *args)
		if run.returncode != 0:
			raise AssertionError(f"{SCRIPT} {phase} failed:\n{run.stdout[-4000:]}\n{run.stderr[-4000:]}")
		return json.loads(run.stdout)

	def say(self) -> str:
		return json.dumps(self.answer, indent=1)[:4000]

	def pin(self, kind: str, words: str) -> dict | None:
		return next((p for p in self.answer[kind] if p["label"].endswith(f": {words}")), None)

	def test_an_old_comment_named_after_the_wrapper_sits_on_its_element(self):
		p = self.pin("comments", "old name")
		self.assertTrue(p and not p["faded"] and p["on"] == "Brand refresh", self.say())

	def test_an_old_comment_whose_words_changed_sits_on_its_element(self):
		p = self.pin("comments", "hover words")
		self.assertTrue(p and not p["faded"] and p["on"] == "Quarterly plan", self.say())

	def test_an_old_note_named_after_the_wrapper_sits_on_its_element(self):
		p = self.pin("notes", "old note")
		self.assertTrue(p and not p["faded"] and p["on"] == "Support macros", self.say())

	def test_a_path_that_finds_other_words_far_away_finds_nothing(self):
		self.assertIsNone(self.pin("comments", "far look-alike"), self.say())

	def test_the_page_threw_nothing(self):
		self.assertEqual(self.answer["errors"], [], self.say())
