# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Branches on the canvas, in a real browser: a set that records them draws as a tree, one that doesn't as the grid.

`canvas_branches.mjs` drives the Viewer at desktop and phone width. A set with `branches` (and a teammate's variant
with `from`, which is a parent itself) draws one connector per branch. No connector crosses a tile, a label row or a
"by …" row; each keeps 4px on screen off the parent and off the branch's label row at every zoom; the path from the live
tile to the top is lit. Deleting a parent says where its branches go, moves them up a level, and Undo puts the file back.
A set without `branches` draws no connectors. A reader sees the same tree.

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

from sketch import api, prototype_files, versions
from sketch.mcp import tools
from sketch.tests import utils
from sketch.tests.test_viewer_api import open_session
from sketch.viewer import SHELL_HTML

SCRIPT = "canvas_branches.mjs"
LONG = "squeezed-into-one-line-for-dense-boards-with-every-field-kept"
BRANCHES = (
	f"with-avatars: compact, {LONG}: compact, by-week: timeline, stage-colour: with-avatars, "
	"next-step: with-avatars, value-tight: @d2tbred/value-first"
)

# Sizes differ, as real options do: a tall one beside short ones is where a line could cut a label.
SIZES = {
	"compact": "w-64 h-24",
	"detailed": "w-72 h-56",
	"timeline": "w-72 h-72",
	"with-avatars": "w-64 h-28",
	LONG: "w-96 h-12",
	"by-week": "w-72 h-64",
	"stage-colour": "w-64 h-28",
	"next-step": "w-64 h-32",
	"value-tight": "w-64 h-20",
}


def slots(keys: list[str], size=lambda k: SIZES[k]) -> str:
	return "".join(
		f"      <template #{k}>\n        <div class='{size(k)} rounded border bg-surface-white p-3'>{k}</div>\n      </template>\n"
		for k in keys
	)


def page(name: str, keys: list[str], branches: str | None = None, size=lambda k: SIZES[k]) -> str:
	prop = f' branches="{branches}"' if branches else ""
	return (
		"<script setup>\nimport { Variants } from 'sketch:variants'\n</script>\n\n"
		f"<template>\n  <div class='p-8'>\n    <Variants name=\"{name}\"{prop}>\n"
		+ slots(keys, size)
		+ "    </Variants>\n  </div>\n</template>\n"
	)


FIRST = ["compact", "detailed", "timeline", "with-avatars", LONG, "by-week", "stage-colour", "next-step"]
HOME_BEFORE = page("Deal card", FIRST, BRANCHES.split(", value-tight")[0])
HOME = page("Deal card", [*FIRST, "value-tight"], BRANCHES)
VALUE_FIRST = (
	'<variant set="Deal card" name="Value first" from="compact" />\n'
	"<template>\n  <div class='w-64 h-24 rounded border p-3'>Value first</div>\n</template>\n"
)
# Many items: 20 options, three rounds. o4 to o6 from o1, o7 to o9 from o2, …, o19 and o20 from o6.
MANY_KEYS = [f"o{i}" for i in range(1, 21)]
MANY = page(
	"Grid",
	MANY_KEYS,
	", ".join(f"o{i}: o{(i - 4) // 3 + 1}" for i in range(4, 21)),
	size=lambda k: "w-56 h-20",
)

ROUTES = [("/", "Home"), ("/many", "Many"), ("/flat", "Flat")]
TREE = {
	"src/App.vue": "<script setup>\nimport { RouterView } from 'vue-router'\n</script>\n\n<template>\n  <RouterView />\n</template>\n",
	"src/pages/Home.vue": HOME_BEFORE,
	"src/pages/Many.vue": MANY,
	"src/pages/Flat.vue": page("Layout", ["compact", "detailed", "timeline"]),
	"src/router.ts": (
		"import type { RouteRecordRaw } from 'vue-router'\n"
		+ "".join(f"import {t} from './pages/{t}.vue'\n" for _, t in ROUTES)
		+ "\nconst routes: RouteRecordRaw[] = [\n"
		+ "".join(
			f"  {{ path: '{p}', name: '{t}', component: {t}, meta: {{ title: '{t}' }} }},\n"
			for p, t in ROUTES
		)
		+ "]\n\nexport default routes\n"
	),
}


