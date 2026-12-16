# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""The Reports page (/reports) and the two numbers it added.

- A Sign in press is recorded with the visitor's source, before the browser
  leaves for GitHub (`sign_in_clicked`).
- Minutes from signup to a first Prototype, per person, and their median.
- `sketch.api.reports` is System Manager only, and its numbers are
  `sketch.analytics`'s own, split by source and compared with the period before.

Every fixture carries a source no real visitor has, so the counts filtered on it
are this module's own. The live case needs the test site's web server.
"""

from datetime import timedelta

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, get_datetime, getdate, now_datetime
from werkzeug.test import EnvironBuilder
from werkzeug.wrappers import Request

from sketch import analytics, api, events, visits
from sketch.tests import utils

BROWSER = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"

#: A source no real visitor carries.
SOURCE = "d2trpt"


def fake_request(cookie_source: str | None = SOURCE, agent: str = BROWSER) -> None:
	headers = {"User-Agent": agent}
	if cookie_source:
		headers["Cookie"] = f"{visits.SOURCE_COOKIE}={cookie_source}|social|launch; {visits.VISITOR_COOKIE}=abcdef0123456789"
	frappe.local.request = Request(EnvironBuilder(path="/api/method/x", headers=headers).get_environ())


class TestSignInClicked(IntegrationTestCase):
	def setUp(self):
		events._buffer()[:] = []
		self.addCleanup(lambda: events._buffer().clear())
		saved = getattr(frappe.local, "request", None)
		self.addCleanup(setattr, frappe.local, "request", saved)
		self.addCleanup(frappe.set_user, "Administrator")
		frappe.set_user("Guest")

	def pressed(self) -> list:
		return [row for row in events._buffer() if row["event"] == events.SIGN_IN_CLICKED]

	def test_a_press_is_recorded_with_the_visitors_source(self):
		fake_request()
		api.sign_in_url(place="feed_hero")
		rows = self.pressed()
		self.assertEqual(len(rows), 1)
		self.assertEqual(
			(rows[0]["detail"], rows[0]["source"], rows[0]["visitor"], rows[0]["user"]),
			("feed_hero", SOURCE, "abcdef0123456789", None),
		)

	def test_the_servers_own_call_and_a_bot_are_not_presses(self):
		fake_request()
		api.sign_in_url()
		fake_request(agent="LinkedInBot/1.0")
		api.sign_in_url(place="top_bar")
		self.assertEqual(self.pressed(), [])

	def test_an_unknown_place_is_filed_as_other(self):
		fake_request()
		visits.sign_in_clicked("<script>")
		self.assertEqual(self.pressed()[0]["detail"], "other")

	def test_the_login_button_and_sign_in_to_comment_count_too(self):
		fake_request()
		api.continue_sign_in(provider="not-a-provider")
		self.assertEqual(frappe.local.response["location"], "/login")
		api.sign_in_to_comment(back="/feed")
		self.assertEqual([row["detail"] for row in self.pressed()], ["login", "comment"])

	def test_a_press_goes_to_pulse(self):
		from unittest.mock import patch

		fake_request()
		visits.sign_in_clicked("login")
		row = self.pressed()[0]
		events._buffer().clear()
		with patch("frappe.utils.telemetry.capture") as capture:
			events.to_pulse(row)
		self.assertEqual(capture.call_args.args[0], events.SIGN_IN_CLICKED)
		self.assertEqual(capture.call_args.kwargs["properties"]["source"], SOURCE)


class TestReportNumbers(IntegrationTestCase):
	"""A fixed fixture: three people from SOURCE, two of whom made something."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.fast = utils.make_user("rp-fast", "d2trpfast")
		cls.slow = utils.make_user("rp-slow", "d2trpslow")
		cls.idle = utils.make_user("rp-idle", "d2trpidle")
		cls.old = utils.make_user("rp-old", "d2trpold")
		cls.start = get_datetime(getdate()) + timedelta(hours=1)
		for user in (cls.fast, cls.slow, cls.idle, cls.old):
			cls.addClassCleanup(utils.drop_user, user)
			cls.addClassCleanup(frappe.db.delete, "Sketch Event", {"user": user})
			frappe.db.set_value("User", user, visits.SOURCE_FIELD, SOURCE, update_modified=False)
		cls.addClassCleanup(frappe.db.delete, "Sketch Event", {"source": SOURCE})
		# Signed up today, except `old`, ten days ago: in the 7-day window before this one.
		for user in (cls.fast, cls.slow, cls.idle):
			frappe.db.set_value("User", user, "creation", cls.start, update_modified=False)
		frappe.db.set_value("User", cls.old, "creation", add_days(cls.start, -10), update_modified=False)

		cls.made = {}
		for user, minutes in ((cls.fast, 30), (cls.slow, 2 * 24 * 60)):
			doc = utils.make_prototype(user, f"d2t-rp-{minutes}")
			frappe.db.set_value(
				"Sketch Prototype",
				doc.name,
				"creation",
				cls.start + timedelta(minutes=minutes),
				update_modified=False,
			)
			# A second, later one does not move the first.
			later = utils.make_prototype(user, f"d2t-rp-{minutes}-b")
			frappe.db.set_value(
				"Sketch Prototype", later.name, "creation", cls.start + timedelta(days=3), update_modified=False
			)
		frappe.db.commit()

	def setUp(self):
		frappe.set_user("Administrator")
		events._buffer()[:] = []

	def plant(self, event: str, when, **fields) -> None:
		doc = frappe.get_doc({"doctype": "Sketch Event", "event": event, **fields}).insert(ignore_permissions=True)
		frappe.db.set_value("Sketch Event", doc.name, "creation", when, update_modified=False)
		self.addCleanup(frappe.db.delete, "Sketch Event", {"name": doc.name})

	def test_minutes_to_a_first_prototype_and_their_median(self):
		since = add_days(self.start, -1)
		minutes = analytics.first_prototype_minutes(since, SOURCE)
		self.assertEqual(minutes, [30, 2 * 24 * 60])
		self.assertEqual(analytics.median(minutes), (30 + 2 * 24 * 60) / 2)
		# An account from before the window answers on a longer one: stored rows, not events.
		self.assertEqual(analytics.first_prototype_minutes(analytics.DAWN, SOURCE), [30, 2 * 24 * 60])

	def test_the_page_numbers_are_the_modules(self):
		for visitor in ("d2tv1", "d2tv1", "d2tv2", "d2tv3"):
			self.plant(events.VISIT, self.start, detail="feed", visitor=visitor, source=SOURCE)
		self.plant(events.SIGN_IN_CLICKED, self.start, detail="feed_hero", visitor="d2tv2", source=SOURCE)
		self.plant(events.TOOL_CALL, self.start + timedelta(days=2), user=self.fast, detail="commit")

		found = analytics.report(7, SOURCE)
		self.assertEqual(
			found["summary"],
			{"visitors": 3, "signed_in": 3, "first_prototype": 1, "came_back": 1},
		)
		self.assertEqual(
			[(step["step"], step["count"]) for step in found["funnel"]],
			[
				("Visited", 3),
				("Clicked sign in", 1),
				("Signed in", 3),
				("Agent connected", analytics.funnel(found_since(found), SOURCE)["connected"]),
				("First prototype", 2),
				("Came back", 1),
			],
		)
		row = next(row for row in found["sources"] if row["source"] == SOURCE)
		self.assertEqual((row["visitors"], row["clicked"], row["signed_up"], row["prototype"]), (3, 1, 3, 2))
		self.assertEqual(found["median_minutes"], (30 + 2 * 24 * 60) / 2)
		self.assertEqual(found["made_prototype"], 2)
		# Every day of the window is on the chart, today's carrying the visits and the signups.
		self.assertEqual(len(found["charts"]["visitors"]), 7)
		today = found["charts"]["people"][-1]
		self.assertEqual((today["date"], today["signups"], today["first_prototypes"]), (str(getdate()), 3, 1))
		self.assertEqual(found["charts"]["visitors"][-1][SOURCE], 3)

	def test_most_viewed_shows_the_owners_own_opens_beside_the_others(self):
		# Owners of their own, so the fixture's first-prototype counts stay as they are.
		maker, other = utils.make_user("rp-maker", "d2trpmaker"), utils.make_user("rp-other", "d2trpother")
		for user in (maker, other):
			self.addCleanup(utils.drop_user, user)
		shown = utils.make_prototype(maker, "d2t-rp-shown", is_public=True, title="d2t rp shown")
		own = utils.make_prototype(other, "d2t-rp-own-only", is_public=True, title="d2t rp own only")
		opens = [
			(shown, "public", other, None),
			(shown, "public", None, "d2tguest"),
			(shown, "public", None, "d2tguest"),
			(shown, "owner", maker, None),
			(shown, "owner", maker, None),
			(shown, "owner", maker, None),
			(own, "owner", other, None),
		]
		for doc, detail, user, visitor in opens:
			self.plant(
				events.VIEWER_OPEN, self.start, prototype=doc.name, detail=detail, user=user, visitor=visitor, source=SOURCE
			)

		rows = analytics.report(7, SOURCE)["top_viewed"]
		self.assertEqual(
			[(row["title"], row["opens"], row["owner_opens"], row["viewers"]) for row in rows],
			[(shown.title, 3, 3, 2)],
		)
		# Opened only by its owner: not in a list of what other people opened.
		self.assertNotIn(own.title, [row["title"] for row in rows])

	def test_another_source_sees_none_of_it_and_draws_zeros(self):
		found = analytics.report(7, "d2tnobody")
		self.assertEqual(found["summary"], {"visitors": 0, "signed_in": 0, "first_prototype": 0, "came_back": 0})
		self.assertEqual(found["charts"]["sources"], ["d2tnobody"])
		self.assertTrue(all(row["d2tnobody"] == 0 for row in found["charts"]["visitors"]))
		self.assertIsNone(found["median_minutes"])

	def test_the_previous_period_is_the_one_just_before(self):
		self.plant(events.VISIT, add_days(self.start, -10), detail="feed", visitor="d2tvold", source=SOURCE)
		found = analytics.report(7, SOURCE)
		self.assertEqual(found["previous"]["signed_in"], 1)
		self.assertEqual(found["previous"]["visitors"], 1)
		self.assertIsNone(analytics.report(0, SOURCE)["previous"])

	def test_a_period_the_page_does_not_offer_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			analytics.report(12)


def found_since(found: dict):
	return get_datetime(add_days(getdate(), 1 - found["days"]))


class TestReportsAccess(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.user = utils.make_user("rp-reader", "d2trpreader")
		cls.addClassCleanup(utils.drop_user, cls.user)

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_a_sketch_user_and_a_guest_are_refused(self):
		for user in (self.user, "Guest"):
			with self.subTest(user=user):
				frappe.set_user(user)
				with self.assertRaises(frappe.PermissionError):
					api.reports(days=7)

	def test_a_system_manager_reads_it(self):
		self.assertEqual(api.reports(days=30)["days"], 30)

	def test_the_menu_flag_follows_the_role(self):
		frappe.set_user(self.user)
		self.assertFalse(api.get_session()["is_system_manager"])

	def test_the_page_is_not_found_for_anyone_else(self):
		utils.require_webserver()
		self.assertEqual(utils.request("GET", "/reports", allow_redirects=False).status_code, 404)
		# The operator's own page is not a visit to count.
		frappe.db.rollback()
		self.assertFalse(frappe.db.exists("Sketch Event", {"event": events.VISIT, "detail": "reports"}))
