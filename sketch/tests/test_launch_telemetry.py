# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Launch telemetry: who comes, from where, who signs up, who comes back.

`sketch.visits` records a page load and keeps where a visitor first came from;
`sketch.analytics` counts it. These cases hold the rules a launch post leans
on: a bot is not a visitor, a reload is not a second visit, `lnkd.in` is
LinkedIn, the first source sticks to the account at signup, and the funnel,
repeat use and Viewer split read the right rows.

The live cases need the test site's web server (CONTEXT.md) and skip without it.
"""

from datetime import timedelta
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, now_datetime
from werkzeug.test import EnvironBuilder
from werkzeug.wrappers import Request

from sketch import analytics, events, visits
from sketch.sketch.report.sketch_traffic import sketch_traffic
from sketch.tests import utils

BROWSER = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
PHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1"
BOTS = (
	"LinkedInBot/1.0 (compatible; Mozilla/5.0; Apache-HttpClient +http://www.linkedin.com)",
	"Slackbot-LinkExpanding 1.0 (+https://api.slack.com/robots)",
	"Twitterbot/1.0",
	"facebookexternalhit/1.1 (+http://www.facebook.com/externalhit_uatext.php)",
	"Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
	"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) HeadlessChrome/131.0 Safari/537.36",
	"python-requests/2.32",
	"",
	None,
)

#: A source no real visitor carries, so a count filtered on it is this module's own.
SOURCE = "d2tsrc"


class TestVisitRules(IntegrationTestCase):
	"""The pure rules: names, bots, devices."""

	def test_referrers_normalise_to_one_name(self):
		cases = {
			"https://www.linkedin.com/feed/": "linkedin",
			"https://lnkd.in/abc": "linkedin",
			"android-app://com.linkedin.android/": "linkedin",
			"https://t.co/xyz": "x",
			"https://www.google.co.in/": "google",
			"https://news.ycombinator.com/item?id=1": "hackernews",
			"https://blog.example.org/post?q=1": "blog.example.org",
		}
		for referrer, name in cases.items():
			with self.subTest(referrer=referrer):
				self.assertEqual(visits.normalise(visits.referrer_host(referrer)), name)

	def test_utm_source_names_normalise_too(self):
		self.assertEqual(visits.normalise("LinkedIn"), "linkedin")
		self.assertEqual(visits.normalise(""), visits.DIRECT)

	def test_bots_and_previews_are_not_visitors(self):
		for agent in BOTS:
			with self.subTest(agent=agent):
				self.assertTrue(visits.is_bot(agent))
		self.assertFalse(visits.is_bot(BROWSER))
		self.assertFalse(visits.is_bot(PHONE))

	def test_device_is_phone_or_desktop(self):
		self.assertEqual(visits.device(PHONE), "phone")
		self.assertEqual(visits.device(BROWSER), "desktop")


class TestSignupSource(IntegrationTestCase):
	"""The first source rides from the cookie onto the account."""

	EMAIL = f"{utils.PREFIX}-signup@example.com"

	def setUp(self):
		frappe.set_user("Administrator")
		utils.drop_user(self.EMAIL)
		self.addCleanup(utils.drop_user, self.EMAIL)
		self.addCleanup(frappe.set_user, "Administrator")
		events._buffer()[:] = []
		self.addCleanup(lambda: events._buffer().clear())
		saved = getattr(frappe.local, "request", None)
		self.addCleanup(setattr, frappe.local, "request", saved)

	def sign_up(self, cookie: str | None, as_user: str = "Guest") -> str:
		headers = {"Cookie": f"{visits.SOURCE_COOKIE}={cookie}"} if cookie else {}
		frappe.local.request = Request(EnvironBuilder(path="/api/method/x", headers=headers).get_environ())
		frappe.set_user(as_user)
		doc = frappe.new_doc("User")
		doc.email = self.EMAIL
		doc.first_name = "Sketch Test signup"
		doc.username = "d2tsignup"
		doc.send_welcome_email = 0
		doc.insert(ignore_permissions=True)
		frappe.set_user("Administrator")
		return frappe.db.get_value("User", self.EMAIL, visits.SOURCE_FIELD)

	def test_a_self_signup_keeps_its_first_source(self):
		self.assertEqual(self.sign_up("linkedin|social|launch"), "linkedin")
		signed = [row for row in events._buffer() if row["event"] == events.SIGNED_UP]
		self.assertEqual([row["detail"] for row in signed], ["linkedin"])
		self.assertEqual(signed[0]["user"], self.EMAIL)

	def test_a_signup_without_the_cookie_is_unknown(self):
		self.assertEqual(self.sign_up(None), analytics.UNKNOWN)

	def test_an_account_made_in_desk_is_not_stamped_with_the_admins_cookie(self):
		self.assertFalse(self.sign_up("linkedin", as_user="Administrator"))


class TestCounts(IntegrationTestCase):
	"""The funnel by source, repeat use and the Viewer split, from planted rows."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.maker = utils.make_user("tl-maker", "d2ttlmaker")
		cls.looker = utils.make_user("tl-looker", "d2ttllooker")
		for user in (cls.maker, cls.looker):
			cls.addClassCleanup(utils.drop_user, user)
			cls.addClassCleanup(frappe.db.delete, "Sketch Event", {"user": user})
			frappe.db.set_value("User", user, visits.SOURCE_FIELD, SOURCE)
		cls.addClassCleanup(frappe.db.delete, "Sketch Event", {"source": SOURCE})
		cls.prototypes = [
			utils.make_prototype(cls.maker, f"d2t-tl-{index}", is_public=True) for index in range(3)
		]
		frappe.db.commit()

	def setUp(self):
		frappe.set_user("Administrator")
		events._buffer()[:] = []

	def plant(self, event: str, *, days_after_signup: int = 0, **fields) -> None:
		doc = frappe.get_doc({"doctype": "Sketch Event", "event": event, **fields}).insert(
			ignore_permissions=True
		)
		if days_after_signup:
			created = frappe.db.get_value("User", self.maker, "creation") + timedelta(days=days_after_signup)
			frappe.db.set_value("Sketch Event", doc.name, "creation", created, update_modified=False)
		self.addCleanup(frappe.db.delete, "Sketch Event", {"name": doc.name})

	def test_the_funnel_filters_by_first_source(self):
		since = add_days(now_datetime(), -1)
		for visitor in ("d2ta", "d2ta", "d2tb", "d2tc"):
			self.plant(events.VISIT, detail="feed", visitor=visitor, source=SOURCE)

		found = analytics.funnel(since, SOURCE)
		self.assertEqual(found["visitors"], 3)
		self.assertEqual(found["users"], 2)
		self.assertEqual(found["prototype"], 1)
		self.assertEqual(next(label for label, _ in analytics.STEPS), "visited")

		row = next(row for row in analytics.sources(since) if row["source"] == SOURCE)
		self.assertEqual((row["visitors"], row["signed_up"], row["prototype"]), (3, 2, 1))

	def test_repeat_use_counts_prototypes_and_days(self):
		since = add_days(now_datetime(), -1)
		self.plant(events.TOOL_CALL, user=self.maker, detail="commit", days_after_signup=2)
		self.plant(events.TOOL_CALL, user=self.maker, detail="commit", days_after_signup=12)

		found = analytics.repeat_use(since, SOURCE)
		self.assertEqual(found["users"], 2)
		self.assertEqual((found["prototypes_1"], found["prototypes_2"], found["prototypes_3"]), (0, 0, 1))
		# Version rows today, tool calls on day 2 and day 12.
		self.assertEqual(found["active_days_2"], 1)
		self.assertEqual(found["back_in_7d"], 1)

	def test_viewer_opens_split_owner_others_and_guests(self):
		since = now_datetime() - timedelta(seconds=1)
		before = analytics.viewing(since)
		name = self.prototypes[0].name
		self.plant(events.VIEWER_OPEN, prototype=name, detail="owner", user=self.maker)
		self.plant(events.VIEWER_OPEN, prototype=name, detail="public", user=self.looker)
		self.plant(events.VIEWER_OPEN, prototype=name, detail="public", user=self.looker)
		self.plant(
			events.VIEWER_OPEN,
			prototype=name,
			detail="public",
			visitor="d2tg1",
			referrer="linkedin",
			source=SOURCE,
		)
		self.plant(events.VIEWER_OPEN, prototype=name, detail="public", visitor="d2tg2", source=SOURCE)
		self.plant(events.VIEWER_OPEN, prototype=name, detail="check")

		after = analytics.viewing(since)
		delta = {key: after[key] - before[key] for key in after}
		self.assertEqual(delta, {"owner": 1, "others": 2, "guests": 2, "viewers": 3})

		top = next(
			row for row in analytics.top_viewed(since, limit=50) if row.url.endswith(self.prototypes[0].slug)
		)
		self.assertEqual((top.opens, top.viewers), (4, 3))
		self.assertIn(("linkedin", 1), [tuple(row) for row in analytics.outside_views(since)])

	def test_the_traffic_report_reads_the_module(self):
		_, data = sketch_traffic.execute({"days": 7})
		groups = {row["group"] for row in data}
		self.assertTrue({"Visitors", "Repeat use", "Viewing", "Agent setup"} <= groups)


