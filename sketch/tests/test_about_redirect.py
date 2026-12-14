# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""`/about` is gone as a page, and the old link still lands somewhere.

The page's links moved into the top bar (`frontend/src/components/AppTopBar.vue`):
What's new, the GitHub repository and Report a problem. The route stays served,
to a Guest too, because the redirect to /feed is the SPA router's
(`frontend/src/router.ts`): a direct load of /about has to reach the bundle, or
it is a 404 instead of the feed.

`www` routing only runs inside a real request, so every case drives the live
server.
"""

from frappe.tests import IntegrationTestCase

from sketch.tests import utils

#: Proof the SPA bundle was served. Both come from sketch/www/sketch.html.
BUNDLE_MARKS = ('id="app"', "/assets/sketch/frontend/")


class TestAboutRedirect(IntegrationTestCase):
	def setUp(self):
		utils.require_webserver()

	def test_an_old_link_still_resolves(self):
		"""`website_route_rules` has to keep naming /about, or an old link is a
		404 (`sketch/hooks.py`)."""
		self.assertEqual(utils.request("GET", "/about").status_code, 200)

	def test_a_guest_gets_the_bundle_that_redirects(self):
		"""A Guest must not be bounced to /login: the router sends them to /feed."""
		body = utils.request("GET", "/about").text

		for mark in BUNDLE_MARKS:
			self.assertIn(mark, body)

	def test_the_old_help_route_is_gone(self):
		"""One route, not two. /help was deleted, not left as a second copy."""
		self.assertEqual(utils.request("GET", "/help").status_code, 404)

	def test_the_login_page_no_longer_links_to_it(self):
		"""/login is the one page left on the web template. Its About action went
		with the page."""
		self.assertNotIn('href="/about"', utils.request("GET", "/login").text)
