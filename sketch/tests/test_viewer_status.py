# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""A Prototype that does not open: building, or needs a fix.

The server decides which (`sketch/build_state.py`): building while the agent
touched the Prototype in the last QUIET_SECONDS and has not committed since.
The owner's shell polls it with the revision; a visitor gets
the state at load. The frame paints the screen (runtime/viewer/boot.js).

`TestBuildState` is the server rule. `TestStatusScreensInABrowser` drives
`viewer_status.mjs` through every screen at desktop and phone width. The quiet
period is never waited out: a touch is backdated instead (`build_state.touch`'s
`at`), so it runs out a few seconds into the run.
"""

import json
import os
import tempfile
import time
import unittest

import frappe
from frappe.sessions import delete_session
from frappe.tests import IntegrationTestCase, set_user

from sketch import api, build_state, prototype_files, versions
from sketch.mcp import tools
from sketch.sketch.doctype.sketch_token import sketch_token
from sketch.tests import utils
from sketch.tests.test_viewer_api import open_session
from sketch.viewer import SHELL_HTML, SketchViewerRenderer

APP = (
	"<script setup lang='ts'>\nimport { RouterView } from 'vue-router'\n</script>\n\n"
	"<template>\n  <div class='h-screen w-full bg-surface-base text-ink-gray-8'>\n    <RouterView />\n  </div>\n</template>\n"
)
ROUTER = (
	"import Home from './pages/Home.vue'\n\nexport default [{ path: '/', name: 'Home', component: Home }]\n"
)
HOME = "<template>\n  <div class='p-5'><h1>Home</h1></div>\n</template>\n"
#: Throws from its own file once it has drawn, so a runtime error from the Prototype has a known source.
THROWS = (
	"<script setup lang='ts'>\nsetTimeout(() => {\n  throw new Error('thrown by the prototype')\n}, 0)\n</script>\n\n"
	"<template>\n  <div class='p-5'><h1>Home</h1></div>\n</template>\n"
)
GOOD = {"src/App.vue": APP, "src/router.ts": ROUTER, "src/pages/Home.vue": HOME}
LONG_PATH = "src/components/leave-requests/approvals/team-calendar/TeamAvailabilityCalendarWithBalancesAndWarnings.vue"


def broken(count: int) -> dict:
	"""A tree that fails to compile with `count` errors: one bad module per error."""
	return {**GOOD, **{f"src/broken/part{n:03}.ts": "export const value = ;\n" for n in range(count)}}


def write(name: str, files: dict) -> None:
	"""Write a tree in batches the write quota allows."""
	rows = [{"path": path, "content": content} for path, content in files.items()]
	for start in range(0, len(rows), prototype_files.MAX_BATCH_FILES):
		prototype_files.write_files(name, rows[start : start + prototype_files.MAX_BATCH_FILES])


class TestBuildState(IntegrationTestCase):
	"""The rule: a tool call starts it, quiet or a commit ends it, and only the owner polls it."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		utils.require_runtime()
		cls.owner = utils.make_user("bsown", "d2tbsown")
		cls.addClassCleanup(utils.drop_user, cls.owner)
		cls.doc = utils.make_prototype(cls.owner, "d2t-bstate", files=broken(1), is_public=True)
		cls.addClassCleanup(utils.drop_prototype, cls.doc.name)
		cls.username = utils.username_of(cls.owner)

	def setUp(self):
		super().setUp()
		build_state.settle(self.doc.name)

	def tearDown(self):
		build_state.settle(self.doc.name)
		super().tearDown()

	def call(self, tool: str, user: str | None = None, **arguments) -> dict:
		with set_user(user or self.owner):
			reply = tools.call_tool(tool, {"prototype": self.doc.slug, **arguments})
		self.assertFalse(reply["isError"], reply)
		return reply

	def polled(self) -> dict:
		with set_user(self.owner):
			return api.prototype_revision(self.doc.slug)

	def shell(self, user: str) -> dict:
		with set_user(user):
			renderer = SketchViewerRenderer(path=f"u/{self.username}/{self.doc.slug}")
			self.assertTrue(renderer.can_render())
			return renderer.shell_payload()

	def test_settled_until_the_agent_touches_it(self):
		self.assertIs(build_state.building(self.doc.name), False)
		self.assertIs(self.polled()["building"], False)

	def test_a_read_tool_call_marks_it_building(self):
		self.call("list_files")
		self.assertIs(build_state.building(self.doc.name), True)
		self.assertIs(self.polled()["building"], True)

	def test_a_file_write_marks_it_building(self):
		self.call("write_files", files=[{"path": "src/pages/Home.vue", "content": HOME}])
		self.assertIs(self.polled()["building"], True)

	def test_quiet_for_the_whole_period_settles_it(self):
		build_state.touch(self.doc.name, at=time.time() - build_state.QUIET_SECONDS - 1)
		self.assertIs(self.polled()["building"], False)
		build_state.touch(self.doc.name, at=time.time() - build_state.QUIET_SECONDS + 5)
		self.assertIs(self.polled()["building"], True, "five seconds left is still building")

	def test_a_commit_settles_it_at_once(self):
		self.call("write_files", files=[{"path": "src/pages/About.vue", "content": HOME}])
		self.assertIs(self.polled()["building"], True)
		self.call("commit", prompt="Add an about page")
		self.assertIs(self.polled()["building"], False)

	def test_a_commit_with_nothing_to_record_still_settles_it(self):
		self.call("list_files")
		self.call("commit", prompt="Look around")
		self.assertIs(self.polled()["building"], False)

	def test_the_apps_own_commit_leaves_it_building(self):
		"""Make default and the other App actions commit too, but the owner's agent is still at work."""
		self.call("write_files", files=[{"path": "src/pages/Make.vue", "content": HOME}])
		with set_user(self.owner):
			self.assertIsNotNone(versions.commit(self.doc, "Make default", source="App"))
		self.assertIs(self.polled()["building"], True)

	def test_an_editors_commit_leaves_it_building(self):
		"""Only the owner's agent ends its own request: an invited editor's commit does not."""
		editor = utils.make_user("bsedit", "d2tbsedit")
		self.addCleanup(utils.drop_user, editor)
		with set_user(self.owner):
			api.invite_editor(self.doc.slug, utils.username_of(editor))
		self.call("list_files")
		folder = f"src/variants/@{utils.username_of(editor)}"
		self.call("write_files", user=editor, files=[{"path": f"{folder}/Home.vue", "content": HOME}])
		self.call("commit", user=editor, prompt="Try a darker header")
		self.assertIs(self.polled()["building"], True)

	def test_an_undo_settles_it_at_once(self):
		"""restore_version ends the agent's request without a commit."""
		self.call("write_files", files=[{"path": "src/pages/Undo.vue", "content": HOME}])
		self.call("commit", prompt="Add a page to undo")
		first = min(row["sequence"] for row in versions.history(self.doc.name))
		self.call("write_files", files=[{"path": "src/pages/Undone.vue", "content": HOME}])
		self.call("restore_version", sequence=first)
		self.assertIs(self.polled()["building"], False)

	def test_the_poll_answer_stays_small(self):
		self.assertEqual(set(self.polled()), {"rev", "building"})

	def test_the_owner_polls_and_a_visitor_does_not(self):
		self.call("list_files")
		owner = self.shell(self.owner)
		guest = self.shell("Guest")
		self.assertTrue(owner["rev"])
		self.assertIs(owner["building"], True)
		self.assertEqual(guest["rev"], "", "nothing to poll with")
		self.assertIs(guest["building"], True, "the state at load")

	def test_the_frame_carries_the_state_and_check_never_does(self):
		self.call("list_files")
		saved = frappe.local.form_dict
		try:
			for params, expected in (({"frame": "1"}, True), (dict(api_sig_params(self.doc)), False)):
				with set_user("Guest"):
					frappe.local.form_dict = frappe._dict(params)
					renderer = SketchViewerRenderer(path=f"u/{self.username}/{self.doc.slug}")
					self.assertTrue(renderer.can_render())
					self.assertIs(renderer.frame_payload()["building"], expected, renderer.mode)
		finally:
			frappe.local.form_dict = saved

	def test_a_visitor_cannot_read_the_poll(self):
		with set_user("Guest"), self.assertRaises((frappe.PermissionError, frappe.DoesNotExistError)):
			api.prototype_revision(self.doc.slug)