class TestPulse(IntegrationTestCase):
	"""One `record` writes the row and hands the same event to Frappe's telemetry."""

	def setUp(self):
		events._buffer()[:] = []
		# `flush` commits, so the cleanup has to as well.
		self.addCleanup(frappe.db.commit)
		self.addCleanup(frappe.db.delete, "Sketch Event", {"detail": "d2t-pulse"})

	def test_a_flushed_row_goes_to_pulse_with_its_fields(self):
		with patch("frappe.utils.telemetry.capture") as capture:
			events.record(
				events.VISIT, user="", detail="d2t-pulse", visitor="d2tv", source="linkedin", device="phone"
			)
			events.flush()

		capture.assert_called_once()
		name, app = capture.call_args.args
		self.assertEqual((name, app), (events.VISIT, "sketch"))
		self.assertEqual(capture.call_args.kwargs["user"], "Guest")
		properties = capture.call_args.kwargs["properties"]
		self.assertEqual(properties["source"], "linkedin")
		self.assertEqual(properties["visitor"], "d2tv")
		self.assertFalse(properties["signed_in"])
		self.assertTrue(frappe.db.exists("Sketch Event", {"detail": "d2t-pulse", "source": "linkedin"}))

	def test_a_pulse_failure_still_writes_the_row(self):
		with patch("frappe.utils.telemetry.capture", side_effect=RuntimeError("down")):
			events.record(events.VISIT, detail="d2t-pulse")
			events.flush()
		self.assertTrue(frappe.db.exists("Sketch Event", {"detail": "d2t-pulse"}))


