# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Likes on public Prototypes (`sketch/likes.py`, `sketch.api.like`, `sketch.api.unlike`) and the Popular feed.

The rules this file holds:

- Like and unlike are idempotent, and a double click leaves one row: the count is the rows.
- A Guest is refused, the owner is refused, and a private Prototype takes no like.
- Private keeps the likes: only the owner sees the count, and it comes back when public again.
- A person's account delete removes their likes and fixes the counts; a Prototype's delete takes its likes.
- Popular lists every row Newest does: most likes of all time first, then Newest's order; pages without repeats.
- Too many toggles in a minute are refused (`sketch/throttle.py`).

Every Popular case filters on the fixtures' own title prefix, so rows other agents leave on the shared test site never
change an answer.
"""

from datetime import timedelta
from threading import Barrier, Thread
from unittest.mock import patch

import frappe
from frappe.sessions import delete_session
from frappe.tests import IntegrationTestCase, set_user
from frappe.utils import now_datetime

from sketch import account, likes
from sketch.api import like, list_prototypes, public_prototypes, unlike
from sketch.tests import utils
from sketch.tests.test_viewer_api import open_session
from sketch.viewer import SketchViewerRenderer

PREFIX = "d2t-lk"
TREE = {"src/App.vue": "<template><h1>liked</h1></template>\n"}


def count_of(name: str) -> int:
	return frappe.db.get_value("Sketch Prototype", name, "like_count")


def rows_of(name: str) -> int:
	return frappe.db.count(likes.LIKE, {"prototype": name})


def post_at_once(path: str, data: dict, headers: dict, times: int) -> list[int]:
	"""`times` POSTs through Frappe's own WSGI app, released together, each in a thread as a web worker is."""
	site, start, statuses = frappe.local.site, Barrier(times), []

	def run():
		with patch("frappe.app.get_site_name", return_value=site):
			client = frappe.utils.get_test_client(use_cookies=False)
			start.wait()
			response = client.post(path, data=data, headers=headers)
			try:
				response.get_data()
			finally:
				response.close()
			statuses.append(response.status_code)

	workers = [Thread(target=run) for _ in range(times)]
	for worker in workers:
		worker.start()
	for worker in workers:
		worker.join()
	return statuses


def popular(search: str = PREFIX, limit: int = 24, cursor: str = "", owner: str = "") -> dict:
	return public_prototypes(limit=limit, cursor=cursor, search=search, owner=owner, sort="popular")


def newest(search: str = PREFIX, owner: str = "") -> dict:
	return public_prototypes(limit=48, search=search, owner=owner, sort="newest")


def slugs_of(answer: dict) -> list[str]:
	return [row["slug"] for row in answer["items"]]


class LikesCase(IntegrationTestCase):
	"""Owen owns the Prototypes; Lia and Max like them."""

	def setUp(self):
		super().setUp()
		frappe.cache().delete_keys("sketch-throttle")
		self.addCleanup(frappe.cache().delete_keys, "sketch-throttle")
		self.owen = utils.make_user("lkowen", "d2tlkowen")
		self.addCleanup(utils.drop_user, self.owen)
		self.lia = utils.make_user("lklia", "d2tlklia")
		self.addCleanup(self.drop_if_there, self.lia)
		self.max = utils.make_user("lkmax", "d2tlkmax")
		self.addCleanup(utils.drop_user, self.max)
		self.doc = utils.make_prototype(self.owen, f"{PREFIX}-one", files=TREE, is_public=True)

	def drop_if_there(self, user: str) -> None:
		if frappe.db.exists("User", user):
			utils.drop_user(user)

	def like_as(self, user: str, name: str) -> dict:
		with set_user(user):
			return like(name)

	def unlike_as(self, user: str, name: str) -> dict:
		with set_user(user):
			return unlike(name)


