# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""The feed reads in batches: `sketch.api.public_prototypes` with a cursor.

Thirty public Prototypes of one owner, a few private ones, and a second owner.
Every case filters on the fixtures' own title prefix, so rows other agents
leave on the shared test site never change an answer.

The order is set by hand on `tree_modified`, three rows share one stamp, so
the tiebreak is exercised and no case depends on how fast the disk is.
"""

import json
from datetime import timedelta

import frappe
from frappe.tests import IntegrationTestCase, set_user
from frappe.utils import now_datetime

from sketch import feed, prototype_files
from sketch.api import public_owners, public_prototypes
from sketch.tests import utils

PREFIX = "d2t-pg"
COUNT = 30
TREE = {"src/App.vue": "<template><h1>paged</h1></template>\n"}


def walk(limit: int = feed.DEFAULT_LIMIT, search: str = PREFIX, owner: str = "") -> list[list[dict]]:
	"""Every batch, in order, as the screen reads them."""
	batches, cursor = [], ""
	while True:
		answer = public_prototypes(limit=limit, cursor=cursor, search=search, owner=owner)
		batches.append(answer["items"])
		cursor = answer["next"]
		if not cursor:
			return batches


def every(**options) -> list[dict]:
	return [row for one in walk(**options) for row in one]


def slugs(rows: list[dict]) -> list[str]:
	return [row["slug"] for row in rows]


class TestFeedPaging(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		utils.require_runtime()
		cls.owner = utils.make_user("pga", "d2tpga")
		cls.addClassCleanup(utils.drop_user, cls.owner)
		cls.other = utils.make_user("pgb", "d2tpgb")
		cls.addClassCleanup(utils.drop_user, cls.other)

		base = now_datetime() - timedelta(days=1)
		cls.docs = []
		for index in range(COUNT):
			doc = utils.make_prototype(cls.owner, f"{PREFIX}-{index:02d}", files=TREE, is_public=True)
			# Three rows share one stamp, so the cursor's tiebreak is what keeps them apart.
			minutes = 10 if index in (10, 11, 12) else index
			frappe.db.set_value(
				"Sketch Prototype", doc.name, "tree_modified", base + timedelta(minutes=minutes)
			)
			cls.docs.append(doc)
		cls.private = utils.make_prototype(cls.owner, f"{PREFIX}-private", files=TREE, is_public=False)
		cls.theirs = utils.make_prototype(cls.other, f"{PREFIX}-theirs", files=TREE, is_public=True)
		frappe.db.set_value("Sketch Prototype", cls.theirs.name, "tree_modified", base - timedelta(days=1))
		frappe.db.commit()

	def expected(self) -> list[str]:
		"""The feed's order, read straight from the table: newest stamp, then newest creation, then name."""
		return frappe.get_all(
			"Sketch Prototype",
			filters={"is_public": 1, "title": ("like", f"{PREFIX}%")},
			order_by="tree_modified desc, creation desc, name desc",
			pluck="slug",
		)

	def test_the_first_batch_is_24_and_the_rest_follow_in_order(self):
		batches = walk()

		self.assertEqual([len(one) for one in batches], [24, COUNT + 1 - 24])
		self.assertEqual(slugs([row for one in batches for row in one]), self.expected())

	def test_a_batch_that_ends_the_list_says_so(self):
		"""Exactly `limit` rows left: no cursor, so the screen asks for nothing more."""
		answer = public_prototypes(limit=COUNT + 1, search=PREFIX)

		self.assertEqual(len(answer["items"]), COUNT + 1)
		self.assertIsNone(answer["next"])

	def test_small_batches_cover_every_row_once(self):
		rows = every(limit=4)

		self.assertEqual(slugs(rows), self.expected())

	def test_a_new_or_edited_prototype_does_not_repeat_or_skip_a_card(self):
		"""Keyset, not offset. A publish and an edit mid-scroll both sort above the cursor."""
		first = public_prototypes(limit=10, search=PREFIX)
		before = self.expected()
		late = utils.make_prototype(self.owner, f"{PREFIX}-late", files=TREE, is_public=True)
		self.addCleanup(utils.drop_prototype, late.name)
		prototype_files.write_files(
			self.docs[0].name, [{"path": "src/More.vue", "content": "<template />\n"}]
		)
		self.addCleanup(prototype_files.delete_file, self.docs[0].name, "src/More.vue")

		rest, cursor = [], first["next"]
		while cursor:
			answer = public_prototypes(limit=10, cursor=cursor, search=PREFIX)
			rest += answer["items"]
			cursor = answer["next"]

		seen = slugs(first["items"]) + slugs(rest)
		self.assertEqual(len(seen), len(set(seen)))
		self.assertNotIn(late.slug, seen)
		# The edited one moved above the cursor: it is skipped below only if it was already on screen.
		self.assertEqual(set(seen) | {self.docs[0].slug}, set(before))

	def test_a_private_prototype_never_appears(self):
		for user in ("Guest", self.owner):
			with set_user(user):
				self.assertNotIn(self.private.slug, slugs(every()))

	def test_a_guest_reads_the_same_feed_as_the_owner(self):
		with set_user("Guest"):
			as_guest = slugs(every())
		with set_user(self.owner):
			as_owner = slugs(every())

		self.assertEqual(as_guest, as_owner)

	def test_search_finds_a_row_beyond_the_first_batch(self):
		oldest = self.expected()[-2]

		answer = public_prototypes(search=oldest)

		self.assertEqual(slugs(answer["items"]), [oldest])

	def test_search_with_like_wildcards_is_literal(self):
		self.assertEqual(public_prototypes(search=f"{PREFIX}%00")["items"], [])

	def test_the_owner_filter_reads_every_batch(self):
		self.assertEqual(slugs(every(owner="d2tpgb")), [self.theirs.slug])
		self.assertEqual(len(every(owner="d2tpga")), COUNT)

	def test_owner_counts_are_true_totals(self):
		counts = {one["username"]: one["count"] for one in public_owners()}

		self.assertEqual(counts["d2tpga"], COUNT)
		self.assertEqual(counts["d2tpgb"], 1)

	def test_an_owner_carries_their_github_login_or_none(self):
		user = frappe.get_doc("User", self.owner)
		user.set_social_login_userid("github", userid="d2t-gh-1", username="d2t-gh-login")
		user.save(ignore_permissions=True)
		self.addCleanup(frappe.db.delete, "User Social Login", {"parent": self.owner, "provider": "github"})

		github = {one["username"]: one["github"] for one in public_owners()}

		self.assertEqual(github["d2tpga"], "d2t-gh-login")
		self.assertIsNone(github["d2tpgb"])

	def test_the_limit_is_clamped(self):
		self.assertLessEqual(len(public_prototypes(limit=1000)["items"]), feed.MAX_LIMIT)
		self.assertEqual(len(public_prototypes(limit=1000, search=PREFIX)["items"]), COUNT + 1)
		self.assertEqual(len(public_prototypes(limit=-5, search=PREFIX)["items"]), 1)
		self.assertEqual(len(public_prototypes(limit=0, search=PREFIX)["items"]), feed.DEFAULT_LIMIT)

	def test_a_bad_cursor_is_refused(self):
		for cursor in ("nope", json.dumps(["a", "b"]), json.dumps([1, 2, 3]), json.dumps(["x", "y", "z"])):
			with self.subTest(cursor=cursor), self.assertRaises(frappe.ValidationError):
				public_prototypes(cursor=cursor)

	def test_a_non_number_limit_is_refused_over_http(self):
		utils.require_webserver()

		response = utils.request("GET", "/api/v2/method/sketch.api.public_prototypes?limit=lots")

		self.assertGreaterEqual(response.status_code, 400)
		self.assertLess(response.status_code, 500)


