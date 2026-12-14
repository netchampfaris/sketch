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

from sketch import prototype, sharing, versions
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


def in_parallel(*calls, barrier_on_count: bool = False) -> list:
	"""Run each `(user, fn)` at once, on its own thread and database connection. What each returned or raised.

	Each call commits, or rolls back on an error, the way a request ends. With
	`barrier_on_count`, every call waits at `versions.count_fresh` until all of
	them reach it, so all the inserts are made before any cap is counted.
	"""
	import threading

	site, sites_path = frappe.local.site, frappe.local.sites_path
	frappe.db.commit()
	results = [None] * len(calls)
	barrier = threading.Barrier(len(calls), timeout=20)
	count_fresh = versions.count_fresh

	def counted_together(*args, **kwargs):
		barrier.wait()
		return count_fresh(*args, **kwargs)

	def work(index, user, fn):
		frappe.init(site, sites_path=sites_path)
		frappe.connect()
		try:
			frappe.set_user(user)
			results[index] = fn()
			frappe.db.commit()
		except Exception as e:
			frappe.db.rollback()
			results[index] = e
		finally:
			frappe.destroy()

	threads = [threading.Thread(target=work, args=(i, user, fn)) for i, (user, fn) in enumerate(calls)]
	with patch.object(versions, "count_fresh", counted_together if barrier_on_count else count_fresh):
		for thread in threads:
			thread.start()
		for thread in threads:
			thread.join(timeout=120)

	return results


class TestCapsInParallel(IntegrationTestCase):
	"""The caps stay exact when requests run at once, and requests for two different owners never deadlock.

	A locking count takes gap locks past its last row, up to the next owner's
	(or the next Prototype's) first row. Counting before the insert let two
	neighbours each hold that gap and then each insert into it: InnoDB killed
	one of them with a deadlock.
	"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		utils.require_runtime()
		# Neighbours in `unique_owner_slug`: no other owner sorts between them.
		cls.alice = utils.make_user("lkaa", "d2tlkaa")
		cls.addClassCleanup(utils.drop_user, cls.alice)
		cls.bob = utils.make_user("lkab", "d2tlkab")
		cls.addClassCleanup(utils.drop_user, cls.bob)
		cls.invitees = [utils.make_user(f"lkin{n}", f"d2tlkin{n}") for n in range(6)]
		for invitee in cls.invitees:
			cls.addClassCleanup(utils.drop_user, invitee)

	def tearDown(self):
		for owner in (self.alice, self.bob):
			for name in frappe.get_all("Sketch Prototype", filters={"owner": owner}, pluck="name"):
				utils.drop_prototype(name)
		super().tearDown()

	def create(self, title):
		return lambda: prototype.create(title).name

	def test_two_neighbouring_owners_create_at_once(self):
		"""Alice's new slug sorts after her last, Bob's before his first: both land in the gap between them."""
		utils.make_prototype(self.alice, "zeta")
		utils.make_prototype(self.bob, "beta")

		results = in_parallel(
			(self.alice, self.create("zz new")), (self.bob, self.create("alpha")), barrier_on_count=True
		)

		self.assertTrue(all(isinstance(r, str) for r in results), results)
		for owner, slugs in ((self.alice, ["zeta", "zz-new"]), (self.bob, ["alpha", "beta"])):
			self.assertEqual(
				frappe.get_all("Sketch Prototype", filters={"owner": owner}, pluck="slug", order_by="slug"),
				slugs,
			)

	def test_parallel_creates_by_one_owner_stop_at_the_cap(self):
		with set_user(self.alice):
			for n in range(prototype.MAX_PROTOTYPES_PER_USER - 2):
				frappe.get_doc({"doctype": "Sketch Prototype", "title": f"d2t held {n}"}).insert()

		results = in_parallel(*((self.alice, self.create(f"d2t at once {n}")) for n in range(12)))

		self.assertEqual(sum(isinstance(r, str) for r in results), 2, results)
		self.assertEqual(sum(isinstance(r, frappe.ValidationError) for r in results), 10, results)
		self.assertNotIn("deadlock", frappe.as_json([str(r) for r in results]).lower())
		self.assertEqual(
			frappe.db.count("Sketch Prototype", {"owner": self.alice}), prototype.MAX_PROTOTYPES_PER_USER
		)

	def test_a_refused_create_leaves_no_row_whoever_catches_it(self):
		with patch.object(prototype, "MAX_PROTOTYPES_PER_USER", 1), set_user(self.alice):
			prototype.create("d2t one")
			with self.assertRaises(frappe.ValidationError):
				prototype.create("d2t two")
			frappe.db.commit()

		self.assertEqual(
			frappe.get_all("Sketch Prototype", filters={"owner": self.alice}, pluck="slug"), ["d2t-one"]
		)

	def neighbours(self, tag):
		"""Two Prototypes next to each other in the editor table's `prototype` index, with no editors yet."""
		docs = []
		for name in (f"d2tlk{tag}01", f"d2tlk{tag}02"):
			with set_user(self.alice):
				doc = frappe.new_doc("Sketch Prototype")
				doc.title = name
				doc.insert(set_name=name)
			docs.append(doc)
		frappe.db.commit()
		return docs

	def invite(self, name, invitee):
		def call():
			sharing.invite(frappe.get_doc("Sketch Prototype", name), utils.username_of(invitee))
			return name

		return call

	def test_two_neighbouring_prototypes_invite_at_once(self):
		first, second = self.neighbours("n")
		results = in_parallel(
			(self.alice, self.invite(first.name, self.invitees[0])),
			(self.alice, self.invite(second.name, self.invitees[1])),
			barrier_on_count=True,
		)

		self.assertEqual(results, [first.name, second.name])

	def test_parallel_invites_stop_at_the_cap(self):
		doc, _ = self.neighbours("c")
		sharing.invite(doc, utils.username_of(self.invitees[0]))
		with patch.object(sharing, "MAX_EDITORS", 3):
			results = in_parallel(
				*((self.alice, self.invite(doc.name, invitee)) for invitee in self.invitees[1:])
			)

		self.assertEqual(sum(r == doc.name for r in results), 2, results)
		self.assertEqual(sum(isinstance(r, frappe.ValidationError) for r in results), 3, results)
		self.assertEqual(frappe.db.count(sharing.EDITOR, {"prototype": doc.name}), 3)
