# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Delete variant on the canvas, for an option written as a slot of the owner's `<Variants>` tag.

The rules this file holds:

- Only that slot goes. The others keep their order and the file stays byte for byte around them.
- A deleted default hands the default to the first option left, in the order the options show,
  recorded as Make default records it, or with no prop when that is the first slot.
- Two options down to one leaves the wrapper with one slot. The last slot is refused.
- One version, named for the delete, and Undo puts the file back exactly, but never over a later write.
- Only the owner, by slug, as Keep only this. An editor, a reader and a Guest cannot.
"""

from unittest.mock import patch

import frappe
from frappe.tests import set_user

from sketch import api, prototype_files, variant_order, versions
from sketch.tests.test_share import ShareCase
from sketch.tests.test_viewer_api import delete_session, open_session, post

PAGE = "src/pages/Home.vue"

THREE = """<script setup>
import { Variants } from 'sketch:variants'
</script>

<template>
  <section>
    <Variants name="Spend summary">
      <template #totals>
        <ul>
          <template v-for="row in rows" :key="row.id">
            <li :class="row.n > 1 ? 'a' : 'b'">{{ row.n }}</li>
          </template>
        </ul>
      </template>
      <template #budget-bars>
        <p>Budget bars</p>
      </template>
      <template v-slot:timeline>
        <template v-if="open"><Chart /></template>
      </template>
    </Variants>
  </section>
</template>
"""

TOTALS = """      <template #totals>
        <ul>
          <template v-for="row in rows" :key="row.id">
            <li :class="row.n > 1 ? 'a' : 'b'">{{ row.n }}</li>
          </template>
        </ul>
      </template>
"""
BARS = """      <template #budget-bars>
        <p>Budget bars</p>
      </template>
"""
TIMELINE = """      <template v-slot:timeline>
        <template v-if="open"><Chart /></template>
      </template>
"""


def without(source: str, slot: str) -> str:
	assert slot in source
	return source.replace(slot, "", 1)


def with_default(source: str, option: str) -> str:
	return source.replace('name="Spend summary"', f'name="Spend summary" default="{option}"', 1)


class DeleteCase(ShareCase):
	def setUp(self):
		super().setUp()
		self.write(THREE)
		versions.commit(self.doc, "The agent added Spend summary")
		refresh = patch("sketch.thumbnails.request_refresh")
		refresh.start()
		self.addCleanup(refresh.stop)

	def write(self, content: str) -> None:
		prototype_files.write_files(self.doc.name, [{"path": PAGE, "content": content}])
		versions.note(self.doc.name, PAGE, versions.MODIFIED)

	def source(self) -> str:
		return prototype_files.read_text(self.doc.name, PAGE)["content"]

	def delete(self, option: str, name="Spend summary", user=None, file=PAGE):
		"""The shell's Delete variant on an owner's slot: the owner's own call, by slug, with the session."""
		with set_user(user or self.owner):
			return api.delete_variant_option(self.doc.slug, file, name, option)

	def undo(self, sequence, option: str, user=None):
		with set_user(user or self.owner):
			return api.undo_delete_variant_option(self.doc.slug, PAGE, sequence, "Spend summary", option)


class TestDeleteOption(DeleteCase):
	def test_the_first_the_middle_and_the_last_each_go_alone(self):
		for option, slot in (("totals", TOTALS), ("budget-bars", BARS), ("timeline", TIMELINE)):
			with self.subTest(option=option):
				self.write(THREE)
				versions.commit(self.doc, "Back to three")
				self.delete(option)
				# Totals was the default as the first slot: Budget bars is first now, so no prop is written.
				self.assertEqual(self.source(), without(THREE, slot))

	def test_the_version_names_the_delete_and_holds_nothing_else(self):
		done = self.delete("budget-bars")
		top = versions.history(self.doc.name)[0]
		self.assertEqual(top["sequence"], done["sequence"])
		self.assertEqual(top["prompt"], "Deleted “Budget bars” from Spend summary")
		self.assertEqual(versions.action_of(self.doc.name, done["sequence"]).action, versions.DELETED_OPTION)
		self.assertEqual(done["label"], "Budget bars")
		self.assertEqual((done["set"], done["option"], done["file"]), ("Spend summary", "budget-bars", PAGE))
		self.assertEqual(versions.pending(self.doc.name), [])

	def test_work_the_agent_had_not_committed_is_its_own_version(self):
		prototype_files.write_files(self.doc.name, [{"path": "src/extra.txt", "content": "x\n"}])
		versions.note_write(self.doc.name, ["src/extra.txt"], set())
		before = len(versions.history(self.doc.name))

		done = self.delete("timeline")

		self.assertEqual(len(versions.history(self.doc.name)), before + 2)
		self.assertEqual([c["path"] for c in versions.changes_of(self.doc.name, done["sequence"])], [PAGE])

	def test_two_down_to_one_keeps_the_wrapper_and_the_last_is_refused(self):
		self.delete("totals")
		self.delete("timeline")
		self.assertEqual(self.source(), without(without(THREE, TOTALS), TIMELINE))
		self.assertIn('<Variants name="Spend summary">\n      <template #budget-bars>', self.source())

		with self.assertRaises(frappe.ValidationError) as caught:
			self.delete("budget-bars")
		self.assertIn("Budget bars is the only option of Spend summary.", str(caught.exception))

	def test_a_refusal_writes_nothing_and_saves_no_version(self):
		before = len(versions.history(self.doc.name))
		for name, option in (("Nope", "totals"), ("Spend summary", "missing"), ("Spend summary", "default")):
			with self.subTest(name=name, option=option):
				with self.assertRaises(frappe.ValidationError):
					self.delete(option, name=name)

		for path in ("src/nope.vue", "src/App.ts", "../x.vue"):
			with self.subTest(path=path):
				with self.assertRaises(frappe.ValidationError):
					self.delete("totals", file=path)

		self.assertEqual(self.source(), THREE)
		self.assertEqual(len(versions.history(self.doc.name)), before)

	def test_a_set_named_twice_is_refused(self):
		self.write(
			THREE.replace(
				"</section>",
				'<Variants name="Spend summary"><template #a>a</template><template #b>b</template></Variants>\n  </section>',
			)
		)
		with self.assertRaises(frappe.ValidationError):
			self.delete("totals")

	def test_each_argument_must_be_a_string(self):
		for args in (
			(PAGE, "Spend summary", 5),
			(PAGE, ["Spend summary"], "totals"),
			({"p": PAGE}, "Spend summary", "totals"),
		):
			with self.subTest(args=args):
				with (
					set_user(self.owner),
					self.assertRaises((frappe.FrappeTypeError, frappe.ValidationError)),
				):
					api.delete_variant_option(self.doc.slug, *args)

		self.assertEqual(self.source(), THREE)