class TestLikeAndUnlike(LikesCase):
	def test_a_like_counts_once_however_often_it_is_sent(self):
		self.assertEqual(self.like_as(self.lia, self.doc.name), {"liked": True, "like_count": 1})
		self.assertEqual(self.like_as(self.lia, self.doc.name), {"liked": True, "like_count": 1})
		self.like_as(self.max, self.doc.name)

		self.assertEqual(rows_of(self.doc.name), 2)
		self.assertEqual(count_of(self.doc.name), 2)

	def test_an_unlike_of_nothing_writes_nothing(self):
		self.like_as(self.max, self.doc.name)

		self.assertEqual(self.unlike_as(self.lia, self.doc.name), {"liked": False, "like_count": 1})
		self.like_as(self.lia, self.doc.name)
		self.assertEqual(self.unlike_as(self.lia, self.doc.name), {"liked": False, "like_count": 1})
		self.assertEqual(self.unlike_as(self.lia, self.doc.name), {"liked": False, "like_count": 1})

	def test_a_like_that_loses_the_race_to_its_twin_is_a_no_op(self):
		"""Both requests read "not liked yet"; the unique index keeps one row and neither fails."""
		self.like_as(self.lia, self.doc.name)
		with patch.object(likes.frappe.db, "exists", return_value=False):
			answer = self.like_as(self.lia, self.doc.name)

		self.assertEqual(answer, {"liked": True, "like_count": 1})
		self.assertEqual(rows_of(self.doc.name), 1)

	def test_a_double_click_over_http_leaves_one_like(self):
		"""Two real requests at once, each on its own connection, as two web workers take them."""
		frappe.db.commit()
		sid, token = open_session(self.lia)
		self.addCleanup(delete_session, sid)
		headers = {"Cookie": f"sid={sid}", "X-Frappe-CSRF-Token": token}

		statuses = post_at_once("/api/method/sketch.api.like", {"prototype": self.doc.name}, headers, times=2)

		frappe.db.rollback()  # see the workers' commits
		self.assertEqual(statuses, [200, 200])
		self.assertEqual(rows_of(self.doc.name), 1)
		self.assertEqual(count_of(self.doc.name), 1)

	def test_a_guest_is_refused(self):
		with self.assertRaises(frappe.PermissionError):
			self.like_as("Guest", self.doc.name)
		self.assertEqual(rows_of(self.doc.name), 0)

	def test_a_guest_is_refused_over_http(self):
		frappe.db.commit()

		statuses = post_at_once("/api/method/sketch.api.like", {"prototype": self.doc.name}, {}, times=1)

		self.assertEqual(statuses, [403])
		self.assertEqual(rows_of(self.doc.name), 0)

	def test_the_owner_cannot_like_their_own(self):
		with self.assertRaises(frappe.PermissionError):
			self.like_as(self.owen, self.doc.name)
		self.assertEqual(count_of(self.doc.name), 0)

	def test_a_private_prototype_takes_no_like_and_says_not_found(self):
		private = utils.make_prototype(self.owen, f"{PREFIX}-private", files=TREE, is_public=False)

		with self.assertRaises(frappe.DoesNotExistError):
			self.like_as(self.lia, private.name)
		with self.assertRaises(frappe.DoesNotExistError):
			self.like_as(self.lia, "no-such-prototype")

	def test_a_like_moves_neither_modified_nor_the_tree_stamp(self):
		before = frappe.db.get_value("Sketch Prototype", self.doc.name, ["modified", "tree_modified"])
		self.like_as(self.lia, self.doc.name)

		self.assertEqual(
			frappe.db.get_value("Sketch Prototype", self.doc.name, ["modified", "tree_modified"]), before
		)

	def test_too_many_toggles_in_a_minute_are_refused(self):
		with patch.object(likes, "TOGGLES_PER_WINDOW", 3):
			for _ in range(3):
				self.like_as(self.lia, self.doc.name)
			with self.assertRaises(frappe.RateLimitExceededError):
				self.unlike_as(self.lia, self.doc.name)

		self.assertEqual(rows_of(self.doc.name), 1)