def api_sig_params(doc) -> dict:
	from sketch import signature

	return signature.mint(doc.name, ttl_seconds=600)


SCRIPT = "viewer_status.mjs"


class TestStatusScreensInABrowser(IntegrationTestCase):
	"""Every screen, at 1280 and 390 wide, with 1, 3, 8 and 200 errors and a long path."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		reason = utils.node_reason() or utils.webserver_reason()
		if not reason and not os.path.isfile(frappe.get_app_path("sketch", *SHELL_HTML)):
			reason = "the frontend is not built, so there is no shell page"
		if reason:
			raise unittest.SkipTest(reason)

		cls.user = utils.make_user("bsview", "d2tbsview")
		cls.addClassCleanup(utils.drop_user, cls.user)
		username = utils.username_of(cls.user)
		trees = {
			"empty": None,
			"building": broken(8),
			"quiet": broken(8),
			"commit": broken(3),
			"fix1": broken(1),
			"fix3": broken(3),
			"fix8": broken(8),
			"fix200": broken(200),
			"fixvue": {
				**GOOD,
				"src/pages/Home.vue": "<script setup lang='ts'>\nconst a = ;\n</script>\n\n<template>\n  <div />\n</template>\n",
			},
			"fixlong": {**GOOD, LONG_PATH: "<template>\n  <div>\n</template>\n"},
			"noise": {**GOOD, "src/pages/Home.vue": THROWS},
		}
		cls.docs = {}
		for key, files in trees.items():
			doc = utils.make_prototype(cls.user, f"d2t-bs-{key}", is_public=True, title=f"Status {key}")
			cls.addClassCleanup(utils.drop_prototype, doc.name)
			cls.addClassCleanup(build_state.settle, doc.name)
			if files:
				write(doc.name, files)
			cls.docs[key] = doc
		frappe.db.commit()

		sid, _ = open_session(cls.user)
		cls.addClassCleanup(delete_session, sid)
		token = sketch_token.get_or_create(cls.user)

		build_state.touch(cls.docs["building"].name)
		build_state.touch(cls.docs["commit"].name)
		# Runs out about twenty seconds in: the owner's open page must turn to "needs a fix" on its own.
		build_state.touch(cls.docs["quiet"].name, at=time.time() - build_state.QUIET_SECONDS + 20)

		config = {
			"sid": sid,
			"token": token,
			"paths": {key: f"/u/{username}/{doc.slug}" for key, doc in cls.docs.items()},
			"slugs": {key: doc.slug for key, doc in cls.docs.items()},
		}
		folder = tempfile.mkdtemp(prefix="sketch-status-")
		path = os.path.join(folder, "config.json")
		with open(path, "w") as handle:
			json.dump(config, handle)
		cls.evidence = os.environ.get("SKETCH_STATUS_EVIDENCE") or os.path.join(folder, "shots")

		run = utils.run_node(
			SCRIPT,
			f"{utils.playwright_root()}/playwright/index.mjs",
			utils.site_host(),
			str(utils.webserver_port()),
			path,
			cls.evidence,
		)
		if run.returncode != 0:
			raise AssertionError(f"{SCRIPT} failed:\n{run.stdout[-4000:]}\n{run.stderr[-4000:]}")
		cls.answer = json.loads(run.stdout)

	def report(self) -> str:
		return json.dumps({k: v for k, v in self.answer.items() if k != "cases"}, indent=2)[:6000]

	def case(self, name: str, size: str) -> dict:
		self.assertIsNone(self.answer.get("failure"), self.answer.get("failure"))
		return self.answer["cases"][name][size]

	def each(self, name: str):
		for size in ("desktop", "phone"):
			with self.subTest(case=name, size=size):
				yield size, self.case(name, size)

	# ------------------------------------------------------------------ the run

	def test_the_run_finished(self):
		self.assertIsNone(self.answer.get("failure"), self.answer.get("failure"))

	# --------------------------------------------------------------- the screens

	def test_first_use(self):
		for _, owner in self.each("first-use-owner"):
			self.assertEqual(owner["title"], "No pages yet")
			self.assertEqual(owner["text"], "Ask your agent to build one. It opens here when it's ready.")
			self.assertIn("resting", owner["art"])
		for _, visitor in self.each("first-use-visitor"):
			self.assertEqual(visitor["title"], "No pages yet")
			self.assertEqual(visitor["text"], "Its owner hasn't built anything yet.")
			self.assertEqual(visitor["buttons"], [])

	def test_building_owner_shows_no_errors_and_no_buttons(self):
		for size, seen in self.each("building-owner"):
			self.assertEqual(seen["title"], "Your agent is building this")
			self.assertEqual(seen["text"], "This page opens it when it's ready.")
			self.assertEqual(seen["buttons"], [])
			self.assertEqual(seen["rows"], 0)
			self.assertFalse(seen["errorText"])
			self.assertIn("moving", seen["art"])
			self.assertEqual(seen["artWidth"], 200 if size == "desktop" else 160)

	def test_building_visitor(self):
		for _, seen in self.each("building-visitor"):
			self.assertEqual(seen["title"], "This prototype is being built")
			self.assertEqual(seen["text"], "Refresh this page in a few minutes.")
			self.assertEqual(seen["buttons"], [])

	def test_needs_a_fix_owner(self):
		for count, label, text in (
			("1", "Copy error", "Copy the error for your agent. This page reloads when it's fixed."),
			("3", "Copy 3 errors", "Copy the errors for your agent. This page reloads when they're fixed."),
			("8", "Copy 8 errors", "Copy the errors for your agent. This page reloads when they're fixed."),
			(
				"200",
				"Copy 200 errors",
				"Copy the errors for your agent. This page reloads when they're fixed.",
			),
		):
			total = int(count)
			show = "Show error" if total == 1 else f"Show {total} errors"
			hide = "Hide error" if total == 1 else "Hide errors"
			for size, seen in self.each(f"fix-{count}-owner"):
				self.assertEqual(seen["title"], "Prototype needs a fix")
				self.assertEqual(seen["text"], text)
				self.assertEqual(seen["glyph"]["width"], 40)
				self.assertLessEqual(seen["boxWidth"], 480)
				self.assertTrue(seen["centred"])
				self.assertFalse(seen["sideways"], size)
				self.assertFalse(seen["errorText"])
				# Folded by default: no error on the screen, and Copy is the subtle button, not the solid one.
				self.assertEqual(seen["rows"], 0, "the errors sit behind the disclosure")
				self.assertEqual(seen["buttons"], [label, show])
				self.assertEqual(seen["disclose"], {"label": show, "expanded": "false"})
				self.assertTrue(seen["copySubtle"], seen["copyBg"])
			for size, seen in self.each(f"fix-{count}-owner-open"):
				self.assertEqual(seen["disclose"], {"label": hide, "expanded": "true"})
				more = [f"Show {total - 3} more"] if total > 3 else []
				self.assertEqual(seen["buttons"], [label, hide, *more])
				self.assertEqual(seen["rows"], min(total, 3))
				self.assertTrue(
					all(w and w.startswith("src/broken/part") for w in seen["wheres"]), seen["wheres"]
				)
				self.assertFalse(seen["sideways"], size)

	def test_the_path_is_not_repeated_in_the_message(self):
		for size, seen in self.each("fix-3-owner-open"):
			for where, message in zip(seen["wheres"], seen["messages"], strict=True):
				self.assertNotIn("Error transforming", message, (size, where, message))
		strip = self.answer["strip"]
		self.assertEqual(strip["same"], "Unexpected token (1:22)")
		self.assertEqual(strip["other"], "Error transforming src/other.ts: Unexpected token (1:22)")
		self.assertEqual(strip["nofile"], "Error transforming src/pages/Home.vue: Unexpected token (1:22)")
		self.assertEqual(strip["onlyLead"], "Error transforming src/pages/Home.vue: ")
		self.assertEqual(strip["plain"], "Unexpected token (1:22)")
		self.assertEqual(
			strip["frame"], "[vue/compiler-sfc] Unexpected token (1:22)\n\n1  |  a\n2  |  b\n   |  ^"
		)
		# What the agent gets is never shortened: the copied line carries the whole message.
		self.assertIn("Error transforming", strip["sent"])

	def test_a_vue_code_frame_keeps_its_lines_and_drops_the_repeated_file(self):
		for size, seen in self.each("fix-vue-owner-open"):
			self.assertEqual(seen["wheres"], ["src/pages/Home.vue:2"])
			self.assertTrue(
				seen["messages"][0].startswith("[vue/compiler-sfc] Unexpected token"), seen["messages"]
			)
			self.assertNotIn("Home.vue", seen["messages"][0])
			frame = seen["frames"][0]
			self.assertIsNotNone(frame, "the frame sits apart from the message")
			self.assertNotIn("Home.vue", frame["text"])
			self.assertGreaterEqual(frame["text"].count("\n"), 3, frame)
			self.assertIn("^", frame["text"])
			self.assertTrue(frame["mono"])
			self.assertEqual(frame["pre"], "pre-wrap")
			self.assertTrue(frame["fits"], size)
			self.assertFalse(seen["sideways"], size)

	def test_the_buttons_stay_put(self):
		for count in ("1", "8"):
			got = self.answer["stable"][count]
			with self.subTest(count=count):
				# The disclosure hugs its label, so the row may shift sideways; it never moves up or down.
				for button in ("copy", "disclose"):
					self.assertEqual(
						got["opened"][button], got["before"][button], f"opening moves {button} vertically"
					)
				if got["more"]:
					self.assertEqual(got["more"]["copy"], got["before"]["copy"])
					self.assertEqual(got["more"]["disclose"], got["before"]["disclose"])
				self.assertEqual(got["copied"]["width"], got["copyWidth"], "Copied holds the width")
				self.assertEqual(
					got["copied"]["discloseX"], got["after"]["discloseX"], "the neighbour does not slide"
				)
				self.assertEqual(got["after"]["width"], got["copyWidth"])

	def test_a_long_path_wraps_and_none_of_it_is_hidden(self):
		for size, seen in self.each("fix-long-owner-open"):
			self.assertGreaterEqual(seen["rows"], 1)
			self.assertTrue(seen["wheres"][0].startswith(LONG_PATH), seen["wheres"])
			self.assertFalse(seen["whereOverflows"], size)
			self.assertFalse(seen["sideways"], size)

	def test_needs_a_fix_visitor_sees_no_errors(self):
		for _, seen in self.each("fix-8-visitor"):
			self.assertEqual(seen["title"], "This prototype can't open right now")
			self.assertEqual(seen["text"], "Its owner needs to fix it. Try again later.")
			self.assertEqual(seen["buttons"], [])
			self.assertEqual(seen["rows"], 0)
			self.assertEqual(seen["glyph"]["width"], 40)

	# ------------------------------------------------------------------ the copy

	def test_copy_puts_every_error_on_the_clipboard_in_the_agents_words(self):
		self.assertIsNone(self.answer.get("failure"), self.answer.get("failure"))
		for count in ("1", "8", "200"):
			with self.subTest(count=count):
				doc = self.docs[f"fix{count}"]
				got = self.answer["copy"][count]
				lines = got["clip"].split("\n")
				total = int(count)
				ask = (
					"Please fix this error and commit:"
					if total == 1
					else f"Please fix these {total} errors and commit:"
				)
				self.assertEqual(
					lines[0], f'My Sketch prototype "{doc.title}" ({doc.slug}) doesn\'t open. {ask}'
				)
				self.assertEqual(lines[1], "")
				self.assertEqual(len(lines[2:]), total, "every error, not only the shown ones")
				for line in lines[2:]:
					self.assertRegex(line, r"^- src/broken/part\d{3}\.ts:\d+: \S")
				self.assertEqual(got["label"], "Copied")
				self.assertEqual(got["labelAfter"], "Copy error" if total == 1 else f"Copy {total} errors")

	def test_show_more_and_show_less(self):
		more = self.answer["more"]
		self.assertEqual(
			more["fix8"]["before"], {"label": "Show 5 more", "rows": 3, "expanded": "false"}, self.report()
		)
		self.assertEqual(
			more["fix8"]["open"], {"label": "Show less", "rows": 8, "expanded": "true"}, self.report()
		)
		self.assertEqual(more["fix8"]["closed"], {"label": "Show 5 more", "rows": 3}, self.report())
		self.assertEqual(more["fix200"]["rows"], 200, self.report())
		self.assertTrue(more["fix200"]["tall"], "the list scrolls with the page")
		self.assertFalse(more["fix200"]["sideways"])

	# ----------------------------------------------------------- the transitions

	def test_quiet_turns_building_into_needs_a_fix_with_no_one_acting(self):
		quiet = self.answer["transitions"].get("quiet") or {}
		self.assertTrue(quiet.get("flipped"), self.report())
		self.assertEqual(quiet["after"]["title"], "Prototype needs a fix")

	def test_a_commit_turns_it_at_once_and_a_tool_call_turns_it_back(self):
		commit = self.answer["transitions"].get("commit") or {}
		self.assertTrue(commit.get("commitOk"), self.report())
		self.assertTrue(commit.get("listOk"), self.report())
		self.assertLess(commit["commitMs"], 6000, "the next poll or the one after")
		self.assertLess(commit["touchMs"], 6000)
		self.assertTrue(commit["sameDocument"], "a repaint, not a reload")

	def test_a_visitor_never_polls(self):
		self.assertEqual(self.answer["polls"]["visitor"], 0, self.report())

	def test_nothing_is_painted_until_the_shell_says_who_is_reading(self):
		hold = self.answer["hold"]
		self.assertFalse(hold["early"], self.report())
		self.assertEqual(hold["late"], {"screen": "fix", "reader": "visitor"}, self.report())

	def test_reduced_motion_stills_the_illustration(self):
		motion = self.answer["motion"]
		self.assertIn("sk-point", motion["no-preference"], self.report())
		self.assertEqual(motion["reduce"], "none", self.report())

	# ---------------------------------------------------------------- the filter

	def test_only_the_prototypes_own_errors_count(self):
		errors = self.answer["filter"]["errors"]
		self.assertEqual(len(errors), 1, self.report())
		self.assertIn("thrown by the prototype", errors[0]["message"])
		self.assertEqual(errors[0]["file"], "src/pages/Home.vue")
		self.assertTrue(
			any("noise from outside" in line for line in self.answer["filter"]["consoleErrors"]),
			self.report(),
		)
