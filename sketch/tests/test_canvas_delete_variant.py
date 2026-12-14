# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Delete variant on the canvas, in a real browser: the tile menu and the Delete key ask first, then the option goes.

`canvas_delete_variant.mjs` drives the owner's Viewer: the menu's Delete variant and Delete on the live tile open the
same confirm, Escape and a click outside cancel it, and Delete removes the option from its file with an Undo. The ring
lands on the option that took its place. The key does nothing while the person types, holds a modifier or a tool, or
has a menu or dialog open. An invited editor, a reader and a Guest are offered nothing on the owner's options.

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

from sketch import api, versions
from sketch.mcp import tools
from sketch.tests import utils
from sketch.tests.test_viewer_api import open_session
from sketch.viewer import SHELL_HTML

SCRIPT = "canvas_delete_variant.mjs"
LONG = "a-very-long-option-name-that-keeps-going-and-going-so-the-dialog-title-has-to-wrap"

CONTROLS = """<script setup>
import { ref } from 'vue'
import { Button, Dialog, Dropdown } from 'frappe-ui'
const open = ref(false)
</script>

<template>
  <div class="flex flex-col gap-2 p-2">
    <span data-testid="plain" class="text-p-sm">Plain text</span>
    <input data-testid="field" class="border" placeholder="Type here" />
    <textarea data-testid="area" class="border" />
    <div data-testid="editable" contenteditable="true" class="border">Edit me</div>
    <div class="flex gap-2">
      <Button data-testid="open-dialog" label="Open dialog" @click="open = true" />
      <Dropdown :options="[{ label: 'One' }]"><Button data-testid="open-menu" label="Menu" /></Dropdown>
    </div>
    <Dialog v-model:open="open" title="Page dialog" message="The page's own dialog." />
  </div>
</template>
"""


def slot(key: str, words: str) -> str:
	return f"      <template #{key}>\n        <div class='w-80'><p>{words}</p><Controls /></div>\n      </template>\n"


def page(name: str, slots: list[tuple[str, str]], extra: str = "") -> str:
	return (
		"<script setup>\nimport { Variants } from 'sketch:variants'\nimport Controls from '../components/Controls.vue'\n"
		f"{extra}</script>\n\n<template>\n  <div class='p-8'>\n    <Variants name='{name}'>\n"
		+ "".join(slot(k, w) for k, w in slots)
		+ "    </Variants>\n  </div>\n</template>\n"
	)


CARD = (
	"<script setup>\nimport { Variants } from 'sketch:variants'\nimport Controls from './Controls.vue'\n</script>\n\n"
	"<template>\n  <Variants name='Card'>\n"
	+ slot("filled", "Filled")
	+ slot("outline", "Outline")
	+ slot("ghost", "Ghost")
	+ "  </Variants>\n</template>\n"
)

DENSE = (
	'<variant set="Grid" name="Dense" />\n'
	"<template>\n  <div class='w-80'><p>Dense</p><span data-testid='plain'>Plain text</span></div>\n</template>\n"
)

