# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""A review's findings on the live page, in a real browser: each a box around its area, never a pin.

The agent pins six findings with add_notes: one spanning three cards (a list of selectors), one by its words alone, one
inside the Invite dialog (closed when the page loads; the agent says the Invite button shows it), one under the Pro
Demo state, one whose words three Edit buttons say, and one in a component the page does not show. The owner opens the
Viewer: the notes list opens on its own in that order; the cards' box takes in all three, plus 4px; the dialog's box
sits on the Invite button until its row is clicked, which opens the dialog and moves the box onto the real button; the
Demo state's row says which state, and clicking it switches the page there and draws its box; the Edit finding's box
goes around the cards it could not tell apart ("Around here"); the last says Not placed and has no box. A hovered row
deepens its box. Where each landed is saved on the note, and get_annotations reads it back. A second review sent while
the page is open replaces the first and opens the list again; a reload does not.

`review_pins.mjs` drives the page. Skips when node, Playwright, the web server or the built shell is absent. A skip is
not a pass. With SKETCH_EVIDENCE set to a folder, it saves screenshots at desktop and phone width, light and dark.
"""

import json
import os
import unittest

import frappe
from frappe.sessions import delete_session
from frappe.tests import IntegrationTestCase

from sketch import comments
from sketch.mcp import tools
from sketch.sketch.doctype.sketch_token import sketch_token
from sketch.tests import utils
from sketch.tests.test_viewer_api import open_session
from sketch.viewer import SHELL_HTML

SCRIPT = "review_pins.mjs"

TEAM = """<script setup lang="ts">
import { ref } from 'vue'
import { Button, Dialog } from 'frappe-ui'
import { useDemoState } from 'sketch:variants'

const open = ref(false)
const plan = useDemoState('Plan', ['Free', 'Pro'])
const people = [
  { id: 'asha', name: 'Asha Rao' },
  { id: 'ben', name: 'Ben Ortiz' },
  { id: 'chen', name: 'Chen Wei' },
]
</script>

<template>
  <div class="p-8">
    <h1 id="team-title" class="text-2xl font-semibold text-ink-gray-9">Team members</h1>
    <p class="mt-2 text-base text-ink-gray-6">Everyone who can open this workspace.</p>
    <p v-if="plan === 'Pro'" class="mt-2 text-base text-ink-gray-7">Seats: 12 of 20 used</p>
    <div class="mt-6 flex gap-2">
      <Button variant="solid" label="Invite teammates" @click="open = true" />
      <Button label="Export list" />
    </div>
    <div class="mt-6 grid max-w-2xl grid-cols-3 gap-3">
      <div v-for="p in people" :id="`card-${p.id}`" :key="p.id" class="rounded-lg border border-outline-gray-2 bg-surface-white p-4">
        <p class="text-base font-medium text-ink-gray-8">{{ p.name }}</p>
        <Button class="mt-3" label="Edit" />
      </div>
    </div>

    <Dialog v-model="open">
      <div>
        <h3 class="text-xl font-semibold text-ink-gray-9">Add people</h3>
        <p class="mt-1 text-base text-ink-gray-6">They get an email with a link.</p>
        <div class="mt-6 flex justify-end gap-2">
          <Button label="Cancel" @click="open = false" />
          <Button variant="solid" label="Send invites" @click="open = false" />
        </div>
      </div>
    </Dialog>
  </div>
</template>
"""
BILLING = """<template>
  <div class="p-8"><a class="billing-back" href="#/">Back</a></div>
