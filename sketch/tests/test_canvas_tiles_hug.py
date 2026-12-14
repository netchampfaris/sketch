# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Canvas tiles fit their variant, and a variant that draws its own card drops the tile frame.

Two rules, run in a real browser page with the shipped source (`canvas_tiles_hug.mjs` bundles `runtime/variants/lift.ts`
and `layout.ts`; no server is needed):

- A set is self-framed when its drawn content is one outermost element with a background of its own and an edge to it
  (a visible border or a shadow). Several root elements, no background, or a background with no edge keep the frame.
- In a set's grid, each tile is its own size, not the widest option's: the set's box plus the frame's margin, and for a
  self-framed set the card's own box (its shadow bleeds outside the tile). A row's tiles sit left to right with the same
  gap between, share the row's top edge, and the grid is as wide as its widest row. The tile carries the self-framed flag
  so the canvas can draw it without the frame.

Skips when node, Playwright or esbuild (from a built Runtime's node_modules) is absent. A skip is not a pass.
"""

import json
import os
import unittest

import frappe
from frappe.tests import IntegrationTestCase

from sketch.tests import utils

SCRIPT = "canvas_tiles_hug.mjs"
GAP = 48
MARGIN = 16


class TestCanvasTilesHug(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.answer = utils.run_bundled(SCRIPT)

	def test_the_page_ran_without_errors(self):
		self.assertEqual(self.answer["errors"], [])

	def test_one_root_with_a_surface_and_an_edge_is_self_framed(self):
		own = self.answer["own"]
		self.assertEqual(own["card"], "12px", "the radius comes back, so the ring can follow it")
		self.assertIsNotNone(own["shadow"], "a shadow is an edge as much as a border is")

	def test_the_rest_keep_the_frame(self):
		own = self.answer["own"]
		for case in ("borderOnly", "fillOnly", "shadowOnly", "clearBorder", "twoRoots", "none"):
			self.assertIsNone(own[case], case)

	def test_each_tile_is_its_own_size_in_a_row(self):
		tiles = {t["id"]: t for t in self.answer["wide"]["tiles"]}
		# b is the framed one: it keeps the margin. The others are cards and sit at their own box.
		sizes = {"a": (420, 400, 0), "b": (420, 320, MARGIN), "c": (420, 480, 0), "d": (840, 360, 0)}
		x = 0
		for key, (w, h, margin) in sizes.items():
			tile = tiles[key]
			self.assertEqual((tile["x"], tile["w"], tile["h"]), (x, w + margin * 2, h + margin * 2), key)
			self.assertEqual(tile["y"], tiles["a"]["y"], "a row shares its top edge")
			x += tile["w"] + GAP

	def test_the_grid_is_as_wide_as_its_widest_row(self):
		tiles = {t["id"]: t for t in self.answer["wide"]["tiles"]}
		self.assertEqual(self.answer["wide"]["bounds"]["w"], tiles["d"]["x"] + tiles["d"]["w"])
		self.assertEqual(tiles["e"]["x"], 0, "the next row starts at the left again")
		self.assertGreater(tiles["e"]["y"], tiles["a"]["y"])

	def test_a_phone_stacks_tiles_at_their_own_widths(self):
		phone = self.answer["phone"]
		self.assertEqual([t["x"] for t in phone["tiles"]], [0] * 5)
		self.assertEqual(sorted({t["w"] for t in phone["tiles"]}), [320, 420, 420 + 32, 840])
		self.assertEqual(phone["bounds"]["w"], 840)

	def test_a_tile_carries_the_self_framed_flag_of_its_option(self):
		flags = {t["id"]: t["card"] for t in self.answer["wide"]["tiles"]}
		self.assertEqual(flags, {"a": "10px", "b": None, "c": "10px", "d": "10px", "e": "10px"})