class TestDeleteTheDefault(DeleteCase):
	def test_a_recorded_default_hands_it_to_the_first_option_left(self):
		self.write(with_default(THREE, "budget-bars"))
		self.delete("budget-bars")
		# Totals is the first slot and shows first: it is the default with no prop.
		self.assertEqual(self.source(), without(THREE, BARS))

	def test_the_first_left_in_the_order_they_show_is_recorded(self):
		self.write(with_default(THREE, "totals"))
		seen = {
			"slots": {PAGE: {"Spend summary": {"totals": 1, "budget-bars": 5, "timeline": 3}}},
			"extras": {},
			"files": {},
		}
		with patch.object(variant_order, "first_seen", return_value=seen):
			self.delete("totals")

		# Timeline showed before Budget bars, so it takes the default though Budget bars is first in the source.
		self.assertEqual(self.source(), with_default(without(THREE, TOTALS), "timeline"))

	def test_the_first_slot_with_no_prop_hands_it_to_the_next(self):
		self.delete("totals")
		self.assertEqual(self.source(), without(THREE, TOTALS))

	def test_another_option_leaves_the_recorded_default_alone(self):
		self.write(with_default(THREE, "timeline"))
		self.delete("totals")
		self.assertEqual(self.source(), with_default(without(THREE, TOTALS), "timeline"))


class TestUndoDeleteOption(DeleteCase):
	def test_undo_puts_the_file_back_exactly(self):
		self.write(with_default(THREE, "budget-bars"))
		versions.commit(self.doc, "Bars is the default")
		done = self.delete("budget-bars")

		back = self.undo(done["sequence"], "budget-bars")

		self.assertEqual(self.source(), with_default(THREE, "budget-bars"))
		self.assertEqual(back["label"], "Budget bars")
		self.assertEqual(
			versions.history(self.doc.name)[0]["prompt"], "Undid deleting “Budget bars” from Spend summary"
		)

	def test_undo_is_refused_after_a_later_write(self):
		done = self.delete("timeline")
		later = self.source().replace("<p>Budget bars</p>", "<p>Bars</p>")
		self.write(later)
		versions.commit(self.doc, "The agent edited the page")

		with self.assertRaises(frappe.ValidationError) as caught:
			self.undo(done["sequence"], "timeline")

		self.assertIn("the page changed since. Ask your agent instead.", str(caught.exception))
		self.assertEqual(self.source(), later)

	def test_undo_only_undoes_a_delete(self):
		with set_user(self.owner):
			kept = api.keep_variant(self.doc.slug, PAGE, "Spend summary", "totals")
		with self.assertRaises(frappe.ValidationError):
			self.undo(kept["sequence"], "totals")


class TestWhoMayDelete(DeleteCase):
	def test_only_the_owner_deletes_or_undoes(self):
		self.invite()
		done = self.delete("timeline")
		after = self.source()
		for user in (self.ed, self.reader, self.other, "Guest"):
			with self.subTest(user=user):
				with self.assertRaises((frappe.DoesNotExistError, frappe.PermissionError)):
					self.delete("totals", user=user)
				with self.assertRaises((frappe.DoesNotExistError, frappe.PermissionError)):
					self.undo(done["sequence"], "timeline", user=user)

		self.assertEqual(self.source(), after)

	def test_the_shell_posts_it_with_the_owners_session_and_its_csrf_token(self):
		self.invite()
		frappe.db.commit()  # the request runs on its own connection
		path = "/api/method/sketch.api.delete_variant_option"
		form = {"slug": self.doc.slug, "file": PAGE, "name": "Spend summary", "option": "timeline"}
		for user, status in ((self.ed, 404), (self.owner, 200)):
			sid, token = open_session(user)
			self.addCleanup(delete_session, sid)
			with self.subTest(user=user):
				self.assertEqual(post(path, form, {"Cookie": f"sid={sid}"}), 400, "no CSRF token")
				self.assertEqual(
					post(path, form, {"Cookie": f"sid={sid}", "X-Frappe-CSRF-Token": token}), status
				)

		self.assertEqual(self.source(), without(THREE, TIMELINE))
		self.assertEqual(post(path, form, {}), 403, "no session is a Guest")
