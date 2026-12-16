# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""A clean list of sources on the Reports page.

- Sketch's own addresses (`sketch.frappe.io`, the site's own names, any
  `*.frappe.cloud` host) are a move inside Sketch, never a source, when a visit
  is recorded and, for rows stored before that rule, when it is counted.
- `utm_source=test` is test traffic: not recorded, and left out of the counts.
- The visitors chart names the five busiest named sources, folds the rest into
  Other, and puts `direct` then `unknown` last.
"""

import secrets

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, get_datetime, getdate, now_datetime
from werkzeug.test import EnvironBuilder
from werkzeug.wrappers import Request

from sketch import analytics, events, visits

BROWSER = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"

#: The raw VM address production once stored as a source. Any `*.frappe.cloud` host matches.
VM = "admin-vm-d2tcs.bom.frappe.cloud"


def fake_request(query: str = "", referrer: str | None = None, cookie_source: str | None = None) -> None:
	headers = {"User-Agent": BROWSER}
	if referrer:
		headers["Referer"] = referrer
	cookies = [f"{visits.VISITOR_COOKIE}={secrets.token_hex(8)}"]
	if cookie_source:
		cookies.append(f"{visits.SOURCE_COOKIE}={cookie_source}||")
	headers["Cookie"] = "; ".join(cookies)
	frappe.local.request = Request(
		EnvironBuilder(
			path="/feed", query_string=query, headers=headers, base_url="http://d2tcs.example"
		).get_environ()
	)
	for name in ("sketch_first_touch", visits.LOCAL_VISITOR):
		if hasattr(frappe.local, name):
			delattr(frappe.local, name)


class RequestCase(IntegrationTestCase):
	def setUp(self):
		events._buffer()[:] = []
		self.addCleanup(lambda: events._buffer().clear())
		saved = getattr(frappe.local, "request", None)
		self.addCleanup(setattr, frappe.local, "request", saved)

	def recorded(self, event: str = events.VISIT) -> list:
		return [row for row in events._buffer() if row["event"] == event]


class TestOwnHosts(RequestCase):
	def test_our_own_addresses_are_a_move_inside_sketch(self):
		own = [
			"https://sketch.frappe.io/feed",
			f"https://{VM}/login",
			"https://sketch.mumbai.frappe.cloud/",
			f"http://{frappe.local.site}/feed",
			"http://d2tcs.example/changelog",
		]
		for referrer in own:
			with self.subTest(referrer=referrer):
				fake_request(referrer=referrer)
				self.assertTrue(visits.arrival(frappe.local.request)[3])

	def test_a_host_that_only_looks_like_ours_is_still_a_source(self):
		for referrer, name in {
			"https://frappe.cloud.example.com/": "frappe.cloud.example.com",
			"https://notfrappe.cloud/": "notfrappe.cloud",
			"https://www.linkedin.com/feed/": "linkedin",
		}.items():
			with self.subTest(referrer=referrer):
				fake_request(referrer=referrer)
				self.assertEqual(visits.arrival(frappe.local.request), (name, None, None, False))

	def test_a_first_visit_from_our_own_address_is_unknown_with_no_referrer(self):
		fake_request(referrer=f"https://{VM}/feed")
		visits.track("feed")
		row = self.recorded()[0]
		self.assertEqual((row["source"], row["referrer"]), (visits.UNKNOWN, None))

	def test_the_sites_host_name_counts_as_ours(self):
		frappe.local.conf.host_name = "https://d2tcs-public.example"
		self.addCleanup(frappe.local.conf.pop, "host_name")
		self.assertTrue(visits.is_own("d2tcs-public.example"))
		self.assertFalse(visits.is_own("d2tcs-other.example"))


class TestSpellings(IntegrationTestCase):
	def test_other_spellings_are_one_source(self):
		for value, name in {
			"product-hunt": "producthunt",
			"ProductHunt": "producthunt",
			"producthunt.com": "producthunt",
			"hn": "hackernews",
			"Hacker-News": "hackernews",
		}.items():
			with self.subTest(value=value):
				self.assertEqual(visits.normalise(value), name)

	def test_stored_spellings_merge_when_counted(self):
		today = get_datetime(getdate())
		before = {row["source"]: row["visitors"] for row in analytics.sources(today)}
		for source in ("product-hunt", "producthunt", "hn"):
			doc = frappe.get_doc(
				{
					"doctype": "Sketch Event",
					"event": events.VISIT,
					"detail": "feed",
					"visitor": "d2tcs" + secrets.token_hex(6),
					"source": source,
				}
			).insert(ignore_permissions=True)
			self.addCleanup(frappe.db.delete, "Sketch Event", {"name": doc.name})
		after = {row["source"]: row["visitors"] for row in analytics.sources(today)}
		self.assertEqual(after["producthunt"] - before.get("producthunt", 0), 2)
		self.assertEqual(after["hackernews"] - before.get("hackernews", 0), 1)
		self.assertNotIn("product-hunt", after)
		self.assertNotIn("hn", after)


class TestTestTraffic(RequestCase):
	def test_a_test_link_is_not_recorded(self):
		for query in ("utm_source=test", "utm_source=Testing&utm_medium=x"):
			with self.subTest(query=query):
				events._buffer().clear()
				fake_request(query=query)
				visits.track("feed")
				visits.sign_in_clicked("feed_hero")
				self.assertEqual(events._buffer(), [])

	def test_a_tester_stays_out_on_later_pages(self):
		fake_request(cookie_source="test")
		visits.track("changelog")
		self.assertEqual(self.recorded(), [])

	def test_a_real_link_is_still_recorded(self):
		fake_request(query="utm_source=linkedin")
		visits.track("feed")
		self.assertEqual(self.recorded()[0]["source"], "linkedin")


class TestOldRowsReadClean(IntegrationTestCase):
	"""Rows stored before the rules above count right without rewriting them."""

	def setUp(self):
		frappe.set_user("Administrator")
		self.today = get_datetime(getdate())

	def plant(self, source: str, visitor: str | None = None) -> None:
		doc = frappe.get_doc(
			{
				"doctype": "Sketch Event",
				"event": events.VISIT,
				"detail": "feed",
				"visitor": visitor or "d2tcs" + secrets.token_hex(6),
				"source": source,
			}
		).insert(ignore_permissions=True)
		frappe.db.set_value("Sketch Event", doc.name, "creation", now_datetime(), update_modified=False)
		self.addCleanup(frappe.db.delete, "Sketch Event", {"name": doc.name})

	def counts(self) -> dict:
		return {row["source"]: row["visitors"] for row in analytics.sources(self.today)}

	def test_our_own_addresses_count_as_unknown(self):
		before = self.counts()
		unknown = analytics.report(7, visits.UNKNOWN)["summary"]["visitors"]
		for source in (VM, "sketch.mumbai.frappe.cloud", frappe.local.site):
			self.plant(source)

		after = self.counts()
		self.assertEqual(after.get(visits.UNKNOWN, 0) - before.get(visits.UNKNOWN, 0), 3)
		self.assertFalse(any(name.endswith("frappe.cloud") or name == frappe.local.site for name in after))
		self.assertEqual(analytics.report(7, visits.UNKNOWN)["summary"]["visitors"] - unknown, 3)
		chart = analytics.report(7)["charts"]
		self.assertNotIn(VM, chart["sources"])

	def test_test_traffic_is_left_out(self):
		before = analytics.report(7)["summary"]["visitors"]
		self.plant("test")
		self.plant("testing")
		found = analytics.report(7)
		self.assertEqual(found["summary"]["visitors"], before)
		self.assertFalse({"test", "testing"} & {row["source"] for row in found["sources"]})
		self.assertNotIn("test", found["charts"]["sources"])
		self.assertEqual(analytics.report(7, "test")["summary"]["visitors"], 0)

	def test_direct_and_unknown_sort_last_in_the_table(self):
		for source in (
			visits.UNKNOWN,
			visits.UNKNOWN,
			visits.UNKNOWN,
			visits.DIRECT,
			visits.DIRECT,
			"d2tcsname",
		):
			self.plant(source)
		names = [row["source"] for row in analytics.sources(add_days(self.today, -1))]
		self.assertEqual(names[-2:], [visits.DIRECT, visits.UNKNOWN])
		self.assertLess(names.index("d2tcsname"), names.index(visits.DIRECT))


class TestChartFold(IntegrationTestCase):
	"""`analytics.chart_series` on (day, source, visitors) rows."""

	def rows(self, *pairs) -> list:
		return [("2026-12-16", name, count) for name, count in pairs]

	def test_no_visits_draws_no_series(self):
		self.assertEqual(analytics.chart_series([]), ([], set()))

	def test_one_source_is_its_own_series(self):
		self.assertEqual(analytics.chart_series(self.rows(("linkedin", 4)))[0], ["linkedin"])

	def test_four_named_sources_need_no_other(self):
		named = [(f"src{index}", 10 - index) for index in range(4)]
		self.assertEqual(
			analytics.chart_series(self.rows(*named, ("direct", 2)))[0],
			["src0", "src1", "src2", "src3", "direct"],
		)

	def test_a_fifth_named_source_folds_into_other(self):
		named = [(f"src{index}", 10 - index) for index in range(5)]
		series, shown = analytics.chart_series(self.rows(*named))
		self.assertEqual(series, ["src0", "src1", "src2", "src3", "Other"])
		self.assertNotIn("src4", shown)

	def test_not_known_folds_into_other_and_direct_is_last(self):
		named = [(f"src{index}", 100 - index) for index in range(3)]
		series, shown = analytics.chart_series(self.rows(("unknown", 500), ("direct", 300), *named))
		self.assertEqual(series, ["src0", "src1", "src2", "Other", "direct"])
		self.assertNotIn("unknown", shown)

	def test_two_hundred_sources_still_draw_six_series(self):
		named = [(f"src{index:03}", 1000 - index) for index in range(200)]
		series, _ = analytics.chart_series(self.rows(*named, ("direct", 1), ("unknown", 9)))
		self.assertEqual(series, ["src000", "src001", "src002", "src003", "Other", "direct"])

	def test_a_picked_source_keeps_its_own_name(self):
		self.assertEqual(analytics.chart_series(self.rows(("unknown", 3)), fold=False)[0], ["unknown"])

	def plant_unknown(self) -> None:
		doc = frappe.get_doc(
			{
				"doctype": "Sketch Event",
				"event": events.VISIT,
				"detail": "feed",
				"visitor": "d2tcsunk",
				"source": "",
			}
		).insert(ignore_permissions=True)
		self.addCleanup(frappe.db.delete, "Sketch Event", {"name": doc.name})

	def test_the_chart_keeps_every_visitor_when_it_folds(self):
		"""Folding names fewer series; it never drops a visitor."""
		today = get_datetime(getdate())
		for index in range(7):
			for _ in range(7 - index):
				doc = frappe.get_doc(
					{
						"doctype": "Sketch Event",
						"event": events.VISIT,
						"detail": "feed",
						"visitor": "d2tcs" + secrets.token_hex(6),
						"source": f"d2tcsfold{index}",
					}
				).insert(ignore_permissions=True)
				self.addCleanup(frappe.db.delete, "Sketch Event", {"name": doc.name})

		self.plant_unknown()
		charts = analytics.daily(today)
		self.assertIn("Other", charts["sources"])
		self.assertNotIn(visits.UNKNOWN, charts["sources"])
		self.assertLessEqual(len(charts["sources"]), analytics.CHART_SOURCES + 2)
		drawn = sum(value for key, value in charts["visitors"][-1].items() if key != "date")
		self.assertEqual(drawn, sum(row["visitors"] for row in analytics.sources(today)))