class TestWhoSeesTheCount(LikesCase):
	def setUp(self):
		super().setUp()
		self.like_as(self.lia, self.doc.name)
		self.like_as(self.max, self.doc.name)

	def heart(self, user: str) -> dict | None:
		with set_user(user):
			doc = frappe.get_doc("Sketch Prototype", self.doc.name)
			return likes.state(doc, user)

	def set_public(self, on: bool) -> None:
		frappe.db.set_value("Sketch Prototype", self.doc.name, "is_public", int(on))

	def test_on_a_public_prototype_everyone_sees_it(self):
		self.assertEqual(self.heart("Guest"), {"like_count": 2, "liked": False, "own": False})
		self.assertEqual(self.heart(self.lia), {"like_count": 2, "liked": True, "own": False})
		self.assertEqual(self.heart(self.owen), {"like_count": 2, "liked": False, "own": True})

	def test_private_hides_it_from_all_but_the_owner_and_keeps_the_likes(self):
		self.set_public(False)

		self.assertIsNone(self.heart(self.lia))
		self.assertIsNone(self.heart("Guest"))
		self.assertEqual(self.heart(self.owen)["like_count"], 2)
		self.assertEqual(rows_of(self.doc.name), 2)
		with set_user(self.owen):
			mine = next(row for row in list_prototypes() if row["name"] == self.doc.name)
		self.assertEqual(mine["like_count"], 2)

	def test_public_again_shows_the_same_count(self):
		self.set_public(False)
		self.set_public(True)

		self.assertEqual(self.heart(self.lia), {"like_count": 2, "liked": True, "own": False})

	def test_the_viewer_carries_no_heart(self):
		# The heart lives on feed cards only: the prototype's own page stays free of it.
		with set_user(self.lia):
			renderer = SketchViewerRenderer(path=f"u/d2tlkowen/{self.doc.slug}")
			self.assertTrue(renderer.can_render())
			payload = renderer.shell_payload()
		self.assertNotIn("likes", payload)

	def test_the_feed_row_carries_the_heart(self):
		with set_user(self.lia):
			row = next(r for r in public_prototypes(search=PREFIX)["items"] if r["slug"] == self.doc.slug)
		self.assertEqual(
			(row["name"], row["like_count"], row["liked"], row["own"]), (self.doc.name, 2, True, False)
		)
		with set_user(self.owen):
			row = next(r for r in public_prototypes(search=PREFIX)["items"] if r["slug"] == self.doc.slug)
		self.assertEqual((row["liked"], row["own"]), (False, True))


class TestCleanup(LikesCase):
	def test_an_account_delete_removes_their_likes_and_fixes_the_counts(self):
		other = utils.make_prototype(self.owen, f"{PREFIX}-two", files=TREE, is_public=True)
		self.like_as(self.lia, self.doc.name)
		self.like_as(self.lia, other.name)
		self.like_as(self.max, self.doc.name)

		with set_user(self.lia):
			account.delete(self.lia, "d2tlklia")

		self.assertFalse(frappe.db.exists(likes.LIKE, {"user": self.lia}))
		self.assertEqual((count_of(self.doc.name), count_of(other.name)), (1, 0))

	def test_a_prototype_delete_takes_its_likes(self):
		self.like_as(self.lia, self.doc.name)
		utils.drop_prototype(self.doc.name)

		self.assertEqual(rows_of(self.doc.name), 0)


