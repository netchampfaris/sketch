# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""A review's findings pinned on the live page (MCP `add_notes`).

They are stored with the person's own notes, `source: "review"`, so the
toolbar, get_annotations and clear_annotations treat them as notes. These cases
drive the tool as the agent, and the shell's save door as the open page.
"""

import json

import frappe
from frappe.tests import IntegrationTestCase, set_user

from sketch import annotations, api, prototype_files, viewer_api
from sketch.mcp import tools
from sketch.tests import utils

ROUTER = """import Home from './pages/Home.vue'
import Project from './pages/Project.vue'
export default [
  { path: '/', component: Home },
  { path: '/projects/:id', component: Project },
]
"""
FILES = {
	"src/App.vue": "<template><RouterView /></template>\n",
	"src/router.ts": ROUTER,
	"src/pages/Home.vue": "<template><h1>Home</h1></template>\n",
	"src/pages/Project.vue": "<template><h1>Project</h1></template>\n",
}
OWN = {"id": "n1", "route": "/", "note": "Make it bigger", "offset": {"x": 0, "y": 0}, "rect": {}}
TWEAK = {
	"id": "t1",
	"group": "g1",
	"route": "/",
	"classes": ["p-2"],
	"original": {"classes": []},
	"props": {},
}


def finding(**over) -> dict:
	return {
		"route": "/",
		"file": "src/pages/Home.vue",
		"selector": "#save",
		"title": "Save is hidden",
		"fix": "Move Save to the header",
		**over,
	}


class TestAddNotes(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		utils.require_runtime()
		cls.owner = utils.make_user("revown", "d2trevown")
		cls.addClassCleanup(utils.drop_user, cls.owner)
		cls.ed = utils.make_user("reved", "d2treved")
		cls.addClassCleanup(utils.drop_user, cls.ed)
		cls.stranger = utils.make_user("revx", "d2trevx")
		cls.addClassCleanup(utils.drop_user, cls.stranger)

	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		self.doc = utils.make_prototype(self.owner, "d2t-review", files=FILES)
		self.addCleanup(utils.drop_prototype, self.doc.name)
		self.addCleanup(frappe.set_user, "Administrator")
		annotations.save(self.doc.name, json.dumps({"notes": [OWN], "tweaks": [TWEAK], "prompt": "do it"}), 0)

	def call(self, tool, user=None, **arguments):
		with set_user(user or self.owner):
			return tools.call_tool(tool, {"prototype": self.doc.slug, **arguments})

	def add(self, notes, user=None) -> dict:
		reply = self.call("add_notes", user=user, notes=notes)
		self.assertFalse(reply["isError"], reply)
		return reply

	def refused(self, notes, user=None) -> str:
		reply = self.call("add_notes", user=user, notes=notes)
		self.assertTrue(reply["isError"], reply)
		return reply["content"][0]["text"]

	def stored(self, editor=None) -> list[dict]:
		return annotations.read(self.doc.name, editor=editor)["notes"]

	def test_it_is_a_write_and_not_destructive(self):
		hints = tools.annotations("add_notes")
		self.assertEqual(hints, {"readOnlyHint": False, "destructiveHint": False})
		self.assertIn("add_notes", tools.TOOLS)

	def test_findings_are_stored_after_the_owners_notes_marked_as_review(self):
		reply = self.add([finding(), finding(selector="", text="Cancel", title="Two cancels")])
		self.assertEqual(reply["structuredContent"]["added"], 2)
		notes = self.stored()
		self.assertEqual(notes[0]["id"], "n1")
		review = notes[1:]
		self.assertEqual([n["source"] for n in review], ["review", "review"])
		self.assertEqual([n["title"] for n in review], ["Save is hidden", "Two cancels"])
		self.assertEqual(review[0]["find"], {"selectors": ["#save"], "texts": []})
		self.assertEqual(review[1]["find"], {"selectors": [], "texts": ["Cancel"]})
		self.assertNotIn("show", review[0], "nothing to show first")
		self.assertEqual(reply["structuredContent"]["ids"], [n["id"] for n in review])
		self.assertNotIn("placed", review[0], "no page has looked for it yet")
		self.assertEqual(annotations.read(self.doc.name)["tweaks"], [TWEAK], "tweaks stay")

	def test_an_area_named_by_lists_and_what_shows_it_are_kept(self):
		reveal = {
			"demo_state": {"name": "Members", "value": "None"},
			"option": {"set": "Header", "option": "Compact"},
			"click": {"text": "Invite", "selector": " "},
			"dialog": " Add people ",
		}
		self.add([finding(selector=["#a", " ", "#b"], text=["One", "Two"], reveal=reveal)])
		note = self.stored()[-1]
		self.assertEqual(note["find"], {"selectors": ["#a", "#b"], "texts": ["One", "Two"]})
		self.assertEqual(note["show"], {**reveal, "click": {"text": "Invite"}, "dialog": "Add people"})

	def test_a_new_review_replaces_the_last_reviews_notes_only(self):
		self.add([finding(title="Old one"), finding(title="Old two")])
		reply = self.add([finding(title="New one")])
		self.assertEqual(reply["structuredContent"]["replaced"], 2)
		notes = self.stored()
		self.assertEqual([n.get("title") or n["note"] for n in notes], ["Make it bigger", "New one"])

	def test_get_annotations_returns_source_and_words_the_prompt(self):
		self.add([finding()])
		result = self.call("get_annotations")["structuredContent"]
		self.assertEqual([n.get("source") for n in result["notes"]], [None, "review"])
		self.assertIn("Review: Save is hidden. Fix: Move Save to the header", result["prompt"])
		self.assertIn("Note: Make it bigger", result["prompt"])

	def test_a_concrete_route_matches_a_param_route(self):
		self.add([finding(route="/projects/42", file="src/pages/Project.vue")])
		self.assertEqual(self.stored()[-1]["route"], "/projects/42")

	def test_each_bad_finding_is_refused_with_its_reason_and_nothing_is_written(self):
		cases = {
			"is not a route of this prototype": finding(route="/nowhere"),
			"is not a file of this prototype": finding(file="src/pages/Nope.vue"),
			"needs a selector or text": finding(selector=""),
			"needs a selector or text to find": finding(selector=[" "]),
			"maxItems is 10": finding(selector=["#a"] * 11),
			"use only these fields": finding(reveal={"hover": "x"}),
			"maxLength is 80": finding(title="x" * 81),
			"maxLength is 200": finding(fix="x" * 201),
			"maxItems is 15": [finding()] * 16,
			"required field(s): fix": {k: v for k, v in finding().items() if k != "fix"},
		}
		before = self.stored()
		for reason, notes in cases.items():
			with self.subTest(reason=reason):
				text = self.refused(notes if isinstance(notes, list) else [finding(), notes])
				self.assertIn(reason, text)
				self.assertEqual(self.stored(), before)

	def test_the_route_error_lists_the_routes(self):
		self.assertIn("Its routes: /, /projects/:id", self.refused([finding(route="/x")]))

	def test_fifteen_fit(self):
		self.add([finding(title=f"Finding {i}") for i in range(15)])
		self.assertEqual(len(self.stored()), 16)

	def test_a_loose_selector_gets_a_hint(self):
		reply = self.add(
			[
				finding(selector="div > div:nth-of-type(2) > span"),
				finding(selector=["#save", "main > div"]),
				finding(selector="", text="Go"),
			]
		)
		hints = reply["structuredContent"]["hints"]
		self.assertEqual(len(hints), 2)
		self.assertIn("notes[0].selector", hints[0])
		self.assertIn("'main > div'", hints[1])

	def test_an_open_page_cannot_write_its_older_copy_back(self):
		"""The owner's tab loaded before the review: its next save is refused, so it reloads and keeps the findings."""
		seen = annotations.epoch(self.doc.name)
		before = prototype_files.revision(self.doc.name)
		self.add([finding()])
		self.assertNotEqual(before, prototype_files.revision(self.doc.name), "the open page hears of it")
		stale = json.dumps({"notes": [OWN], "tweaks": []})
		with set_user(self.owner), self.assertRaises(annotations.AnnotationsStale):
			viewer_api.save_annotations(self.doc.name, stale, str(seen))
		self.assertEqual(len(self.stored()), 2)

		with set_user(self.owner):
			fresh = viewer_api.load_annotations(self.doc.name)
		self.assertEqual(fresh["epoch"], annotations.epoch(self.doc.name))
		self.assertEqual(fresh["annotations"]["notes"][-1]["source"], "review")

	def test_the_page_saves_where_a_note_landed_and_the_agent_reads_it(self):
		self.add([finding()])
		with set_user(self.owner):
			fresh = viewer_api.load_annotations(self.doc.name)
			notes = fresh["annotations"]["notes"]
			notes[-1] = {**notes[-1], "placed": True, "placed_on": {"tag": "button", "text": "Save"}}
			viewer_api.save_annotations(
				self.doc.name, json.dumps({"notes": notes, "tweaks": []}), str(fresh["epoch"])
			)
		note = self.call("get_annotations")["structuredContent"]["notes"][-1]
		self.assertEqual((note["placed"], note["placed_on"]), (True, {"tag": "button", "text": "Save"}))

	def test_the_size_cap_holds(self):
		frappe.set_user("Administrator")
		big = [{**OWN, "id": f"n{i}", "note": "x" * 2000} for i in range(123)]
		annotations.save(
			self.doc.name, json.dumps({"notes": big, "tweaks": []}), annotations.epoch(self.doc.name)
		)
		self.assertIn("too large", self.refused([finding(fix="y" * 200)] * 15))

	def test_an_editor_pins_on_their_own_notes_and_the_owners_stay_apart(self):
		with set_user(self.owner):
			api.invite_editor(self.doc.slug, utils.username_of(self.ed))
		self.add([finding(title="Owner review")])
		self.add([finding(title="Editor review")], user=self.ed)
		self.assertEqual([n.get("title") for n in self.stored(editor=self.ed)], ["Editor review"])
		self.assertEqual([n.get("title") for n in self.stored()], [None, "Owner review"])

		self.add([finding(title="Editor again")], user=self.ed)
		self.assertEqual(
			[n.get("title") for n in self.stored()],
			[None, "Owner review"],
			"an editor's review never replaces the owner's",
		)

	def test_a_stranger_is_refused(self):
		self.refused([finding()], user=self.stranger)

	def test_the_server_instructions_name_it(self):
		from sketch.mcp import rpc

		self.assertIn("add_notes", rpc.INSTRUCTIONS)


class TestRouteMatches(IntegrationTestCase):
	def test_patterns(self):
		cases = [
			("/", "/", True),
			("/projects/7", "/projects/:id", True),
			("/projects/7/edit", "/projects/:id", False),
			("/projects", "/projects/:id", False),
			("/a/b/c", "/:pathMatch(.*)*", True),
			("/settings?tab=team", "/settings", True),
			("/settings/", "/settings", True),
			("/team/members", "members", True),
		]
		for route, pattern, ok in cases:
			with self.subTest(route=route, pattern=pattern):
				self.assertEqual(tools.route_matches(route, pattern), ok)

	def test_loose_selectors(self):
		for sel, loose in [
			("div > div:nth-of-type(2)", True),
			("main span", True),
			("button.primary", False),
			("#save", False),
			('[data-id="1"] > div', False),
			("div:nth-child(2) > button[aria-label=Save]", False),
		]:
			with self.subTest(sel=sel):
				self.assertEqual(tools.is_loose(sel), loose)