class TestLiveVisits(IntegrationTestCase):
	"""Real page loads against the test site's web server."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		utils.require_webserver()
		frappe.set_user("Administrator")
		cls.owner = utils.make_user("tl-owner", "d2ttlowner")
		cls.addClassCleanup(utils.drop_user, cls.owner)
		cls.doc = utils.make_prototype(cls.owner, "d2t-tl-live", is_public=True)

	def setUp(self):
		frappe.cache().delete_keys("sketch-visit")
		self.seen = []

	def tearDown(self):
		for visitor in self.seen:
			frappe.db.delete("Sketch Event", {"visitor": visitor})
		frappe.db.commit()

	def visit_rows(self, visitor: str) -> list:
		self.assertTrue(visitor)
		self.seen.append(visitor)
		frappe.db.rollback()  # A fresh snapshot: the server committed in its own connection.
		return frappe.get_all(
			"Sketch Event",
			filters={"visitor": visitor},
			fields=["event", "detail", "source", "referrer", "device", "user", "medium", "campaign"],
			order_by="creation",
		)

	def get(self, path: str, agent: str = BROWSER, cookies: dict | None = None, referrer: str | None = None):
		headers = {"User-Agent": agent}
		if referrer:
			headers["Referer"] = referrer
		return utils.request("GET", path, headers=headers, cookies=cookies or {})

	def test_a_visit_is_counted_once_and_keeps_its_source(self):
		first = self.get("/feed", referrer="https://lnkd.in/xyz")
		self.assertEqual(first.status_code, 200)
		visitor = first.cookies.get(visits.VISITOR_COOKIE)
		self.assertTrue(visitor)
		self.assertIn("linkedin", first.cookies.get(visits.SOURCE_COOKIE))
		jar = {visits.VISITOR_COOKIE: visitor, visits.SOURCE_COOKIE: first.cookies.get(visits.SOURCE_COOKIE)}

		# A reload inside the window is the same visit; a later page from Google
		# is a new page kind, but the first source stays LinkedIn.
		self.get("/feed", cookies=jar, referrer="https://lnkd.in/xyz")
		self.get("/changelog", cookies=jar, referrer="https://www.google.com/")

		rows = self.visit_rows(visitor)
		self.assertEqual([row.detail for row in rows], ["feed", "changelog"])
		self.assertEqual({row.source for row in rows}, {"linkedin"})
		self.assertEqual([row.referrer for row in rows], ["linkedin", "google"])
		self.assertEqual({row.device for row in rows}, {"desktop"})
		self.assertFalse(any(row.user for row in rows))

	def test_utm_on_the_root_survives_the_redirect_to_the_feed(self):
		response = self.get("/?utm_source=LinkedIn&utm_medium=social&utm_campaign=launch", agent=PHONE)
		self.assertEqual(response.status_code, 302)
		visitor = response.cookies.get(visits.VISITOR_COOKIE)
		rows = self.visit_rows(visitor)
		self.assertEqual(len(rows), 1)
		self.assertEqual(
			(rows[0].detail, rows[0].source, rows[0].medium, rows[0].campaign, rows[0].device),
			("home", "linkedin", "social", "launch", "phone"),
		)

	def test_a_link_preview_bot_leaves_no_trace(self):
		url = f"/u/{utils.username_of(self.owner)}/{self.doc.slug}"
		for path in ("/feed", url):
			with self.subTest(path=path):
				response = self.get(path, agent=BOTS[0])
				self.assertEqual(response.status_code, 200)
				self.assertNotIn(visits.VISITOR_COOKIE, response.cookies)
		frappe.db.rollback()
		self.assertFalse(
			frappe.db.exists("Sketch Event", {"prototype": self.doc.name, "event": events.VIEWER_OPEN})
		)

	def test_a_guest_viewer_open_carries_the_visitor(self):
		url = f"/u/{utils.username_of(self.owner)}/{self.doc.slug}"
		response = self.get(url, referrer="https://www.linkedin.com/feed/")
		self.assertEqual(response.status_code, 200)
		rows = self.visit_rows(response.cookies.get(visits.VISITOR_COOKIE))
		self.assertEqual(
			sorted((row.event, row.detail, row.referrer) for row in rows),
			[(events.VIEWER_OPEN, "public", "linkedin"), (events.VISIT, "viewer", "linkedin")],
		)