class TestPopular(LikesCase):
	"""Public Prototypes with likes and edit times set by hand, and some nobody likes."""

	def setUp(self):
		super().setUp()
		self.extra = [utils.make_user(f"lkf{n}", f"d2tlkf{n}") for n in range(3)]
		for user in self.extra:
			self.addCleanup(utils.drop_user, user)
		self.make = lambda slug, days_ago=0: self.edited(
			utils.make_prototype(self.owen, f"{PREFIX}-{slug}", files=TREE, is_public=True), days_ago
		)
		self.edited(self.doc, days_ago=1)

	def edited(self, doc, days_ago: int):
		"""`doc`, its tree last written `days_ago` days back: the stamp Newest orders by."""
		frappe.db.set_value(
			"Sketch Prototype",
			doc.name,
			"tree_modified",
			now_datetime() - timedelta(days=days_ago),
			update_modified=False,
		)
		return doc

	def give(self, doc, users: list[str], days_ago: int = 0) -> None:
		for user in users:
			self.like_as(user, doc.name)
			frappe.db.set_value(
				likes.LIKE,
				{"prototype": doc.name, "user": user},
				"creation",
				now_datetime() - timedelta(days=days_ago),
				update_modified=False,
			)

	def test_most_likes_lead_then_newest_and_unliked_are_listed(self):
		people = [self.lia, self.max, *self.extra]
		hit = self.make("hit", days_ago=5)  # 3 likes
		pair = self.make("pair", days_ago=4)  # 2 likes
		quiet = self.make("quiet", days_ago=2)  # liked by nobody
		self.give(hit, people[:3])
		self.give(pair, people[:2])

		self.assertEqual(slugs_of(popular()), [hit.slug, pair.slug, self.doc.slug, quiet.slug])

	def test_an_old_like_counts_the_same_as_a_new_one(self):
		"""The heart shows every like ever, so the order counts every like ever too."""
		old_hit = self.make("old-hit", days_ago=3)  # 3 likes, a year ago
		fresh = self.make("fresh", days_ago=0)  # 2 likes, today
		self.give(old_hit, [self.lia, self.max, self.extra[0]], days_ago=365)
		self.give(fresh, [self.lia, self.max])

		self.assertEqual(slugs_of(popular()), [old_hit.slug, fresh.slug, self.doc.slug])

	def test_a_tie_on_likes_goes_to_the_newest(self):
		older, newer = self.make("older", days_ago=2), self.make("newer", days_ago=0)
		self.give(older, [self.lia], days_ago=0)
		self.give(newer, [self.lia], days_ago=30)

		self.assertEqual(slugs_of(popular()), [newer.slug, older.slug, self.doc.slug])

	def test_with_no_likes_it_lists_what_newest_does_in_the_same_order(self):
		for n in range(3):
			self.make(f"n{n}", days_ago=n + 2)

		self.assertEqual(len(slugs_of(newest())), 4)
		self.assertEqual(slugs_of(popular()), slugs_of(newest()))

	def test_rows_tied_on_every_count_and_stamp_page_once_each_in_one_order(self):
		"""The name breaks the tie, so each offset reads the next rows of one fixed order."""
		docs = [self.doc, *(self.make(f"p{n}") for n in range(5))]
		stamp = now_datetime() - timedelta(days=1)
		for doc in docs:
			frappe.db.set_value(
				"Sketch Prototype",
				doc.name,
				{"tree_modified": stamp, "creation": stamp},
				update_modified=False,
			)

		seen, cursor, batches = [], "", 0
		while True:
			answer = popular(limit=2, cursor=cursor)
			seen += slugs_of(answer)
			batches += 1
			cursor = answer["next"]
			if not cursor:
				break

		self.assertEqual(batches, 3)
		self.assertEqual(seen, slugs_of(popular()))
		by_name = sorted(docs, key=lambda doc: doc.name, reverse=True)
		self.assertEqual(seen, [doc.slug for doc in by_name])

	def test_the_search_and_the_owner_still_filter_it(self):
		mine = self.make("mine")
		theirs = utils.make_prototype(self.lia, f"{PREFIX}-theirs", files=TREE, is_public=True)
		self.give(theirs, [self.max, *self.extra])
		self.give(mine, [self.lia])

		self.assertEqual(slugs_of(popular(search=f"{PREFIX}-mine")), [mine.slug])
		owen = frappe.db.get_value("User", self.owen, "username")
		self.assertNotIn(theirs.slug, slugs_of(popular(owner=owen)))
		self.assertEqual(sorted(slugs_of(popular(owner=owen))), sorted(slugs_of(newest(owner=owen))))

	def test_a_private_prototype_is_never_popular(self):
		self.give(self.doc, [self.lia])
		frappe.db.set_value("Sketch Prototype", self.doc.name, "is_public", 0)

		self.assertEqual(popular()["items"], [])

	def test_a_bad_cursor_or_sort_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			popular(cursor="abc")
		with self.assertRaises(frappe.ValidationError):
			public_prototypes(sort="hottest")