class TestTreeModified(IntegrationTestCase):
	"""`tree_modified` follows the files, so the stored order matches the card's "Updated" line."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		utils.require_runtime()
		cls.owner = utils.make_user("pgt", "d2tpgt")
		cls.addClassCleanup(utils.drop_user, cls.owner)

	def stamp(self, doc) -> str:
		return str(frappe.db.get_value("Sketch Prototype", doc.name, "tree_modified"))

	def test_an_empty_tree_reads_its_creation(self):
		doc = utils.make_prototype(self.owner, "d2t-pgt-empty")
		self.addCleanup(utils.drop_prototype, doc.name)

		self.assertEqual(self.stamp(doc), str(doc.creation))

	def test_every_write_moves_it_to_the_newest_file(self):
		doc = utils.make_prototype(self.owner, "d2t-pgt-writes", files=TREE)
		self.addCleanup(utils.drop_prototype, doc.name)
		frappe.db.set_value("Sketch Prototype", doc.name, "tree_modified", "2000-01-01 00:00:00")

		prototype_files.edit_file(doc.name, "src/App.vue", "paged", "edited")

		files = prototype_files.list_files(doc.name)
		from sketch.api import _tree_stamp

		self.assertEqual(self.stamp(doc), _tree_stamp(doc.name, files)[0])

	def test_the_feed_indexes_exist(self):
		names = {row.Key_name for row in frappe.db.sql("show index from `tabSketch Prototype`", as_dict=True)}

		self.assertLessEqual({"public_feed", "public_feed_owner"}, names)