ROUTES = [("/", "Home"), ("/many", "Many"), ("/cards", "Cards"), ("/two", "Two")]
TREE = {
	"src/App.vue": "<script setup>\nimport { RouterView } from 'vue-router'\n</script>\n\n<template>\n  <RouterView />\n</template>\n",
	"src/components/Controls.vue": CONTROLS,
	"src/components/Card.vue": CARD,
	"src/pages/Home.vue": page(
		"Spend summary", [("totals", "Totals"), ("bars", "Bars"), ("timeline", "Timeline"), (LONG, "Long")]
	),
	"src/pages/Many.vue": page("Grid", [(f"option-{i}", f"Option {i}") for i in range(1, 12)]),
	"src/pages/Cards.vue": (
		"<script setup>\nimport Card from '../components/Card.vue'\n</script>\n\n"
		"<template>\n  <div class='flex gap-4 p-8'>\n    <Card v-for='n in 3' :key='n' />\n  </div>\n</template>\n"
	),
	"src/pages/Two.vue": page("Layout", [("compact", "Compact"), ("roomy", "Roomy")]),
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


class TestDeleteVariantOnTheCanvas(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()

		reason = utils.node_reason() or utils.webserver_reason()
		if not reason and not os.path.isfile(frappe.get_app_path("sketch", *SHELL_HTML)):
			reason = "the frontend is not built, so there is no shell page"
		if reason:
			raise unittest.SkipTest(reason)

		cls.owner = utils.make_user("cnvdel", "d2tcnvdel")
		cls.addClassCleanup(utils.drop_user, cls.owner)
		cls.editor = utils.make_user("cnvdeled", "d2tcnvdeled")
		cls.addClassCleanup(utils.drop_user, cls.editor)
		cls.reader = utils.make_user("cnvdelrd", "d2tcnvdelrd")
		cls.addClassCleanup(utils.drop_user, cls.reader)
		cls.doc = utils.make_prototype(cls.owner, "d2t-canvas-delete", files=TREE, is_public=True)
		cls.addClassCleanup(utils.drop_prototype, cls.doc.name)
		versions.record_created(cls.doc, "Created")
		with set_user(cls.owner):
			api.invite_editor(cls.doc.slug, utils.username_of(cls.editor))
		# The editor's agent adds an option to Grid: a file of its own, which goes through the same confirm.
		ref = f"{utils.username_of(cls.owner)}/{cls.doc.slug}"
		folder = f"src/variants/@{utils.username_of(cls.editor)}/"
		with set_user(cls.editor):
			for tool, args in (
				("write_files", {"files": [{"path": folder + "dense.vue", "content": DENSE}]}),
				("commit", {"prompt": "Add a dense grid"}),
			):
				reply = tools.call_tool(tool, {"prototype": ref, **args})
				assert not reply["isError"], reply["content"][0]["text"]
		frappe.db.commit()

		owner_sid, csrf = open_session(cls.owner)
		cls.addClassCleanup(delete_session, owner_sid)
		editor_sid, _ = open_session(cls.editor)
		cls.addClassCleanup(delete_session, editor_sid)
		reader_sid, _ = open_session(cls.reader)
		cls.addClassCleanup(delete_session, reader_sid)
		shots = os.environ.get("SKETCH_SHOTS") or tempfile.mkdtemp(prefix="sketch-delete-")
		os.makedirs(shots, exist_ok=True)

		viewer = f"/u/{utils.username_of(cls.owner)}/{cls.doc.slug}"
		entry = f"{utils.playwright_root()}/playwright/index.mjs"
		run = utils.run_node(
			SCRIPT,
			entry,
			utils.site_host(),
			str(utils.webserver_port()),
			viewer,
			cls.doc.slug,
			cls.doc.name,
			owner_sid,
			csrf,
			editor_sid,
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

	def test_the_menu_offers_delete_variant_last(self):
		self.assertEqual(self.answer["ownerMenu"][-1], "Delete variant", self.say())

	def test_the_confirm_names_the_option_the_set_and_its_comments(self):
		d = self.answer["withComments"]
		self.assertEqual(self.answer["threadMade"], 200, self.say())
		self.assertEqual(d["title"], "Delete “Bars”?", self.say())
		self.assertEqual(
			d["message"],
			"This removes it from Spend summary. You can undo right after. 1 comment on Bars will be marked resolved.",
			self.say(),
		)
		self.assertEqual(
			self.answer["plain"]["message"], "This removes it from Spend summary. You can undo right after."
		)

	def test_cancel_has_the_focus_and_no_control_is_32px(self):
		for d in (
			self.answer["withComments"],
			self.answer["plain"],
			self.answer["longLabel"],
			self.answer["phoneDialog"],
		):
			self.assertEqual(d["focused"], "Cancel", self.say())
			self.assertEqual([b["label"] for b in d["buttons"]], ["Cancel", "Delete"], self.say())
			self.assertTrue(all(b["h"] == 28 for b in d["buttons"]), self.say())

	def test_escape_and_a_click_outside_cancel(self):
		self.assertTrue(self.answer["escapeCancels"], self.say())
		self.assertTrue(self.answer["outsideCancels"], self.say())
		self.assertTrue(self.answer["untouched"], self.say())

	def test_delete_and_backspace_ask_with_the_focus_in_the_frame_or_the_shell(self):
		self.assertEqual(self.answer["keyInFrame"], "confirm", self.say())
		self.assertEqual(self.answer["backspaceInFrame"], "confirm", self.say())
		self.assertEqual(self.answer["keyInShell"], "confirm", self.say())

	def test_the_key_never_fires_while_typing_with_a_modifier_a_tool_or_a_layer_open(self):
		self.assertTrue(self.answer["toolPicked"], self.say())
		for case in ("inInput", "inTextarea", "inEditable", "shellMenu", "toolInHand"):
			self.assertEqual(self.answer[case], "", f"{case}\n{self.say()}")
		for case in ("pageDialog", "pageMenu"):
			self.assertNotEqual(self.answer[case], "confirm", f"{case}\n{self.say()}")
		self.assertEqual(set(self.answer["withModifier"].values()), {""}, self.say())
		self.assertTrue(self.answer["untouchedAfterNever"], self.say())

	def test_delete_removes_the_option_and_rings_the_next(self):
		d = self.answer["deleted"]
		self.assertEqual(self.answer["loadingShown"], "true", self.say())
		self.assertEqual(self.answer["posts"], 1, "a second press while saving does nothing")
		self.assertTrue(self.answer["openWhileSaving"], "Escape does not close it while it saves")
		self.assertIn("Deleted Bars", " ".join(d["toasts"]), self.say())
		self.assertIn("Undo", " ".join(d["toasts"]), self.say())
		self.assertNotIn("Bars", d["captions"], self.say())
		self.assertNotIn("#bars", d["source"], self.say())
		self.assertEqual(d["live"], "Timeline", self.say())

	def test_undo_brings_it_back_in_its_place_and_rings_it(self):
		u = self.answer["undone"]
		self.assertIn("Restored Bars", " ".join(u["toasts"]), self.say())
		self.assertEqual(u["captions"], self.answer["captions"], self.say())
		self.assertEqual(u["live"], "Bars", self.say())
		self.assertEqual(u["source"], TREE["src/pages/Home.vue"], self.say())

	def test_the_last_rings_the_one_before_and_the_default_hands_on(self):
		self.assertEqual(self.answer["lastGone"]["live"], "Timeline", self.say())
		gone = self.answer["defaultGone"]
		self.assertEqual(gone["captions"], ["Bars", "Timeline"], self.say())
		self.assertEqual(gone["live"], "Bars", self.say())
		self.assertNotIn("default=", gone["source"], self.say())

	def test_a_long_name_truncates_on_one_line(self):
		d = self.answer["longLabel"]
		self.assertIn("A very long option name", d["title"], self.say())
		self.assertFalse(d["titleOverflows"] or d["dialogOverflows"], self.say())
		# One line: only the name truncates, the closing quote and mark stay in the dialog, and the dialog is named in full.
		self.assertEqual(d["titleLines"], 1, self.say())
		self.assertTrue(d["nameTruncated"], self.say())
		self.assertTrue(d["tailInside"], self.say())
		self.assertGreaterEqual(d["closeGap"], 12, "the title keeps 12px clear of the close button")
		self.assertEqual(
			d["accessibleName"],
			"Delete \u201cA very long option name that keeps going and going so the dialog title has to wrap\u201d?",
			self.say(),
		)

	def test_a_short_name_is_whole_on_one_line(self):
		for case in ("plain", "withComments", "phoneDialog"):
			d = self.answer[case]
			with self.subTest(case=case):
				self.assertEqual(
					(d["titleLines"], d["nameTruncated"], d["tailInside"]), (1, False, True), self.say()
				)
				self.assertEqual(d["accessibleName"], d["title"], self.say())

	def test_ten_options_lose_one_from_the_middle(self):
		m = self.answer["many"]
		self.assertEqual(len(m["captions"]), 11, self.say())  # 11 slots and a teammate's option, one gone
		self.assertNotIn("Option 5", m["captions"], self.say())
		self.assertEqual(m["live"], "Option 6", self.say())

	def test_a_repeated_card_has_one_tag(self):
		c = self.answer["cards"]
		self.assertNotIn("#outline", c["source"], self.say())
		self.assertNotIn("Outline", c["captions"], self.say())

	def test_two_down_to_one_offers_no_more_delete(self):
		self.assertNotIn("Delete variant", self.answer["oneLeftMenu"], self.say())
		self.assertEqual(self.answer["oneLeftKey"], "", self.say())
		self.assertIn("<Variants name='Layout'>", self.answer["twoSource"], self.say())
		self.assertNotIn("#roomy", self.answer["twoSource"], self.say())

	def test_a_failure_says_why(self):
		self.assertIn(
			"Couldn't delete this variant. Spend summary is busy.",
			self.answer["refused"]["toasts"][0],
			self.say(),
		)
		self.assertIn(
			"Couldn't delete this variant. Check your connection and try again.",
			self.answer["offline"]["toasts"][0],
			self.say(),
		)
		self.assertTrue(self.answer["refused"]["closed"] and self.answer["offline"]["closed"], self.say())

	def test_a_delete_while_another_change_saves_says_why(self):
		self.assertIn(
			"Couldn't delete this variant. Another change is still saving.",
			" ".join(self.answer["stillSaving"]["toasts"]),
			self.say(),
		)
		self.assertTrue(self.answer["stillSaving"]["closed"], self.say())

	def test_the_menu_path_works_at_phone_width(self):
		self.assertEqual(self.answer["phoneMenu"][-1], "Delete variant", self.say())
		self.assertEqual(self.answer["phoneDialog"]["title"], "Delete “Option 1”?", self.say())

	def test_an_editor_deletes_their_own_variant_after_the_same_confirm(self):
		own = self.answer["editorOwn"]
		self.assertEqual(own["menu"][-1], "Delete variant", self.say())
		self.assertEqual(own["dialog"]["title"], "Delete \u201cDense\u201d?", self.say())
		self.assertEqual(
			own["dialog"]["message"], "This removes it from Grid. You can undo right after.", self.say()
		)
		self.assertIn("Deleted Dense", " ".join(own["toasts"]), self.say())
		self.assertNotIn("Dense", own["captions"], self.say())
		self.assertIn("Restored Dense", " ".join(own["undone"]), self.say())
		self.assertIn("Dense", own["capsBack"], self.say())

	def test_the_owner_is_offered_delete_on_a_teammates_variant(self):
		self.assertEqual(self.answer["ownerOnTeammate"][-1], "Delete variant", self.say())

	def test_nobody_else_may_delete_the_owners_options(self):
		for who in ("editor", "reader", "guest"):
			self.assertIn("Open page", self.answer[who]["menu"], f"{who}\n{self.say()}")
			self.assertNotIn("Delete variant", self.answer[who]["menu"], f"{who}\n{self.say()}")
			self.assertEqual(self.answer[who]["key"], "", f"{who}\n{self.say()}")
