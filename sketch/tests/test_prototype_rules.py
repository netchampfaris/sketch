# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""The rules of a Prototype and its versions hold on every door, not only Sketch's own.

A Sketch User holds the `if_owner` rights Frappe's generic REST API reads, so
`/api/resource/Sketch Prototype` and `/api/resource/Sketch Prototype Version`
reach the doctypes without `sketch.prototype` or `sketch.versions`. The rules
used to live in those modules alone:

- a Version row could be written into somebody else's history, and the owner's
  own rows rewritten or deleted;
- a Prototype could be made past the account cap, with any slug and a Pin no
  Runtime serves, and its slug moved later.

Each case drives the doctype the way REST does: `insert` or `save` with the
Sketch User's own permissions.
"""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase, set_user

from sketch import prototype, versions
from sketch.tests import utils

VERSION = "Sketch Prototype Version"


class TestVersionRows(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		utils.require_runtime()
		cls.owner = utils.make_user("prown", "d2tprown")
		cls.addClassCleanup(utils.drop_user, cls.owner)
		cls.other = utils.make_user("proth", "d2tproth")
		cls.addClassCleanup(utils.drop_user, cls.other)

	def setUp(self):
		super().setUp()
		self.doc = utils.make_prototype(self.owner, "d2t-rules", files={"src/App.vue": "<template/>"})
		self.addCleanup(utils.drop_prototype, self.doc.name)
		versions.record_created(self.doc, "Created")

	def test_a_sketch_user_only_reads_version_rows(self):
		for right in ("create", "write", "delete"):
			with self.subTest(right=right):
				self.assertFalse(frappe.has_permission(VERSION, right, user=self.other))

	def test_nobody_writes_into_somebody_elses_history(self):
		with set_user(self.other), self.assertRaises(frappe.PermissionError):
			frappe.get_doc(
				{
					"doctype": VERSION,
					"prototype": self.doc.name,
					"sequence": 99,
					"kind": "Request",
					"prompt": "x",
				}
			).insert()

		self.assertEqual(frappe.db.count(VERSION, {"prototype": self.doc.name}), 1)

	def test_the_owner_cannot_rewrite_their_history_either(self):
		row = frappe.get_doc(VERSION, {"prototype": self.doc.name})
		with set_user(self.owner):
			row.prompt = "rewritten"
			with self.assertRaises(frappe.PermissionError):
				row.save()
			with self.assertRaises(frappe.PermissionError):
				frappe.delete_doc(VERSION, row.name)

	def test_sketchs_own_writer_still_records(self):
		"""setUp recorded version 1 through `versions.record`, as create and fork do."""
		self.assertEqual(versions.history(self.doc.name)[0]["sequence"], 1)

	def test_an_invited_editor_still_records_into_the_owners_history(self):
		"""An editor's commit records while the editor is signed in, not the owner."""
		with set_user(self.other):
			versions.record(self.doc, versions.REQUEST, "editor's change", [], {})
		self.assertEqual([v["sequence"] for v in versions.history(self.doc.name)][:2], [2, 1])


class TestPrototypeRules(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		utils.require_runtime()
		cls.owner = utils.make_user("prrul", "d2tprrul")
		cls.addClassCleanup(utils.drop_user, cls.owner)

	def tearDown(self):
		for name in frappe.get_all("Sketch Prototype", filters={"owner": self.owner}, pluck="name"):
			utils.drop_prototype(name)
		super().tearDown()

	def insert(self, **fields):
		with set_user(self.owner):
			return frappe.get_doc({"doctype": "Sketch Prototype", **fields}).insert()

	def test_a_rest_create_gets_a_real_slug_and_pin(self):
		doc = self.insert(title="Leave Tracker", slug="d2t/Bad Slug", pending_changes="[1]", annotations="{}")
		self.assertEqual(doc.slug, "d2t-bad-slug")
		self.assertEqual(doc.pin, prototype.newest_pin())
		self.assertIsNone(doc.pending_changes)
		self.assertIsNone(doc.annotations)

		self.assertEqual(self.insert(title="Leave Tracker").slug, "leave-tracker")
		self.assertEqual(self.insert(title="Leave Tracker").slug, "leave-tracker-2")

	def test_a_pin_with_no_runtime_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			self.insert(title="d2t pin", pin="0.0.0-none")

		doc = self.insert(title="d2t pin")
		with set_user(self.owner):
			doc.pin = "0.0.0-none"
			with self.assertRaises(frappe.ValidationError):
				doc.save()

	def test_the_account_cap_holds_on_insert(self):
		with patch.object(prototype, "MAX_PROTOTYPES_PER_USER", 1):
			self.insert(title="d2t one")
			with self.assertRaises(frappe.ValidationError):
				self.insert(title="d2t two")

	def test_a_save_never_moves_the_slug(self):
		doc = self.insert(title="d2t keep")
		with set_user(self.owner):
			doc.slug = "moved"
			with self.assertRaises(frappe.ValidationError):
				doc.save()

	def test_a_save_keeps_what_sketch_alone_writes(self):
		doc = self.insert(title="d2t keep")
		stored = {"pending_changes": '[{"path": "src/App.vue"}]', "annotations": '{"notes": []}'}
		stored |= {"annotations_epoch": 3, "moved_from_pin": "0.1.0"}
		frappe.db.set_value("Sketch Prototype", doc.name, stored, update_modified=False)

		with set_user(self.owner):
			doc.reload()
			doc.update(
				{"pending_changes": "[]", "annotations": "{}", "annotations_epoch": 7, "moved_from_pin": ""}
			)
			doc.save()

		self.assertEqual(
			frappe.db.get_value("Sketch Prototype", doc.name, list(stored), as_dict=True), stored
		)

	def test_a_save_from_before_a_note_keeps_the_note(self):
		"""A note is written without touching `modified`, so a stale save is not refused by its timestamp."""
		doc = self.insert(title="d2t keep")
		with set_user(self.owner):
			stale = frappe.get_doc("Sketch Prototype", doc.name)
		note = '{"notes": [{"id": "n1"}]}'
		frappe.db.set_value("Sketch Prototype", doc.name, "annotations", note, update_modified=False)

		with set_user(self.owner):
			stale.title = "d2t renamed"
			stale.save()

		self.assertEqual(frappe.db.get_value("Sketch Prototype", doc.name, "annotations"), note)

	def test_a_save_still_changes_what_the_owner_may_change(self):
		doc = self.insert(title="d2t change")
		with set_user(self.owner):
			doc.title = "d2t changed"
			doc.is_public = 1
			doc.save()

		self.assertEqual(
			frappe.db.get_value("Sketch Prototype", doc.name, ["title", "is_public"]), ("d2t changed", 1)
		)