class TestBranchesOnTheCanvas(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()

		reason = utils.node_reason() or utils.webserver_reason()
		if not reason and not os.path.isfile(frappe.get_app_path("sketch", *SHELL_HTML)):
			reason = "the frontend is not built, so there is no shell page"
		if reason:
			raise unittest.SkipTest(reason)

		cls.owner = utils.make_user("brown", "d2tbrown")
		cls.addClassCleanup(utils.drop_user, cls.owner)
		cls.editor = utils.make_user("bred", "d2tbred")
		cls.addClassCleanup(utils.drop_user, cls.editor)
		cls.reader = utils.make_user("brrd", "d2tbrrd")
		cls.addClassCleanup(utils.drop_user, cls.reader)
		cls.doc = utils.make_prototype(cls.owner, "d2t-canvas-branches", files=TREE, is_public=True)
		cls.addClassCleanup(utils.drop_prototype, cls.doc.name)
		versions.record_created(cls.doc, "Created")
		with set_user(cls.owner):
			api.invite_editor(cls.doc.slug, utils.username_of(cls.editor))
		# The teammate's take on Compact comes next, and the owner's take on theirs after it: options 9 and 10.
		ref = f"{utils.username_of(cls.owner)}/{cls.doc.slug}"
		with set_user(cls.editor):
			for tool, args in (
				(
					"write_files",
					{"files": [{"path": "src/variants/@d2tbred/value-first.vue", "content": VALUE_FIRST}]},
				),
				("commit", {"prompt": "Add value first"}),
			):
				reply = tools.call_tool(tool, {"prototype": ref, **args})
				assert not reply["isError"], reply["content"][0]["text"]
		prototype_files.write_files(cls.doc.name, [{"path": "src/pages/Home.vue", "content": HOME}])
		versions.note(cls.doc.name, "src/pages/Home.vue", versions.MODIFIED)
		versions.commit(cls.doc, "A tighter take on value first")
		frappe.db.commit()

		owner_sid, _ = open_session(cls.owner)
		cls.addClassCleanup(delete_session, owner_sid)
		reader_sid, _ = open_session(cls.reader)
		cls.addClassCleanup(delete_session, reader_sid)
		shots = os.environ.get("SKETCH_SHOTS") or tempfile.mkdtemp(prefix="sketch-branches-")
		os.makedirs(shots, exist_ok=True)

		viewer = f"/u/{utils.username_of(cls.owner)}/{cls.doc.slug}"
		run = utils.run_node(
			SCRIPT,
			f"{utils.playwright_root()}/playwright/index.mjs",
			utils.site_host(),
			str(utils.webserver_port()),
			viewer,
			cls.doc.slug,
			owner_sid,
			reader_sid,
			shots,
		)
		if run.returncode != 0:
			raise AssertionError(f"{SCRIPT} failed:\n{run.stdout[-4000:]}\n{run.stderr[-4000:]}")
		cls.answer = json.loads(run.stdout)
		with open(os.path.join(shots, "answer.json"), "w") as out:
			json.dump(cls.answer, out, indent=1)
		if cls.answer.get("fatal"):
			raise AssertionError(f"{SCRIPT} stopped:\n{json.dumps(cls.answer, indent=1)[-6000:]}")

	def say(self) -> str:
		return json.dumps(self.answer, indent=1)[:6000]

	def views(self):
		return [(k, v) for k, v in self.answer.items() if isinstance(v, dict) and "lines" in v]

	def test_one_connector_per_branch_and_the_tiles_keep_their_numbers(self):
		home = self.answer["desktop"]
		self.assertEqual(home["lines"], 7, self.say())
		self.assertEqual(
			sorted(home["pairs"]),
			sorted(
				[
					["With avatars", "Compact"],
					["Squeezed into one line for dense boards with every field kept", "Compact"],
					["Value first", "Compact"],
					["By week", "Timeline"],
					["Stage colour", "With avatars"],
					["Next step", "With avatars"],
					["Value tight", "Value first"],
				]
			),
			self.say(),
		)
		self.assertEqual(home["numbers"], list(range(1, 11)), self.say())
		self.assertEqual(self.answer["many"]["lines"], 17, self.say())

	def test_a_set_without_branches_draws_no_connectors(self):
		self.assertEqual(self.answer["flat"]["lines"], 0, self.say())
		self.assertFalse(self.answer["flat"]["svg"], self.say())

	def test_no_connector_crosses_a_tile_or_a_label_at_any_width_or_zoom(self):
		for key, view in self.views():
			with self.subTest(view=key):
				self.assertEqual(view["crossings"], [], self.say())

	def test_every_end_keeps_4px_on_screen_at_every_zoom(self):
		for key, view in self.views():
			for gap in view["gaps"]:
				with self.subTest(view=key, child=gap["child"]):
					self.assertAlmostEqual(gap["start"], 4, delta=1, msg=self.say())
					self.assertAlmostEqual(gap["end"], 4, delta=1, msg=self.say())

	def test_strokes_are_one_and_a_half_px_and_do_not_scale(self):
		for key, view in self.views():
			if view["lines"]:
				with self.subTest(view=key):
					self.assertEqual(view["stroke"], ["1.5", "non-scaling-stroke"], self.say())

	def test_labels_stop_short_of_the_next_tiles_number(self):
		for key, view in self.views():
			with self.subTest(view=key):
				self.assertEqual(view["labelClashes"], [], self.say())

	def test_a_name_keeps_four_letters_before_any_badge_shows(self):
		for key, view in self.views():
			for caption, label in view["labels"].items():
				if any(b["shown"] for b in label["badges"]):
					with self.subTest(view=key, tile=caption):
						self.assertTrue(label["fourLetters"], self.say())

	def test_on_a_phone_the_name_wins_over_the_badge(self):
		for key in ("phone", "phoneLive"):
			labels = self.answer[key]["labels"]
			with self.subTest(view=key):
				self.assertTrue(labels["Compact"]["fourLetters"], self.say())
				self.assertTrue(labels["Value first"]["fourLetters"], self.say())

	def test_the_badges_are_back_when_there_is_room(self):
		for key in ("desktop", "zoomedIn", "phoneZoomedIn"):
			labels = self.answer[key]["labels"]
			with self.subTest(view=key):
				self.assertEqual(
					labels["Compact"]["badges"], [{"label": "Default", "shown": True}], self.say()
				)
				self.assertEqual(
					labels["Value first"]["badges"], [{"label": "New", "shown": True}], self.say()
				)

	def test_the_live_tiles_path_to_the_top_is_lit(self):
		self.assertEqual(
			sorted(self.answer["lit"]),
			sorted([["Stage colour", "With avatars"], ["With avatars", "Compact"]]),
			self.say(),
		)

	def test_deleting_a_parent_says_where_its_branches_go(self):
		self.assertEqual(
			self.answer["askParent"]["branchLine"], "Its 2 branches stay and move up a level.", self.say()
		)
		self.assertEqual(
			self.answer["askOne"]["branchLine"], "Its branch stays and moves up a level.", self.say()
		)
		self.assertEqual(self.answer["askLeaf"]["branchLine"], "", self.say())
		self.assertEqual(
			self.answer["askLeaf"]["message"], "This removes it from Deal card. You can undo right after."
		)

	def test_delete_moves_the_branches_up_and_undo_puts_the_file_back(self):
		deleted = self.answer["deleted"]
		self.assertIn(
			BRANCHES.replace("with-avatars: compact, ", "").replace(": with-avatars", ": compact"),
			deleted["source"],
		)
		self.assertIn(["Stage colour", "Compact"], deleted["pairs"], self.say())
		self.assertEqual(deleted["lines"], 6, self.say())
		self.assertEqual(self.answer["undone"]["source"], HOME, self.say())
		self.assertEqual(self.answer["undone"]["lines"], 7, self.say())

	def test_a_reader_sees_the_same_tree(self):
		self.assertEqual(self.answer["reader"]["lines"], 7, self.say())
		self.assertEqual(self.answer["reader"]["crossings"], [], self.say())

	def test_nothing_failed_in_the_page(self):
		# Chromium's note when a reloaded frame takes the focus without a click: the canvas's own, before branches.
		errors = [e for e in self.answer["errors"] if "focus-without-user-activation" not in e]
		self.assertEqual(errors, [], self.say())
