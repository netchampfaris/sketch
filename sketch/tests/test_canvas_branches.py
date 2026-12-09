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

# A set's story: ten options and no branches; then three takes on option 3; then two takes on option 8 and, between
# them in time, an unrelated option 14. Option 3 is the first parent, option 8 the second, and 14 ends the rest.
STORY_SIZES = ["w-64 h-24", "w-56 h-32", "w-72 h-24"]
STORY_KEYS = [f"s{i}" for i in range(1, 11)]
STORY_TAKES_ON_3 = ["s11", "s12", "s13"]
STORY_3_KEYS = [*STORY_KEYS, *STORY_TAKES_ON_3, "s14", "s15", "s16"]


def story_size(key: str) -> str:
	return STORY_SIZES[int(key[1:]) % 3]


def story(name: str, keys: list[str], branches: str | None) -> str:
	return page(name, keys, branches, size=story_size)


# Too tall to read whole: option 2 is a take on option 1, and the newest, 12, ends the rest far below the fold.
TALL = page("Tall", [f"t{i}" for i in range(1, 13)], "t2: t1", size=lambda k: "w-64 h-64")

STORY_1 = story("Story 1", STORY_KEYS, None)
STORY_2 = story("Story 2", [*STORY_KEYS, *STORY_TAKES_ON_3], "s11: s3, s12: s3, s13: s3")
STORY_3 = story("Story 3", STORY_3_KEYS, "s11: s3, s12: s3, s13: s3, s15: s8, s16: s8")

# A teammate's two takes on the flat set: both New to the owner until their tile is clicked.
FLAT_TAKES = {
	name: f'<variant set="Layout" name="{name}" />\n<template>\n  <div class=\'w-64 h-24 rounded border p-3\'>{name}</div>\n</template>\n'
	for name in ("Tight", "Airy")
}

