# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""A set whose options all look the same under the canvas's demo values is tried under the prototype's other ones.

Run in a real browser page with the shipped source (`canvas_demo.mjs` bundles `runtime/variants/demo.ts`, `hosts.ts`
and `layout.ts`; no server is needed):

- What is tried, in order: the app-wide states (View as, Role, Data) as declared, then the page's own; one state at a
  time, its values in declared order, the one it has now skipped. A component state (`of`) is not tried.
- The header names the value: "Viewed as Swarali", "Role: Guest".
- A set no page drew is looked for on its page, then as it is on each other page that reaches its file (where a value
  another lens found it under, now this lens's own, draws it; a page the canvas already drew under this lens costs no
  render), then under each value on its page and those pages, at most six renders. Found, the search returns all of it at once: the demo value, the page, and the set's id there.
- Its tiles draw on that page under that value, and only under the lens it was found in: under another, they start over.

Skips when node, Playwright or esbuild (from a built Runtime's node_modules) is absent. A skip is not a pass.
"""

from frappe.tests import IntegrationTestCase

from sketch.tests import utils

SCRIPT = "canvas_demo.mjs"


class TestCanvasDemo(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.answer = utils.run_bundled(SCRIPT)

	def test_the_page_ran_without_errors(self):
		self.assertEqual(self.answer["errors"], [])

	def test_app_wide_states_first_one_at_a_time_skipping_the_current_value(self):
		self.assertEqual(
			self.answer["order"],
			["View as=Swarali", "View as=Guest", "Role=Guest", "Data=Full", "Tab=Two", "Tab=Three"],
		)

	def test_the_header_names_the_value(self):
		self.assertEqual(self.answer["texts"], ["Viewed as Swarali", "Viewed as Swarali", "Role: Guest"])

	def test_a_search_spends_at_most_six_renders_on_demo_values(self):
		self.assertEqual(self.answer["tries"], 6)
		draws = self.answer["nowhere"]["draws"]
		self.assertEqual(
			draws[0], {"path": "/", "around": True, "demo": None}, "its page with dialogs open comes first"
		)
		tried = [(d["demo"], d["path"]) for d in draws[1:]]
		self.assertEqual(
			tried,
			[(demo, path) for demo in ("View as=Swarali", "View as=Guest") for path in ("/", "/b", "/c")],
			"each value on its page, then the other pages that reach its file; those pages as they are were drawn already",
		)
		self.assertEqual(self.answer["nowhere"]["out"], {"how": {"stuck": True}})

	def test_found_under_a_demo_value_returns_all_of_it(self):
		found = self.answer["found"]
		self.assertEqual(found["draws"][-1], {"path": "/b", "around": False, "demo": "View as=Guest"})
		out = found["out"]
		self.assertEqual(out["demo"], {"id": "::view-as", "label": "View as", "value": "Guest"})
		self.assertEqual(out["left"], 1, "what is left of six for the demo values tried on its options")
		self.assertEqual(out["at"], "/b")
		self.assertEqual(out["drawn"], {"at": "/b", "key": "guest-home", "label": "Guest home"})
		self.assertEqual(out["meta"]["id"], "/b::guest-home")

	def test_its_tiles_draw_there_under_that_lens_only(self):
		found = self.answer["tiles"]["found"]
		self.assertEqual({t["setRef"] for t in found}, {"/b::guest-home"})
		self.assertEqual({t["at"] for t in found}, {"/b"})
		self.assertTrue(
			all(t["cacheId"].endswith("|::view-as=Guest") for t in found),
			"a drawing under the value is its own",
		)
		other = self.answer["tiles"]["other"]
		self.assertEqual({t["setRef"] for t in other}, {"::guest-home"}, "another lens has found nothing yet")
		self.assertEqual({t["at"] for t in other}, {None})

	def test_under_the_lens_it_was_found_with_it_draws_on_the_other_page_as_is(self):
		as_found = self.answer["asFound"]
		self.assertEqual(
			as_found["draws"],
			[{"path": "/", "around": True, "demo": None}, {"path": "/b", "around": False, "demo": None}],
		)
		self.assertEqual(as_found["out"]["at"], "/b")
		self.assertNotIn("demo", as_found["out"])

	def test_a_page_the_canvas_already_drew_under_this_lens_answers_without_a_render(self):
		known = self.answer["known"]
		self.assertEqual(known["draws"], [{"path": "/", "around": True, "demo": None}])
		self.assertEqual(known["out"]["at"], "/b")
