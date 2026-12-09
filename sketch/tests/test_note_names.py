# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""A note is named after the component that wrote its element, in a real browser.

A plain wrapper (`Section`: a heading, then its slot) renders the cards the page passes into it. A note on a card's words
used to be named "Section", the component it rendered inside; the page wrote it, so now it is named after the page, in
the saved note, the notes list and the prompt. The Section's own heading is still the Section's.

`note_names.mjs` drives the page. Skips when node, Playwright, the web server or the built shell is absent. A skip is
not a pass.
"""

import json
import os
import unittest

import frappe
from frappe.sessions import delete_session
from frappe.tests import IntegrationTestCase

from sketch import annotations
from sketch.tests import utils
from sketch.tests.test_viewer_api import open_session
from sketch.viewer import SHELL_HTML

SCRIPT = "note_names.mjs"

SECTION = """<script setup lang="ts">
defineProps<{ title: string }>()
</script>

<template>
  <section class="rounded-lg border border-outline-gray-2 bg-surface-white p-5">
    <h2 class="text-lg font-semibold text-ink-gray-9">{{ title }}</h2>
    <div class="mt-4">
      <slot />
    </div>
  </section>
</template>
"""

CASES = """<script setup lang="ts">
import { ref } from 'vue'
import { Button, Dialog } from 'frappe-ui'
import Section from '../components/Section.vue'

const cards = ['Quarterly plan', 'Brand refresh', 'Support macros']
const share = ref(false)
</script>

<template>
  <div class="mx-auto max-w-3xl p-8">
    <Button class="mb-4" label="Share" @click="share = true" />
    <Dialog v-model="share" title="Share board" :actions="[{ label: 'Send', variant: 'solid' }]" />
    <Section title="Cards">
      <div class="grid grid-cols-3 gap-3">
        <div v-for="c in cards" :key="c" class="rounded border border-outline-gray-2 p-3">
          <p class="text-base font-medium text-ink-gray-9">{{ c }}</p>
          <Button v-if="c === 'Brand refresh'" class="mt-2" label="Open board" />
        </div>
      </div>
    </Section>
  </div>
</template>
"""

APP = (
	"<script setup lang='ts'>\nimport { RouterView } from 'vue-router'\n</script>\n\n"
	"<template>\n  <div class='min-h-screen w-full bg-surface-base text-ink-gray-8'>\n"
	"    <RouterView />\n  </div>\n</template>\n"
)
ROUTER = (
	"import type { RouteRecordRaw } from 'vue-router'\nimport Cases from './pages/Cases.vue'\n\n"
	"const routes: RouteRecordRaw[] = [{ path: '/', name: 'Cases', component: Cases, meta: { title: 'Cases' } }]\n\n"
	"export default routes\n"
)
TREE = {
	"src/App.vue": APP,
	"src/router.ts": ROUTER,
	"src/pages/Cases.vue": CASES,
	"src/components/Section.vue": SECTION,
}


class TestNoteNames(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()

		reason = utils.node_reason() or utils.webserver_reason()
		if not reason and not os.path.isfile(frappe.get_app_path("sketch", *SHELL_HTML)):
			reason = "the frontend is not built, so there is no shell page"
		if reason:
			raise unittest.SkipTest(reason)

		cls.owner = utils.make_user("notenames", "d2tnotenames")
		cls.addClassCleanup(utils.drop_user, cls.owner)
		cls.doc = utils.make_prototype(cls.owner, "d2t-note-names", files=TREE)
		cls.addClassCleanup(utils.drop_prototype, cls.doc.name)
		frappe.db.commit()

		sid, _ = open_session(cls.owner)
		cls.addClassCleanup(delete_session, sid)
		entry = f"{utils.playwright_root()}/playwright/index.mjs"
		viewer = f"/u/{utils.username_of(cls.owner)}/{cls.doc.slug}"
		args = [entry, utils.site_host(), str(utils.webserver_port()), sid, viewer]
		if os.environ.get("SKETCH_EVIDENCE"):
			args.append(os.environ["SKETCH_EVIDENCE"])
		run = utils.run_node(SCRIPT, *args)
		if run.returncode != 0:
			raise AssertionError(f"{SCRIPT} failed:\n{run.stdout[-4000:]}\n{run.stderr[-4000:]}")
		cls.answer = json.loads(run.stdout)
		frappe.db.rollback()
		cls.notes = {n["note"]: n for n in annotations.read(cls.doc.name)["notes"]}

	def say(self, part=None) -> str:
		return json.dumps(self.answer if part is None else part, indent=1)[:4000]

	def test_a_note_in_a_wrappers_slot_is_named_after_the_page_that_wrote_it(self):
		for words in ("card words", "card button"):
			n = self.notes[words]
			self.assertEqual((n["component"], n.get("file")), ("Cases", "src/pages/Cases.vue"), self.say(n))
			self.assertNotIn("Section", n["componentChain"], self.say(n))

	def test_the_wrappers_own_element_is_still_the_wrapper(self):
		n = self.notes["section heading"]
		self.assertEqual(
			(n["component"], n.get("file")), ("Section", "src/components/Section.vue"), self.say(n)
		)

	def test_the_list_names_the_page(self):
		"""Each row is its number, the component the note sits on, and its words."""
		for row in ("1 | Cases | card words", "2 | Cases | card button", "3 | Section | section heading"):
			self.assertIn(row, self.answer["list"], self.say())

	def test_the_prompt_names_the_page_and_its_file(self):
		prompt = self.answer["prompt"] or ""
		self.assertIn("Cases (src/pages/Cases.vue)", prompt, self.say())
		self.assertIn("Section (src/components/Section.vue)", prompt, self.say())
		self.assertNotIn("Path: App > Section", prompt, self.say())

	def test_the_hover_tag_leads_with_the_name_the_note_gets(self):
		"""A frappe-ui component adds its kind after a middle dot, the nearest one (a Dialog's own action is a Button);
		a plain element is the component alone."""
		self.assertEqual(
			self.answer["tags"],
			{
				"dialogButton": "Cases · Button",
				"words": "Cases",
				"button": "Cases · Button",
				"heading": "Section",
			},
			self.say(),
		)

	def test_the_note_box_is_headed_by_the_same_name(self):
		"""The box names the component the note is named after, never the frappe-ui control it sits on."""
		self.assertEqual(
			self.answer["heads"],
			{"card words": "Cases", "card button": "Cases", "section heading": "Section"},
			self.say(),
		)

	def test_the_page_threw_nothing(self):
		self.assertEqual(self.answer["errors"], [], self.say())
