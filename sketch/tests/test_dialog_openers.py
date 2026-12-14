# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Which control opened a dialog, in a real browser: kept in every browser, and never mistaken for a twin's.

A note left in a dialog that a plain button opens keeps that button once focus goes back to it on close. Safari never
focuses a button it clicks, so the dialog had nothing to hand focus back to and the notes lost their way: no "2 notes"
pill on the button, both under "Not on screen now". The frame now focuses the control a person presses, as Chrome does,
so the same run passes in WebKit and in Chromium.

One component that writes two dialogs alike (a Delete and a Rename, each with a Cancel) used to show a note on Delete's
Cancel on Rename's: same tag, words, component and layer. Now an element inside something opened counts as the pin's
only when the control that opened it is the one the pin kept, and a look-alike found when the path misses must sit near
where the pin's element was last seen. Delete's Cancel, moved by a line above it on its second opening, keeps its pin.

A button that keeps focus in a field by preventing its press (a password's Show, an editor's Copy) keeps it there: the
frame focuses a pressed control only when the page let the press through, and never away from a field being typed in.
A note's pin that opens its dialog again does focus the control it presses, even from a field typed in earlier, so a
note left in the dialog it opened keeps that control too.

`dialog_pins.mjs` drives the page. Skips when node, Playwright, the web server or the built shell is absent, and the
WebKit case when Playwright's WebKit is not installed. A skip is not a pass.
"""

import json
import os
import unittest

import frappe
from frappe.sessions import delete_session
from frappe.tests import IntegrationTestCase

from sketch import annotations
from sketch.tests import utils
from sketch.tests.dialog_tree import tree, twins
from sketch.tests.test_viewer_api import open_session
from sketch.viewer import SHELL_HTML

SCRIPT = "dialog_pins.mjs"


def reason() -> str | None:
	"""Why no browser case can run here, or None."""
	why = utils.node_reason() or utils.webserver_reason()
	if not why and not os.path.isfile(frappe.get_app_path("sketch", *SHELL_HTML)):
		why = "the frontend is not built, so there is no shell page"
	return why


def run_phase(owner: str, sid: str, doc, phase: str, browser: str = "chromium", twin_path: str = "") -> dict:
	viewer = f"/u/{utils.username_of(owner)}/{doc.slug}"
	entry = f"{utils.playwright_root()}/playwright/index.mjs"
	args = [
		entry,
		utils.site_host(),
		str(utils.webserver_port()),
		sid,
		viewer,
		viewer,
		phase,
		browser,
		twin_path,
	]
	if os.environ.get("SKETCH_EVIDENCE"):
		args.append(os.environ["SKETCH_EVIDENCE"])
	run = utils.run_node(SCRIPT, *args)
	if run.returncode != 0:
		raise AssertionError(f"{SCRIPT} {phase} failed:\n{run.stdout[-4000:]}\n{run.stderr[-4000:]}")
	return json.loads(run.stdout)


class OpenerCase:
	"""Two notes left in a plain dialog opened by a real click, in `browser`."""

	browser = ""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if why := reason():
			raise unittest.SkipTest(why)

		cls.owner = utils.make_user(f"dlgop{cls.browser[:3]}", f"d2tdlgop{cls.browser[:3]}")
		cls.addClassCleanup(utils.drop_user, cls.owner)
		cls.doc = utils.make_prototype(cls.owner, f"d2t-dialog-opener-{cls.browser}", files=tree())
		cls.addClassCleanup(utils.drop_prototype, cls.doc.name)
		frappe.db.commit()

		sid, _ = open_session(cls.owner)
		cls.addClassCleanup(delete_session, sid)
		cls.answer = run_phase(cls.owner, sid, cls.doc, "opener", cls.browser)
		if "skip" in cls.answer:
			raise unittest.SkipTest(cls.answer["skip"])
		frappe.db.rollback()
		cls.notes = {n["note"]: n for n in annotations.read(cls.doc.name)["notes"]}

	def say(self, part=None) -> str:
		return json.dumps(self.answer if part is None else part, indent=1)[:4000]

	def test_each_note_keeps_the_button_that_opened_its_dialog(self):
		for words in ("first help", "second help"):
			n = self.notes[words]
			self.assertEqual(
				[(s["kind"], s.get("text")) for s in n.get("reveal", [])],
				[("press", "New project")],
				self.say(n),
			)

	def test_the_closed_dialogs_notes_are_one_pill_on_its_opener(self):
		marker = [{k: v for k, v in p.items() if k != "on"} for p in self.answer["marker"]]
		self.assertEqual(
			marker,
			[{"label": "2 notes", "faded": False, "pile": True, "corner": True, "coversLabel": False}],
			self.say(),
		)

	def test_no_note_is_listed_as_not_on_screen(self):
		self.assertNotIn("Not on screen now", self.answer["list"], self.say())

	def test_the_page_threw_nothing(self):
		self.assertEqual(self.answer["errors"], [], self.say())


class TestOpenerInChromium(OpenerCase, IntegrationTestCase):
	browser = "chromium"


class TestOpenerInWebKit(OpenerCase, IntegrationTestCase):
	browser = "webkit"


class TestTwinDialogs(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if why := reason():
			raise unittest.SkipTest(why)

		cls.owner = utils.make_user("dlgtwins", "d2tdlgtwins")
		cls.addClassCleanup(utils.drop_user, cls.owner)
		cls.doc = utils.make_prototype(cls.owner, "d2t-dialog-twins", files=twins())
		cls.addClassCleanup(utils.drop_prototype, cls.doc.name)
		frappe.db.commit()

		sid, _ = open_session(cls.owner)
		cls.addClassCleanup(delete_session, sid)
		cls.made = run_phase(cls.owner, sid, cls.doc, "twins-make")
		frappe.db.rollback()
		cls.notes = annotations.read(cls.doc.name)["notes"]
		twin_path = cls.notes[0]["selector"] if cls.notes else ""
		cls.answer = run_phase(cls.owner, sid, cls.doc, "twins", twin_path=twin_path)
		frappe.db.rollback()

	def say(self, part=None) -> str:
		return json.dumps({"made": self.made, **self.answer} if part is None else part, indent=1)[:4000]

	def test_the_note_keeps_the_delete_button_as_its_way(self):
		self.assertEqual(len(self.notes), 1, self.say(self.notes))
		n = self.notes[0]
		self.assertEqual(
			(n.get("layer"), [(s["kind"], s.get("text")) for s in n.get("reveal", [])]),
			(True, [("press", "Delete")]),
			self.say(n),
		)

	def test_no_pin_sits_on_the_rename_dialogs_cancel(self):
		self.assertEqual(self.answer["rename"], [], self.say())

	def test_the_pin_is_on_deletes_cancel_after_it_moved(self):
		"""Its saved path finds nothing there now: the pin found the look-alike near where it was."""
		before, after = self.made["cancel"], self.answer["cancel"]
		self.assertGreater(after["y"] - before["y"], 10, self.say())
		self.assertIsNone(self.answer["pathFinds"], self.say())
		self.assertEqual(
			[(p["label"], p["faded"], p["pile"], p["on"]) for p in self.answer["remove"]],
			[("Note 1: delete cancel", False, False, "Cancel")],
			self.say(),
		)

	def test_the_page_threw_nothing(self):
		self.assertEqual(self.made["errors"] + self.answer["errors"], [], self.say())


class FieldCase:
	"""Words typed into a field around a press of a button that keeps focus there, in `browser`."""

	browser = ""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if why := reason():
			raise unittest.SkipTest(why)

		cls.owner = utils.make_user(f"dlgfield{cls.browser[:3]}", f"d2tdlgfield{cls.browser[:3]}")
		cls.addClassCleanup(utils.drop_user, cls.owner)
		cls.doc = utils.make_prototype(cls.owner, f"d2t-dialog-field-{cls.browser}", files=twins())
		cls.addClassCleanup(utils.drop_prototype, cls.doc.name)
		frappe.db.commit()

		sid, _ = open_session(cls.owner)
		cls.addClassCleanup(delete_session, sid)
		cls.answer = run_phase(cls.owner, sid, cls.doc, "field", cls.browser)
		if "skip" in cls.answer:
			raise unittest.SkipTest(cls.answer["skip"])

	def test_a_press_that_keeps_focus_leaves_it_in_the_field(self):
		"""Show prevents its pointerdown, Copy its mousedown: the frame must not focus either."""
		self.assertEqual(
			self.answer["field"],
			{"value": "abcdef", "focused": "Password"},
			json.dumps(self.answer, indent=1),
		)

	def test_the_page_threw_nothing(self):
		self.assertEqual(self.answer["errors"], [], json.dumps(self.answer, indent=1))


class TypedCase:
	"""A dialog opened again by a note's pin while a field typed in earlier still holds focus, in `browser`."""

	browser = ""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if why := reason():
			raise unittest.SkipTest(why)

		cls.owner = utils.make_user(f"dlgtyped{cls.browser[:3]}", f"d2tdlgtyped{cls.browser[:3]}")
		cls.addClassCleanup(utils.drop_user, cls.owner)
		cls.doc = utils.make_prototype(cls.owner, f"d2t-dialog-typed-{cls.browser}", files=twins())
		cls.addClassCleanup(utils.drop_prototype, cls.doc.name)
		frappe.db.commit()

		sid, _ = open_session(cls.owner)
		cls.addClassCleanup(delete_session, sid)
		cls.answer = run_phase(cls.owner, sid, cls.doc, "typed", cls.browser)
		if "skip" in cls.answer:
			raise unittest.SkipTest(cls.answer["skip"])

	def say(self) -> str:
		return json.dumps(self.answer, indent=1)[:4000]

	def test_both_notes_are_one_pill_on_delete(self):
		"""The pin's press focuses Delete, so the dialog hands focus back to it and the second note keeps it too."""
		self.assertEqual(
			[(p["label"], p["pile"], p["on"]) for p in self.answer["marker"]],
			[("2 notes", True, "Delete")],
			self.say(),
		)

	def test_no_note_is_listed_as_not_on_screen(self):
		self.assertNotIn("Not on screen now", self.answer["list"], self.say())

	def test_the_page_threw_nothing(self):
		self.assertEqual(self.answer["errors"], [], self.say())


