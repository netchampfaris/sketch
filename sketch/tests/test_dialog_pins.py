# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""A pin left inside a dialog never sits on a wrong element once the dialog closes, in a real browser.

The page's "New project" dialog opens by plain state (frappe-ui 1.1.0's Dialog has no trigger). Before this, a note
made in it was found again by a short selector, unique only while the dialog was open: once it closed, its pin sat
faded on whatever the selector's prefixes found (a sidebar link, a card), or solid on another element its whole
selector now matched (a row on the Shared tab). Now a pin's element must agree in tag, words, component and layer;
with none, the note is listed under "Not on screen now". A note made in the dialog keeps the button pressed to open it,
once focus went back to that button on close: with the dialog closed its notes sit on that button as one "N notes"
marker, and a click on it opens the dialog with each pin on its own element. While the dialog is open, only the pins
of what is in it show: a note, a comment or a marker whose element sits behind it waits, and comes back to the same
spot once it closes; the notes list still lists every note.

`dialog_pins.mjs` drives the page and reports each pin and the element under it. Skips when node, Playwright, the web
server or the built shell is absent. A skip is not a pass.
"""

import json
import os
import unittest

import frappe
from frappe.sessions import delete_session
from frappe.tests import IntegrationTestCase

from sketch import annotations, comments
from sketch.tests import utils
from sketch.tests.dialog_tree import tree
from sketch.tests.test_viewer_api import open_session
from sketch.viewer import SHELL_HTML

SCRIPT = "dialog_pins.mjs"
HELP = "Pick how you want to start. You can change it later."
#: Notes in the wired dialog for the scale run: one made in the browser, the rest copies of it.
MANY = 250


def old_note(id: str, selector: str, element: str, text: str, words: str, **more) -> dict:
	"""A note as one was saved in the dialog before pins kept their layer: a selector unique only while it was open."""
	return {
		"id": id,
		"route": "/",
		"viewport": "1280x800",
		"selector": selector,
		"component": "Projects",
		"componentChain": ["App", "Projects"],
		"element": element,
		"text": text,
		"offset": {"x": 0.05, "y": 0.5},
		"rect": {"x": 430, "y": 300, "w": 400, "h": 20},
		"note": words,
		"createdAt": 1794857063006,
		**more,
	}


#: The four notes of the owner's own case, as saved then, and one that knows it was in a layer but not its way.
OLD = [
	old_note(
		"oldhelp",
		'div[data-position="center"] > div > div > div > div > div > div:nth-of-type(2) > p',
		"p.text-base.text-ink-gray-6",
		HELP,
		"old help",
	),
	# This selector finds the "Brand refresh" row on the Shared tab.
	old_note(
		"oldoption", "li:nth-of-type(2) > button", "button.w-full.rounded", "From a template", "old option"
	),
	old_note(
		"oldhint",
		"div:nth-of-type(4) > p",
		"p.text-sm.text-ink-gray-5",
		"Projects are private until you share them.",
		"old hint",
	),
	old_note("oldheading", "h3", "h3.text-xl.font-semibold", "New project", "old heading"),
	old_note("layered", "div:nth-of-type(2) > p", "p.text-base.text-ink-gray-6", HELP, "layered", layer=True),
]


class TestDialogPins(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()

		reason = utils.node_reason() or utils.webserver_reason()
		if not reason and not os.path.isfile(frappe.get_app_path("sketch", *SHELL_HTML)):
			reason = "the frontend is not built, so there is no shell page"
		if reason:
			raise unittest.SkipTest(reason)

		cls.owner = utils.make_user("dlgpins", "d2tdlgpins")
		cls.addClassCleanup(utils.drop_user, cls.owner)
		cls.plain = utils.make_prototype(cls.owner, "d2t-dialog-pins", files=tree(), is_public=True)
		cls.addClassCleanup(utils.drop_prototype, cls.plain.name)
		cls.wired = utils.make_prototype(
			cls.owner, "d2t-dialog-pins-wired", files=tree(wired=True), is_public=True
		)
		cls.addClassCleanup(utils.drop_prototype, cls.wired.name)
		cls.behind = utils.make_prototype(
			cls.owner, "d2t-dialog-pins-behind", files=tree(filters=True), is_public=True
		)
		cls.addClassCleanup(utils.drop_prototype, cls.behind.name)
		annotations.save(cls.plain.name, json.dumps({"notes": OLD}), annotations.epoch(cls.plain.name))
		frappe.db.commit()

		sid, _ = open_session(cls.owner)
		cls.addClassCleanup(delete_session, sid)
		cls.answer = cls.run_phase(sid, "make")
		frappe.db.rollback()

		# The wired dialog's one note, copied until it holds MANY.
		cls.wired_notes = annotations.read(cls.wired.name)["notes"]
		made = next((n for n in cls.wired_notes if n["note"] == "wired help"), None)
		if made:
			copies = [made] + [{**made, "id": f"copy{i}", "note": f"copy {i}"} for i in range(MANY - 1)]
			annotations.save(cls.wired.name, json.dumps({"notes": copies}), annotations.epoch(cls.wired.name))
			frappe.db.commit()
			cls.answer |= cls.run_phase(sid, "scale")
			frappe.db.rollback()

		# Notes on a card, in the shut Filters section and in the dialog, then a comment on the card and one in the
		# dialog, each where the note of the same words sits.
		errors = cls.run_phase(sid, "behind-make", cls.behind)["errors"]
		frappe.db.rollback()
		made = {n["note"]: n for n in annotations.read(cls.behind.name)["notes"]}
		cls.behind_notes = sorted(made)
		owner = comments.Actor(utils.username_of(cls.owner), cls.owner, True)
		for note, words in (("card note", "on the card"), ("dialog note", "in the dialog")):
			if note in made:
				comments.add_thread(cls.behind.name, owner, made[note], words)
		frappe.db.commit()
		cls.behind_answer = cls.run_phase(sid, "behind", cls.behind)
		cls.behind_answer["errors"] += errors
		frappe.db.rollback()

	@classmethod
	def run_phase(cls, sid: str, phase: str, page=None) -> dict:
		"""`page` stands in for the plain Prototype."""
		viewer = lambda doc: f"/u/{utils.username_of(cls.owner)}/{doc.slug}"  # noqa: E731
		entry = f"{utils.playwright_root()}/playwright/index.mjs"
		args = [
			entry,
			utils.site_host(),
			str(utils.webserver_port()),
			sid,
			viewer(page or cls.plain),
			viewer(cls.wired),
			phase,
			"chromium",
		]
		if os.environ.get("SKETCH_EVIDENCE"):
			args.append(os.environ["SKETCH_EVIDENCE"])
		run = utils.run_node(SCRIPT, *args)
		if run.returncode != 0:
			raise AssertionError(f"{SCRIPT} {phase} failed:\n{run.stdout[-4000:]}\n{run.stderr[-4000:]}")
		return json.loads(run.stdout)

	def say(self, part=None) -> str:
		return json.dumps(self.answer if part is None else part, indent=1)[:4000]

	def test_no_pin_is_left_on_the_page_when_the_dialog_is_closed(self):
		"""Old notes without a way to their element have no pin: not on a sidebar link, not on a card."""
		self.assertEqual(self.answer["closed"], [], self.say())

	def test_no_pin_lands_on_a_look_alike_on_another_tab(self):
		"""`li:nth-of-type(2) > button` finds "Brand refresh" on the Shared tab: its words do not agree."""
		self.assertEqual(self.answer["shared"], [], self.say())
		self.assertEqual([p["pile"] for p in self.answer["markerShared"]], [True], self.say())

	def test_old_notes_sit_on_their_own_elements_with_the_dialog_open(self):
		on = {p["label"]: p for p in self.answer["open"]}
		for words, text in (
			("old help", HELP),
			("old option", "From a template"),
			("old hint", "Projects are private"),
			("old heading", "New project"),
		):
			pin = on.get(f"Note {[n['note'] for n in OLD].index(words) + 1}: {words}")
			self.assertTrue(pin and not pin["faded"] and (pin["on"] or "").startswith(text), self.say(on))

	def test_notes_with_no_way_are_listed_as_not_on_screen(self):
		"""No group heading of "On this page" with none on it; each row its number, what it was on (the component, the
		element's words and kind), its words, and the layer when known."""
		self.assertEqual(
			self.answer["list"],
			"Not on screen now · 5"
			" | 1 | Projects · “Pick how you want to start. You can chan…” | old help"
			" | 2 | Projects · “From a template” button | old option"
			" | 3 | Projects · “Projects are private until you share the…” | old hint"
			" | 4 | Projects · “New project” heading | old heading"
			" | 5 | Projects · “Pick how you want to start. You can chan…” | layered · in a dialog"
			" | Saved | Clear all",
		)
		self.assertTrue(
			self.answer["markerList"].startswith(
				"On this page · 2 | 6 | Projects | new help | 7 | Projects | new option | Not on screen now · 5"
			),
			self.say(),
		)

	def test_a_row_not_on_screen_does_nothing_when_clicked(self):
		"""It is not a button: no pointer, no hover colour, and a click leaves the list open and the dialog shut."""
		self.assertEqual(
			self.answer["goneRow"],
			{"cursor": "auto", "role": None, "listOpen": True, "dialog": 0},
			self.say(),
		)

	def test_a_note_made_in_the_dialog_keeps_the_button_that_opened_it(self):
		notes = {n["note"]: n for n in annotations.read(self.plain.name)["notes"]}
		for words in ("new help", "new option"):
			n = notes[words]
			self.assertIs(n.get("layer"), True, self.say(n))
			self.assertEqual(
				[(s["kind"], s.get("text")) for s in n.get("reveal", [])],
				[("press", "New project")],
				self.say(n),
			)
		self.assertNotIn("layer", notes["old help"])

	def test_the_closed_dialogs_notes_are_one_marker_on_its_opener(self):
		marker = [{k: v for k, v in p.items() if k != "on"} for p in self.answer["marker"]]
		self.assertEqual(
			marker,
			[{"label": "2 notes", "faded": False, "pile": True, "corner": True, "coversLabel": False}],
			self.say(),
		)

	def test_a_click_on_the_marker_opens_the_dialog_with_each_pin_on_its_element(self):
		opened = self.answer["markerOpened"]
		self.assertEqual(opened["dialog"], 1, self.say(opened))
		on = {p["label"]: p for p in opened["pins"]}
		for label, text in (("Note 6: new help", HELP), ("Note 7: new option", "Import from a file")):
			self.assertTrue(
				on.get(label) and not on[label]["faded"] and on[label]["on"].startswith(text),
				self.say(opened),
			)
		self.assertFalse(any(p["pile"] for p in opened["pins"]), self.say(opened))

	def test_a_wired_dialog_with_one_note_shows_that_pin_faded_on_its_trigger(self):
		wired = [{k: v for k, v in p.items() if k != "on"} for p in self.answer["wired"]]
		self.assertEqual(
			wired,
			[
				{
					"label": "Note 1: wired help",
					"faded": True,
					"pile": False,
					"corner": True,
					"coversLabel": False,
				}
			],
			self.say(),
		)

	def test_many_notes_are_one_marker_that_opens_them_all(self):
		self.assertIn("scale", self.answer, self.say(self.wired_notes))
		scale = [{k: v for k, v in p.items() if k != "on"} for p in self.answer["scale"]]
		self.assertEqual(
			scale,
			[{"label": f"{MANY} notes", "faded": False, "pile": True, "corner": True, "coversLabel": False}],
			self.say(),
		)
		self.assertEqual(self.answer["scaleOpened"], {"dialog": 1, "pins": MANY, "solid": MANY}, self.say())

	def test_a_click_in_the_page_with_the_list_open_only_closes_it(self):
		"""No box opens and no note is added; the next click opens a box as usual."""
		o = self.answer["outside"]
		self.assertTrue(o["listOpen"]["list"], self.say(o))
		self.assertEqual(
			{k: o["afterList"][k] for k in ("list", "box", "count")},
			{"list": False, "box": False, "count": o["before"]["count"]},
			self.say(o),
		)
		self.assertEqual((o["nextClick"]["box"], o["nextClick"]["text"]), (True, ""), self.say(o))

	def test_a_click_outside_a_box_only_closes_it(self):
		"""An empty new box and a pin's box each go on a click elsewhere in the page: no new box, no note added, and
		the page's own button under the click is not pressed (the chosen option keeps its look)."""
		o = self.answer["outside"]
		for step in ("afterEmpty", "afterPinBox"):
			self.assertEqual(
				(o[step]["box"], o[step]["count"], o[step]["dialog"], o[step]["kind"]),
				(False, o["before"]["count"], 1, o["before"]["kind"]),
				self.say(o),
			)
		self.assertEqual((o["pinBox"]["box"], o["pinBox"]["text"]), (True, "old heading"), self.say(o))

	def test_a_click_on_another_pin_opens_its_box_at_once(self):
		o = self.answer["outside"]
		self.assertEqual((o["otherPin"]["box"], o["otherPin"]["text"]), (True, "old option"), self.say(o))

	def test_a_new_note_with_words_stays_open_on_a_click_outside(self):
		o = self.answer["outside"]
		self.assertEqual(
			(o["withWords"]["box"], o["withWords"]["text"], o["withWords"]["count"]),
			(True, "unsaved words", o["before"]["count"]),
			self.say(o),
		)

	def test_with_the_dialog_open_only_its_note_pin_shows(self):
		"""The card's pin and the Filters marker are behind the dialog: they wait. The dialog's own note shows, solid."""
		b = self.behind_answer
		self.assertEqual(self.behind_notes, ["card note", "dialog note", "filter a", "filter b"], self.say(b))
		self.assertEqual(
			sorted(b["closed"]), ["2 notes", "Note 1: card note", "Note 4: dialog note"], self.say(b)
		)
		self.assertEqual(
			{k: v["faded"] for k, v in b["open"].items()}, {"Note 4: dialog note": False}, self.say(b)
		)

	def test_with_the_dialog_open_only_its_comment_pin_shows(self):
		b = self.behind_answer
		self.assertEqual(len(b["commentsClosed"]), 2, self.say(b))
		self.assertEqual(
			[(k.endswith("in the dialog"), v["faded"]) for k, v in b["commentsOpen"].items()],
			[(True, False)],
			self.say(b),
		)

	def test_pins_come_back_to_the_same_spots_when_the_dialog_closes(self):
		b = self.behind_answer
		self.assertEqual(b["again"], b["closed"], self.say(b))
		self.assertEqual(b["commentsAgain"], b["commentsClosed"], self.say(b))

	def test_the_list_still_lists_every_note_with_the_dialog_open(self):
		for words in self.behind_notes:
			self.assertIn(words, self.behind_answer["listOpen"], self.say(self.behind_answer))

	def test_escape_closes_the_dialog_after_the_toolbar_is_closed(self):
		"""A note left in the dialog, then X on the toolbar: the focus is back in the page, so Escape closes it."""
		self.assertEqual(self.behind_answer["escapeAfterClose"], 0, self.say(self.behind_answer))

	def test_a_marker_turns_gray_once_its_notes_are_sent(self):
		b = self.behind_answer
		self.assertEqual(
			(b["pilesBefore"], b["pilesSent"]), (["violet", "violet"], ["gray", "gray"]), self.say(b)
		)

	def test_the_page_threw_nothing(self):
		self.assertEqual(self.answer["errors"] + self.behind_answer["errors"], [], self.say())
