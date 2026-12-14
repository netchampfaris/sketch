# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""A set whose own box looks the same in every option zooms its tiles to what changes elsewhere on the page.

Run in a real browser page with the shipped source (`canvas_zoom.mjs` bundles `runtime/variants/zoom.ts` and
`layout.ts`; no server is needed). Each case draws a set's options as small pages around one switch that looks the same
in all of them, and asks `zoomOf` for the box every tile shows:

- A change in one spot gives a crop around it, smaller than the page.
- A row added higher up crops to that row: the content below it only slid, and does not widen the crop.
- A change under an opaque dialog does not show, so it does not count.
- A change over more than half the page is the whole page.
- What moves by itself (the first option drawn twice differs) never counts.
- A wide crop gets only the columns that fit at full size; a set that is not zoomed keeps its 400px rule.
- A set outside every page tries the other pages in order (`drawElsewhere` in hosts.ts) and takes the first where
  something differs. A page where nothing differs, its second drawing fails, or its own box differs is passed over (the
  last without the second drawing); a canvas that closes stops it; no page that differs gives none.

Skips when node, Playwright or esbuild (from a built Runtime's node_modules) is absent. A skip is not a pass.
"""

import json
import unittest

from frappe.tests import IntegrationTestCase

from sketch.tests import utils
from sketch.tests.test_canvas_tiles_hug import bundle_inputs

SCRIPT = "canvas_zoom.mjs"
GAP = 48
PAD = 32
VIEW = 1066


def contains(crop: dict, box: dict) -> bool:
	return (
		crop["x"] <= box["x"]
		and crop["y"] <= box["y"]
		and box["x"] + box["w"] <= crop["x"] + crop["w"]
		and box["y"] + box["h"] <= crop["y"] + crop["h"]
	)


class TestCanvasZoom(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		reason = utils.node_reason()
		inputs = bundle_inputs()
		if reason is None and inputs is None:
			reason = (
				"esbuild is not installed under runtime/versions/*/node_modules; run runtime/build-all.sh"
			)

		if reason:
			raise unittest.SkipTest(reason)

		entry = utils.playwright_entry(utils.playwright_root())
		run = utils.run_node(SCRIPT, entry, *inputs)
		if run.returncode:
			raise AssertionError(f"{SCRIPT} failed: {run.stderr[-1500:]}")

		cls.answer = json.loads(run.stdout.strip().splitlines()[-1])
		cls.crops = cls.answer["crops"]
		cls.page = cls.answer["page"]

	def test_the_page_ran_without_errors(self):
		self.assertEqual(self.answer["errors"], [])

	def test_a_change_in_one_spot_crops_around_it(self):
		case = self.crops["spot"]
		crop = case["crop"]
		self.assertIsNotNone(crop)
		self.assertTrue(contains(crop, case["spot"]), "the crop holds what changed")
		self.assertLess(
			crop["w"] * crop["h"], self.page["w"] * self.page["h"] / 2, "and is smaller than the page"
		)

	def test_content_that_only_slid_does_not_widen_the_crop(self):
		case = self.crops["slide"]
		crop = case["crop"]
		self.assertIsNotNone(crop)
		self.assertTrue(contains(crop, case["banner"]), "the new row is in the crop")
		last_row = case["banner"]["y"] + case["banner"]["h"] + 19 * 28
		self.assertLess(crop["y"] + crop["h"], last_row, "the rows below it only moved down")

	def test_a_change_under_an_opaque_dialog_does_not_count(self):
		self.assertIsNone(self.crops["covered"]["crop"])
		self.assertIsNotNone(self.crops["uncovered"]["crop"], "the same change with no dialog over it does")

	def test_a_change_over_most_of_the_page_is_the_whole_page(self):
		self.assertEqual(self.crops["most"]["crop"], {"x": 0, "y": 0, **self.page})

	def test_what_moves_by_itself_never_counts(self):
		clock = {"x": 1040, "y": 740, "w": 1, "h": 1}
		self.assertFalse(
			contains(self.crops["ticking"]["crop"], clock), "the clock ticked between the first two draws"
		)
		self.assertTrue(
			contains(self.crops["still"]["crop"], clock), "drawn the same twice, the clock is a change"
		)
		self.assertEqual(self.crops["ticking"]["crop"], self.crops["spot"]["crop"])

	def test_a_wide_crop_gets_only_the_columns_that_fit(self):
		wide = self.answer["layouts"]["wide"]
		self.assertEqual(wide["xs"], [0, 0, 0], "a 680px crop in a 1066px view is one column")
		self.assertEqual(wide["z"], 1, "at full size")

	def test_a_narrow_crop_fills_the_row(self):
		narrow = self.answer["layouts"]["narrow"]
		self.assertEqual(narrow["xs"], [0, 300 + GAP, 2 * (300 + GAP)])
		self.assertLessEqual(narrow["xs"][-1] + 300, VIEW - PAD * 2)
		self.assertEqual(narrow["z"], 1)

	def test_a_set_that_is_not_zoomed_keeps_its_columns(self):
		self.assertEqual(len(set(self.answer["layouts"]["unzoomed"]["xs"])), round(VIEW / 400))

	def test_the_first_other_page_that_differs_is_chosen(self):
		second = self.answer["searches"]["second"]
		self.assertEqual(second["at"], "/changes")
		self.assertEqual(second["zoom"], self.crops["spot"]["crop"])

	def test_a_page_whose_second_drawing_failed_is_passed_over(self):
		self.assertEqual(self.answer["searches"]["failed"]["at"], "/changes")

	def test_a_page_whose_own_box_differs_is_passed_over_without_drawing_again(self):
		own = self.answer["searches"]["own"]
		self.assertEqual(own["at"], "/changes")
		self.assertEqual([d for d in own["draws"] if d.startswith("/own")], ["/own:a", "/own:b"])

	def test_a_canvas_that_closes_stops_the_search(self):
		self.assertEqual(self.answer["searches"]["closed"]["at"], "closed")

	def test_no_page_that_differs_gives_none(self):
		none = self.answer["searches"]["none"]
		self.assertIsNone(none["at"])
		self.assertEqual(
			none["draws"], ["/same:a", "/same:b", "/same:a"], "each option, then the first again"
		)