class TestRelabelledButton(IntegrationTestCase):
	"""A note on Follow: its pin goes while the button says Following, and comes back when it says Follow again."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if why := reason():
			raise unittest.SkipTest(why)

		cls.owner = utils.make_user("dlgfollow", "d2tdlgfollow")
		cls.addClassCleanup(utils.drop_user, cls.owner)
		cls.doc = utils.make_prototype(cls.owner, "d2t-dialog-follow", files=twins())
		cls.addClassCleanup(utils.drop_prototype, cls.doc.name)
		frappe.db.commit()

		sid, _ = open_session(cls.owner)
		cls.addClassCleanup(delete_session, sid)
		cls.made = run_phase(cls.owner, sid, cls.doc, "follow-make")
		frappe.db.rollback()
		cls.answer = run_phase(cls.owner, sid, cls.doc, "follow")

	def test_the_pin_comes_back_with_its_words(self):
		pin = [["Note 1: follow note", "Follow"]]
		self.assertEqual(self.answer["follow"], [pin, [], pin], json.dumps(self.answer, indent=1))

	def test_the_page_threw_nothing(self):
		self.assertEqual(self.made["errors"] + self.answer["errors"], [], json.dumps(self.answer, indent=1))


class TestFieldInChromium(FieldCase, IntegrationTestCase):
	browser = "chromium"


class TestFieldInWebKit(FieldCase, IntegrationTestCase):
	browser = "webkit"


class TestTypedInChromium(TypedCase, IntegrationTestCase):
	browser = "chromium"


class TestTypedInWebKit(TypedCase, IntegrationTestCase):
	browser = "webkit"