ROUTES = [
	("/", "Home"),
	("/many", "Many"),
	("/flat", "Flat"),
	("/story-1", "Story1"),
	("/story-2", "Story2"),
	("/story-3", "Story3"),
	("/small", "Small"),
	("/tall", "Tall"),
]
TREE = {
	"src/App.vue": "<script setup>\nimport { RouterView } from 'vue-router'\n</script>\n\n<template>\n  <RouterView />\n</template>\n",
	"src/pages/Home.vue": HOME_BEFORE,
	"src/pages/Many.vue": MANY,
	"src/pages/Flat.vue": page("Layout", ["compact", "detailed", "timeline"]),
	"src/pages/Story1.vue": STORY_1,
	"src/pages/Story2.vue": STORY_2,
	"src/pages/Story3.vue": STORY_3,
	"src/pages/Small.vue": page("Pair", ["one", "two", "three"], "two: one", size=lambda k: "w-64 h-24"),
	"src/pages/Tall.vue": TALL,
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


def in_room(b: dict, room: dict) -> bool:
	"""A card wholly in the room the view leaves on screen (1px of rounding either way)."""
	return (
		b["x"] >= room["x"] - 1
		and b["r"] <= room["r"] + 1
		and b["top"] >= room["y"] - 1
		and b["b"] <= room["b"] + 1
	)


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
					{
						"files": [
							{"path": "src/variants/@d2tbred/value-first.vue", "content": VALUE_FIRST},
							*(
								{"path": f"src/variants/@d2tbred/{name.lower()}.vue", "content": body}
								for name, body in FLAT_TAKES.items()
							),
						]
					},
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

	def test_lines_of_different_families_never_touch(self):
		for key, view in self.views():
			with self.subTest(view=key):
				self.assertEqual(view["lineTouches"], [], self.say())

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

	# ---- Two zones: the rest on the left, parents and their trees on the right.

	def zones(self, view):
		"""(rest, tree) captions of a view: the tree is every tile a line touches."""
		tree = {c for pair in view["pairs"] for c in pair}
		return [c for c in view["boxes"] if c not in tree], tree

	def test_the_rest_stands_left_of_the_trees_with_a_clear_gap(self):
		for key in ("desktop", "story2", "story3", "phone", "phoneStory3", "deletedTop"):
			view = self.answer[key]
			rest, tree = self.zones(view)
			if not rest:
				continue
			with self.subTest(view=key):
				boxes = view["boxes"]
				gap = min(boxes[t]["x"] for t in tree) - max(boxes[c]["r"] for c in rest)
				# Two tile gaps between the zones, less what the cards' own margin takes off on screen.
				self.assertGreaterEqual(gap, 2 * 48 * view["zoom"] / 100 - 1, self.say())

	def test_the_rest_reads_in_the_order_it_was_made_and_wraps_like_the_grid(self):
		for key in ("story3", "phoneStory3"):
			view = self.answer[key]
			rest, _ = self.zones(view)
			boxes = view["boxes"]
			with self.subTest(view=key):
				reading = sorted(rest, key=lambda c: (round(boxes[c]["y"]), boxes[c]["x"]))
				self.assertEqual(reading, sorted(rest, key=lambda c: boxes[c]["n"]), self.say())
				self.assertEqual(reading[-1], "S14", self.say())
		story1 = self.answer["story1"]
		self.assertEqual(story1["lines"], 0, self.say())

	def test_parents_stand_in_the_order_each_got_its_first_branch(self):
		for key in ("story3", "phoneStory3"):
			view = self.answer[key]
			boxes = view["boxes"]
			with self.subTest(view=key):
				self.assertLess(boxes["S3"]["x"], boxes["S8"]["x"], self.say())
				self.assertEqual(round(boxes["S3"]["top"]), round(boxes["S8"]["top"]), self.say())
				rest, _ = self.zones(view)
				# Top edges level with the rest's first row.
				self.assertEqual(
					round(boxes["S3"]["top"]), round(min(boxes[c]["top"] for c in rest)), self.say()
				)

	def test_an_option_that_gets_its_first_branch_leaves_the_rest(self):
		rest2, tree2 = self.zones(self.answer["story2"])
		self.assertIn("S3", tree2, self.say())
		self.assertEqual(rest2, ["S1", "S2", "S4", "S5", "S6", "S7", "S8", "S9", "S10"], self.say())
		rest3, tree3 = self.zones(self.answer["story3"])
		self.assertIn("S8", tree3, self.say())
		self.assertNotIn("S8", rest3, self.say())

	def test_deleting_a_top_level_parent_sends_each_branch_where_it_belongs(self):
		view = self.answer["deletedTop"]
		rest, _ = self.zones(view)
		# With avatars and Value first keep their own branches: parents now. The long one has none: it joins the rest.
		self.assertIn(["Stage colour", "With avatars"], view["pairs"], self.say())
		self.assertIn(["Value tight", "Value first"], view["pairs"], self.say())
		self.assertNotIn("Compact", view["boxes"], self.say())
		self.assertIn("Squeezed into one line for dense boards with every field kept", rest, self.say())
		self.assertEqual(self.answer["undoneTop"]["source"], HOME, self.say())

	# ---- Opening: the whole canvas when it reads at 50% or more. Else 50%, from the top-left, moved only as far as shows
	# the newest option whole: right for a family on the right, down for one below the fold, not at all when in view.

	OPENINGS = (
		"desktop",
		"story2",
		"story3",
		"small",
		"tall",
		"many",
		"phone",
		"phoneStory2",
		"phoneStory3",
		"phoneTall",
		"phoneMany",
	)

	def room(self, view):
		"""The screen less the title pill, the toolbar and zoom pill, the panel and the usual padding."""
		w, h = view["window"]["w"], view["window"]["h"]
		side = 16 if w < 640 else 32
		return {"x": side, "y": 60, "r": w - (0 if w < 640 else 312) - side, "b": h - 64}

	def test_a_tree_opens_whole_or_at_half_with_its_newest_option_whole_in_view(self):
		for key in self.OPENINGS:
			view = self.answer[key]
			boxes, room = view["boxes"], self.room(view)
			# The card with its name row above and its "by …" row under it.
			whole = lambda b: {**b, "b": b["b"] + 32}  # noqa: E731
			with self.subTest(view=key):
				self.assertGreaterEqual(view["zoom"], 50, self.say())
				self.assertTrue(in_room(whole(max(boxes.values(), key=lambda b: b["n"])), room), self.say())
				if view["zoom"] > 50:
					self.assertTrue(all(in_room(whole(b), room) for b in boxes.values()), self.say())

	def test_a_tree_whose_newest_is_in_view_opens_at_the_top_left(self):
		view = self.answer["story2"]
		self.assertEqual(view["zoom"], 50, self.say())
		self.assertEqual((round(view["view"]["x"]), round(view["view"]["y"])), (32, 60), self.say())

	def test_a_family_on_the_right_moves_the_view_right_only(self):
		for key, side in (("story3", 32), ("phoneStory2", 16), ("phoneStory3", 16)):
			view = self.answer[key]
			with self.subTest(view=key):
				self.assertEqual(view["zoom"], 50, self.say())
				self.assertLess(view["view"]["x"], side - 1, self.say())
				self.assertEqual(round(view["view"]["y"]), 60, self.say())

	def test_an_option_below_the_fold_moves_the_view_down_only(self):
		for key, side in (("tall", 32), ("phoneTall", 16)):
			view = self.answer[key]
			with self.subTest(view=key):
				self.assertEqual(view["zoom"], 50, self.say())
				self.assertEqual(round(view["view"]["x"]), side, self.say())
				self.assertLess(view["view"]["y"], 59, self.say())

	def test_nothing_sits_under_the_chrome_as_a_canvas_opens(self):
		# The title pill, the toolbar and the zoom pill. A canvas wider than the room runs on under the panel, as any does.
		for key in (*self.OPENINGS, "story1", "flat"):
			with self.subTest(view=key):
				under = [c for c in self.answer[key]["covered"] if c["by"] != "panel"]
				self.assertEqual(under, [], self.say())

	# ---- The rest wraps as the set's own grid would in the same window.

	def test_the_rest_wraps_at_the_flat_grids_column_count(self):
		def columns(view, captions):
			rows = {}
			for c in captions:
				rows.setdefault(round(view["boxes"][c]["top"]), []).append(c)
			return max(len(r) for r in rows.values())

		flat = self.answer["flat"]
		grid = columns(flat, list(flat["boxes"]))
		self.assertGreaterEqual(grid, 2, self.say())
		for key, want in (
			("story2", grid),
			("story3", grid),
			("tall", grid),
			("phoneStory3", 1),
			("phoneTall", 1),
		):
			view = self.answer[key]
			rest, _ = self.zones(view)
			with self.subTest(view=key):
				self.assertEqual(columns(view, rest), want, self.say())

	def test_a_tree_that_reads_whole_opens_whole(self):
		small = self.answer["small"]
		self.assertGreater(small["zoom"], 50, self.say())
		self.assertEqual(small["pairs"], [["Two", "One"]], self.say())

	def test_numbers_on_the_lit_path_keep_their_colour(self):
		colors = {b["color"] for b in self.answer["litView"]["boxes"].values()}
		self.assertEqual(len(colors), 1, self.say())

	# ---- New goes when its tile is clicked, on a tree and on a flat set.

	def test_clicking_a_tile_takes_its_new_badge_away(self):
		self.assertEqual(self.answer["clickedNew"], [], self.say())
		flat = self.answer["flatClicked"]
		self.assertEqual(flat["Tight"]["badges"], [], self.say())
		self.assertEqual(flat["Airy"]["badges"], [{"label": "New", "shown": True}], self.say())

	def test_a_clicked_tiles_new_stays_gone_through_reloads_of_the_frame(self):
		self.assertEqual(self.answer["newAfterReload"], [], self.say())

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
		# A screen reader reads both lines, as it reads a leaf's one.
		self.assertIn("Its 2 branches stay and move up a level.", self.answer["askParent"]["described"], self.say())
		self.assertIn("This removes it from", self.answer["askParent"]["described"], self.say())
		self.assertIn("This removes it from", self.answer["askLeaf"]["described"], self.say())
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
