# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""/u/<username>: a Prototype link trimmed back to its owner (sketch/profile_link.py).

The reader's own address goes home, anyone else goes to the owner's public
prototypes on the feed, and everything else is the same 404 a missing user gets.
"""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase, set_user
from frappe.utils import set_request
from frappe.website.serve import get_response

from sketch.profile_link import ProfileLinkRenderer
from sketch.tests import utils


class TestProfileLink(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.owner = utils.make_user("profileowner", "d2tprofileowner")
		cls.addClassCleanup(utils.drop_user, cls.owner)
		cls.quiet = utils.make_user("profilequiet", "d2tprofilequiet")
		cls.addClassCleanup(utils.drop_user, cls.quiet)
		cls.reader = utils.make_user("profilereader", "d2tprofilereader")
		cls.addClassCleanup(utils.drop_user, cls.reader)

		public = utils.make_prototype(cls.owner, "d2t-profile-public", is_public=True)
		cls.addClassCleanup(utils.drop_prototype, public.name)
		private = utils.make_prototype(cls.quiet, "d2t-profile-private", is_public=False)
		cls.addClassCleanup(utils.drop_prototype, private.name)

	def setUp(self):
		self.enterContext(patch.object(frappe.local, "request", None, create=True))
		self.enterContext(patch.object(frappe.local, "no_cache", False, create=True))
		self.enterContext(patch.object(frappe.local, "form_dict", frappe._dict()))
		self.enterContext(patch.object(frappe.local, "response_headers", frappe._dict()))
		self.enterContext(patch.dict(frappe.local.response, from_cache=False))

	def get(self, path: str, user: str = "Guest"):
		frappe.local.no_cache = False
		frappe.local.response.from_cache = False
		frappe.local.response_headers = frappe._dict()
		set_request(method="GET", path=path)
		self.addCleanup(frappe.cache.hdel, "website_404", frappe.local.request.url)
		with set_user(user):
			return get_response(path)

	def assertRedirect(self, response, location: str):
		self.assertEqual(response.status_code, 302, response.get_data(as_text=True)[:400])
		self.assertEqual(response.headers["Location"], location)

	def test_the_owner_goes_home(self):
		for path in ("/u/d2tprofileowner", "/u/d2tprofileowner/"):
			with self.subTest(path=path):
				self.assertRedirect(self.get(path, self.owner), "/")

	def test_an_owner_with_nothing_public_still_goes_home(self):
		self.assertRedirect(self.get("/u/d2tprofilequiet/", self.quiet), "/")

	def test_someone_else_goes_to_the_owners_feed(self):
		for path in ("/u/d2tprofileowner", "/u/d2tprofileowner/"):
			with self.subTest(path=path):
				self.assertRedirect(self.get(path, self.reader), "/feed?owner=d2tprofileowner")

	def test_a_guest_goes_to_the_owners_feed(self):
		self.assertRedirect(self.get("/u/d2tprofileowner/"), "/feed?owner=d2tprofileowner")

	def test_the_username_is_case_insensitive_like_the_viewer(self):
		"""The redirect carries the stored username, because the feed matches it exactly."""
		self.assertRedirect(self.get("/u/D2TProfileOwner/"), "/feed?owner=d2tprofileowner")

	def test_nothing_public_and_no_such_user_answer_the_same_404(self):
		for user in ("Guest", self.reader):
			with self.subTest(user=user):
				quiet = self.get("/u/d2tprofilequiet/", user)
				missing = self.get("/u/d2tnosuchprofile/", user)
				self.assertEqual(quiet.status_code, 404)
				self.assertEqual(missing.status_code, 404)
				self.assertNotIn("Location", quiet.headers)

	def test_a_prototype_link_is_left_to_the_viewer(self):
		"""The control: /u/<username>/<slug> is never taken over by the redirect."""
		with set_user(self.reader):
			self.assertFalse(ProfileLinkRenderer("u/d2tprofileowner/d2t-profile-public").can_render())
			self.assertTrue(ProfileLinkRenderer("u/d2tprofileowner/").can_render())
