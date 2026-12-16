# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""The link preview a chat app or social site draws for sketch.frappe.io and /feed.

A crawler is a Guest that runs no script, so the title, description and image
must be in the served <head>. The owner changes them from the desk through
core's Website Route Meta: "/" for every page, "feed" for /feed alone.
"""

import frappe
from frappe.tests import IntegrationTestCase

from sketch import link_preview, prototype
from sketch.tests import utils


class TestHomeLinkPreview(IntegrationTestCase):
	def route_meta(self, route: str, rows: dict[str, str]) -> None:
		"""A Website Route Meta record, never committed, removed after the test."""
		frappe.delete_doc("Website Route Meta", route, ignore_missing=True, force=True)
		doc = frappe.get_doc(
			{
				"doctype": "Website Route Meta",
				"name": route,
				"meta_tags": [{"key": key, "value": value} for key, value in rows.items()],
			}
		).insert(ignore_permissions=True)
		self.addCleanup(frappe.delete_doc, "Website Route Meta", doc.name, force=True, ignore_missing=True)

	def test_the_defaults_name_a_title_description_and_absolute_image(self):
		head = link_preview.head_html("/feed")
		site = prototype.site_url()

		self.assertIn('<meta property="og:title" content="Frappe Sketch" />', head)
		self.assertIn('<meta property="og:site_name" content="Frappe Sketch" />', head)
		self.assertIn('<meta property="og:type" content="website" />', head)
		self.assertIn(f'<meta name="description" content="{link_preview.DESCRIPTION}" />', head)
		self.assertIn(f'<meta property="og:description" content="{link_preview.DESCRIPTION}" />', head)
		self.assertIn('<meta name="twitter:card" content="summary_large_image" />', head)
		self.assertIn(f'<meta property="og:url" content="{site}/feed" />', head)
		self.assertIn(
			f'<meta property="og:image" content="{site}/assets/sketch/images/link-preview.jpg" />', head
		)
		self.assertIn('<meta property="og:image:width" content="1200" />', head)
		self.assertIn('<meta property="og:image:height" content="630" />', head)
		self.assertTrue(site.startswith(("http://", "https://")))
		self.assertLessEqual(len(link_preview.DESCRIPTION), 160)

	def test_the_image_is_in_the_app(self):
		path = frappe.get_app_path("sketch", "public", "images", "link-preview.jpg")
		with open(path, "rb") as handle:
			self.assertEqual(handle.read(3), b"\xff\xd8\xff")

	def test_the_site_wide_record_overrides_the_defaults_on_every_page(self):
		self.route_meta("/", {"og:title": "Sketch, by Frappe", "description": "Site-wide words"})

		for path in ("/", "/feed", "/changelog"):
			tags = link_preview.tags(path)
			self.assertEqual(tags["og:title"], "Sketch, by Frappe")
			self.assertEqual(tags["description"], "Site-wide words")
			self.assertEqual(tags["og:description"], link_preview.DESCRIPTION)

	def test_a_route_record_wins_over_the_site_wide_one(self):
		self.route_meta("/", {"og:title": "Site-wide title"})
		self.route_meta("feed", {"og:title": "The feed", "twitter:site": "@frappetech"})

		feed = link_preview.tags("/feed")
		self.assertEqual(feed["og:title"], "The feed")
		self.assertEqual(feed["twitter:site"], "@frappetech")
		self.assertEqual(link_preview.tags("/changelog")["og:title"], "Site-wide title")

	def test_a_desk_image_is_made_absolute_and_drops_the_default_details(self):
		self.route_meta("/", {"og:image": "/files/card.png"})

		tags = link_preview.tags("/feed")
		self.assertEqual(tags["og:image"], f"{prototype.site_url()}/files/card.png")
		self.assertNotIn("og:image:width", tags)
		self.assertNotIn("og:image:alt", tags)

	def test_a_route_typed_with_a_slash_counts_too(self):
		"""Core reads "feed", but the desk saves "/feed" as typed."""
		self.route_meta("/changelog", {"og:title": "What changed"})

		self.assertEqual(link_preview.tags("/changelog")["og:title"], "What changed")

	def test_desk_values_are_escaped(self):
		"""Tags are stripped and the rest escaped once, as core's meta_block.html does."""
		self.route_meta(
			"/",
			{"og:title": 'Q&A "draft" <b>bold</b>', "og:description": "two\nlines", 'x" onload="y': "z"},
		)
		head = link_preview.head_html("/feed")

		self.assertIn('<meta property="og:title" content="Q&amp;A &quot;draft&quot; bold" />', head)
		self.assertIn('<meta property="og:description" content="two lines" />', head)
		self.assertIn('<meta name="x&quot; onload=&quot;y" content="z" />', head)


class TestHomeLinkPreviewServed(IntegrationTestCase):
	"""What a crawler, a Guest, reads off the wire."""

	def setUp(self):
		utils.require_webserver()

	def test_the_feed_serves_the_tags_in_its_head(self):
		response = utils.request("GET", "/feed?utm_source=linkedin")
		head = response.text.split("</head>", 1)[0]

		self.assertEqual(response.status_code, 200)
		self.assertIn('<meta property="og:title" content="Frappe Sketch" />', head)
		self.assertIn(f'<meta property="og:url" content="{prototype.site_url()}/feed" />', head)
		self.assertNotIn("{{", head)

	def test_a_guest_at_the_root_still_goes_to_the_feed(self):
		response = utils.request("GET", "/")

		self.assertEqual(response.status_code, 302)
		self.assertEqual(response.headers["Location"], "/feed")