</template>
"""
APP = (
	"<script setup lang='ts'>\nimport { RouterView } from 'vue-router'\n</script>\n\n"
	"<template>\n  <div class='min-h-screen w-full bg-surface-base text-ink-gray-8'>\n"
	"    <RouterView />\n  </div>\n</template>\n"
)
ROUTER = (
	"import type { RouteRecordRaw } from 'vue-router'\nimport Team from './pages/Team.vue'\n\n"
	"const routes: RouteRecordRaw[] = [{ path: '/', name: 'Team', component: Team, meta: { title: 'Team' } }]\n\n"
	"export default routes\n"
)
FILES = {
	"src/App.vue": APP,
	"src/pages/Team.vue": TEAM,
	"src/components/Billing.vue": BILLING,
	"src/router.ts": ROUTER,
}


def finding(title: str, fix: str, file: str = "src/pages/Team.vue", **find) -> dict:
	return {"route": "/", "file": file, "title": title, "fix": fix, **find}


CARDS = "Cards repeat the same layout"
EXPORT = "Export list competes with Invite"
SEND = "Send invites gives no count"
SEATS = "Seats usage has no bar"
EDIT = "Each Edit looks the same"
BACK = "Billing has no way back"
REVIEW = [
	finding(
		CARDS, "Show each person's role on their card", selector=["#card-asha", "#card-ben", "#card-chen"]
	),
	finding(EXPORT, "Make Export list a ghost button", text="Export list"),
	finding(
		SEND,
		"Say how many invites will go out",
		text="Send invites",
		reveal={"click": {"text": "Invite teammates"}, "dialog": "Add people"},
	),
	finding(
		SEATS,
		"Draw seats used as a bar",
		text="Seats: 12 of 20 used",
		reveal={"demo_state": {"name": "Plan", "value": "Pro"}},
	),
	finding(EDIT, "Name the person in each Edit button", text="Edit"),
	finding(
		BACK,
		"Add a Back link to the header",
		file="src/components/Billing.vue",
		selector=".billing-back-link",
	),
]


THREAD_ANCHOR = {
	"route": "/",
	"viewport": "1280x800",
	"selector": "#team-title",
	"component": "Team",
	"componentChain": ["App", "Team"],
	"element": "h1",
	"text": "Team members",
	"offset": {"x": 0.9, "y": 0.5},
	"rect": {"x": 32, "y": 32, "w": 300, "h": 32},
}


class TestReviewPins(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		reason = utils.node_reason() or utils.webserver_reason()
		if not reason and not os.path.isfile(frappe.get_app_path("sketch", *SHELL_HTML)):
			reason = "the frontend is not built, so there is no shell page"
		if reason:
			raise unittest.SkipTest(reason)

		cls.owner = utils.make_user("revpins", "d2trevpins")
		cls.addClassCleanup(utils.drop_user, cls.owner)
		cls.doc = utils.make_prototype(cls.owner, "d2t-review-pins", files=FILES)
		cls.addClassCleanup(utils.drop_prototype, cls.doc.name)
		frappe.set_user(cls.owner)
		reply = tools.call_tool("add_notes", {"prototype": cls.doc.slug, "notes": REVIEW})
		frappe.set_user("Administrator")
		assert not reply["isError"], reply
		# A thread from somebody else, unread by the owner, on the page's title.
		cls.reader = utils.make_user("revpinsrd", "d2trevpinsrd")
		cls.addClassCleanup(utils.drop_user, cls.reader)
		cls.thread = comments.add_thread(
			cls.doc.name,
			comments.Actor(utils.username_of(cls.reader), cls.reader, False),
			THREAD_ANCHOR,
			"Is this the right title?",
		)
		token = sketch_token.get_or_create(cls.owner)
		frappe.db.commit()

		sid, _ = open_session(cls.owner)
		cls.addClassCleanup(delete_session, sid)
		args = [
			f"{utils.playwright_root()}/playwright/index.mjs",
			utils.site_host(),
			str(utils.webserver_port()),
			sid,
			f"/u/{utils.username_of(cls.owner)}/{cls.doc.slug}",
			token,
		]
		if os.environ.get("SKETCH_EVIDENCE"):
			args.append(os.environ["SKETCH_EVIDENCE"])
		# The review the evidence run pins again before each screenshot.
		os.environ["REVIEW_NOTES"] = json.dumps({"prototype": cls.doc.slug, "notes": REVIEW})
		try:
			run = utils.run_node(SCRIPT, *args)
		finally:
			os.environ.pop("REVIEW_NOTES", None)
		if run.returncode != 0:
			raise AssertionError(f"{SCRIPT} failed:\n{run.stdout[-4000:]}\n{run.stderr[-4000:]}")
		cls.answer = json.loads(run.stdout)
		frappe.db.rollback()

	def say(self) -> str:
		return json.dumps(self.answer, indent=1)[:8000]

	def box(self, n: int) -> dict:
		return self.answer["boxes"].get(f"Review finding {n}") or {}

	def test_no_page_errors(self):
		self.assertEqual(self.answer["errors"], [], self.say())

	def test_the_list_opens_on_its_own_with_the_findings_in_order(self):
		self.assertTrue(self.answer["autoOpened"], self.say())
		self.assertEqual(
			self.answer["rows"],
			[
				f"1 | {CARDS} | Fix: Show each person's role on their card",
				f"2 | {EXPORT} | Fix: Make Export list a ghost button",
				f"3 | {SEND} | Fix: Say how many invites will go out | Inside “Add people” dialog",
				f"4 | {SEATS} | Fix: Draw seats used as a bar | When Plan is “Pro”",
				f"5 | {EDIT} | Fix: Name the person in each Edit button | Around here",
				f"6 | {BACK} | Fix: Add a Back link to the header | Not placed",
			],
			self.say(),
		)

	def test_findings_are_boxes_and_never_pins(self):
		self.assertEqual(self.answer["pins"], 0, self.say())
		self.assertEqual(
			sorted(self.answer["boxes"]),
			["Review finding 1", "Review finding 2", "Review finding 3", "Review finding 5"],
			self.say(),
		)

	def test_a_box_spans_every_element_its_selectors_find_plus_4px(self):
		b, cards = self.box(1), self.answer["cards"]
		self.assertEqual(b.get("kind"), "exact", self.say())
		for k in ("x", "y"):
			self.assertAlmostEqual(b[k], cards[k] - 4, delta=1.5, msg=self.say())
		for k in ("w", "h"):
			self.assertAlmostEqual(b[k], cards[k] + 8, delta=1.5, msg=self.say())
		self.assertTrue({"card-asha", "card-ben", "card-chen"} <= set(b["inside"]), self.say())

	def test_words_alone_box_their_element(self):
		self.assertEqual(
			(self.box(2).get("kind"), self.box(2).get("inside")), ("exact", ["Export list"]), self.say()
		)

	def test_words_said_three_times_box_the_container_around_them(self):
		b = self.box(5)
		self.assertEqual(b.get("kind"), "around", self.say())
		self.assertTrue({"card-asha", "card-ben", "card-chen"} <= set(b["inside"]), self.say())

	def test_a_hovered_row_deepens_its_box(self):
		self.assertTrue(self.answer["hovered"], self.say())

	def test_the_dialogs_box_sits_on_its_button_then_on_the_real_element(self):
		before, after = self.answer["beforeDialog"] or {}, self.answer["inDialog"] or {}
		self.assertEqual(
			(before.get("kind"), before.get("inside")), ("trigger", ["Invite teammates"]), self.say()
		)
		self.assertEqual((after.get("kind"), after.get("inside")), ("exact", ["Send invites"]), self.say())

	def test_the_demo_states_row_switches_the_page_and_draws_its_box(self):
		b = self.answer["inState"] or {}
		self.assertEqual((b.get("kind"), b.get("inside")), ("exact", ["Seats: 12 of 20 used"]), self.say())

	def test_where_each_landed_is_saved_for_the_agent(self):
		got = {n["title"]: n for n in self.answer["readBack"]}
		self.assertEqual(
			(got[CARDS]["placed"], got[CARDS]["placed_on"]),
			(True, {"tag": "div", "text": "Asha Rao Edit"}),
			self.say(),
		)
		self.assertEqual(got[EXPORT]["placed_on"]["text"], "Export list", self.say())
		self.assertEqual((got[SEND]["placed"], got[SEND]["inside"]), (True, "Add people"), self.say())
		self.assertEqual(
			(got[SEATS]["placed"], got[SEATS]["placed_on"]["text"]),
			(True, "Seats: 12 of 20 used"),
			self.say(),
		)
		self.assertEqual(
			(got[EDIT]["placed"], got[EDIT]["reason"], got[EDIT]["around_on"]["tag"]),
			(False, "more than one match", "div"),
			self.say(),
		)
		self.assertEqual((got[BACK]["placed"], got[BACK]["reason"]), (False, "no match"), self.say())

	def test_a_review_sent_while_the_page_is_open_replaces_the_last_and_opens_the_list(self):
		self.assertEqual(self.answer["live"]["replaced"], 6, self.say())
		self.assertTrue(self.answer["closedBeforeLive"] and self.answer["liveOpened"], self.say())
		self.assertEqual(
			self.answer["liveRows"],
			[
				"1 | Live: the title says too little | Fix: Name the workspace in it",
				"2 | Live: Export reads as primary | Fix: Move it into the ⋯ menu",
			],
			self.say(),
		)
		self.assertEqual(self.answer["liveBoxes"], ["Review finding 1", "Review finding 2"], self.say())

	def test_a_reload_does_not_open_the_list_again(self):
		self.assertFalse(self.answer["reopened"], self.say())

	def test_a_resting_review_pin_shows_a_sparkle_and_says_its_number(self):
		self.assertEqual(
			self.answer["restingPin"],
			{"label": "Review finding 2: Live: Export reads as primary", "text": ""},
			self.say(),
		)

	def test_hovering_a_pin_opens_its_box_without_taking_the_focus(self):
		self.assertFalse(self.answer["ownPeekEarly"], self.say())
		self.assertEqual(
			self.answer["ownPeek"], {"open": True, "words": "Make the intro shorter", "focused": False}, self.say()
		)
		self.assertTrue(self.answer["ownPeekClosed"], self.say())

	def test_hovering_a_review_pin_shows_its_number_and_opens_it(self):
		peek = self.answer["reviewPeek"]
		self.assertEqual((peek["open"], peek["text"]), (True, "2"), self.say())
		self.assertIn("Live: Export reads as primary", peek["says"], self.say())
		self.assertTrue(self.answer["peekStaysInBox"], self.say())
		self.assertTrue(self.answer["reviewPeekClosed"], self.say())
		self.assertTrue(self.answer["clickHolds"], self.say())

	def test_a_list_row_shows_its_number_alone(self):
		self.assertEqual(self.answer["rowSparkles"], 0, self.say())

	def test_a_review_pins_box_opens_beside_its_finding_never_over_it(self):
		pop, box = self.answer["reviewPeekBeside"]["pop"], self.answer["reviewPeekBeside"]["box"]
		self.assertTrue(pop and box, self.say())
		apart = (
			pop["x"] >= box["x"] + box["width"]
			or pop["x"] + pop["width"] <= box["x"]
			or pop["y"] >= box["y"] + box["height"]
			or pop["y"] + pop["height"] <= box["y"]
		)
		self.assertTrue(apart, self.say())

	def test_hovering_a_comment_pin_opens_the_thread_without_reading_it(self):
		self.assertEqual(self.answer["threadPeek"], {"open": True, "seen": 0}, self.say())
		self.assertEqual(self.answer["threadPeekClosed"], {"open": False, "seen": 0}, self.say())

	def test_clicking_a_comment_pin_reads_the_thread(self):
		click = self.answer["threadClick"]
		self.assertTrue(click["open"], self.say())
		self.assertGreaterEqual(click["seen"], 1, self.say())
