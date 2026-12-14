# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Password login goes off once GitHub can sign people in, and not before.

Core refuses every save of System Settings while password login is off and no
Social Login Key is enabled (`SystemSettings.validate_user_pass_login`). Install
creates the GitHub key disabled, so turning password login off at install left
the settings unsaveable and nobody able to sign in.
"""

from unittest import mock

import frappe
from frappe.tests import IntegrationTestCase

from sketch import install
from sketch.patches.v1_0 import let_system_settings_save_until_github_is_on as patch

SS = "System Settings"
FIELDS = ("disable_user_pass_login", "login_with_email_link")


class TestPasswordLogin(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.clear_document_cache, SS, SS)
		self.addCleanup(frappe.clear_document_cache, "Social Login Key", install.GITHUB_LOGIN_KEY)
		frappe.db.commit = mock.MagicMock()  # Install commits; this test keeps everything in its transaction.
		self.addCleanup(delattr, frappe.db, "commit")
		self.addCleanup(frappe.db.rollback)
		if not frappe.db.exists("Social Login Key", install.GITHUB_LOGIN_KEY):
			install.setup_github_login()
		for name in frappe.get_all("Social Login Key", filters={"enable_social_login": 1}, pluck="name"):
			frappe.db.set_value("Social Login Key", name, "enable_social_login", 0)
		frappe.db.set_single_value(SS, "disable_user_pass_login", 0)
		frappe.db.set_single_value(SS, "login_with_email_link", 0)

	def settings(self) -> dict:
		return {f: frappe.db.get_single_value(SS, f) for f in FIELDS}

	def save_settings(self):
		doc = frappe.get_single(SS)
		doc.language = doc.language or "en"
		doc.time_zone = doc.time_zone or "Asia/Kolkata"
		doc.save(ignore_permissions=True)

	def enable_github(self):
		key = frappe.get_doc("Social Login Key", install.GITHUB_LOGIN_KEY)
		key.client_id = key.client_id or "d2t-client"
		key.client_secret = "d2t-secret"
		key.enable_social_login = 1
		key.save(ignore_permissions=True)

	def test_a_fresh_install_leaves_password_login_on_and_the_settings_saveable(self):
		install.disable_email_login()

		self.assertEqual(self.settings()["disable_user_pass_login"], 0)
		self.save_settings()

	def test_enabling_github_turns_password_login_and_the_email_link_off(self):
		frappe.db.set_single_value(SS, "login_with_email_link", 1)
		self.enable_github()

		self.assertEqual(self.settings(), {"disable_user_pass_login": 1, "login_with_email_link": 0})
		self.save_settings()

	def test_install_on_a_site_with_github_on_turns_password_login_off(self):
		self.enable_github()
		frappe.db.set_single_value(SS, "disable_user_pass_login", 0)

		install.disable_email_login()

		self.assertEqual(self.settings()["disable_user_pass_login"], 1)

	def test_a_later_save_of_the_enabled_key_leaves_the_admins_choice(self):
		"""A new client secret is no reason to turn password login off again after an admin turned it on."""
		self.enable_github()
		frappe.db.set_single_value(SS, "disable_user_pass_login", 0)
		key = frappe.get_doc("Social Login Key", install.GITHUB_LOGIN_KEY)
		key.client_secret = "d2t-rotated"
		key.save(ignore_permissions=True)

		self.assertEqual(self.settings()["disable_user_pass_login"], 0)

	def test_turning_github_off_leaves_password_login_off(self):
		self.enable_github()
		key = frappe.get_doc("Social Login Key", install.GITHUB_LOGIN_KEY)
		key.enable_social_login = 0
		key.save(ignore_permissions=True)

		self.assertEqual(self.settings()["disable_user_pass_login"], 1)

	def test_the_patch_opens_a_site_that_was_locked_out(self):
		frappe.db.set_single_value(SS, "disable_user_pass_login", 1)

		patch.execute()

		self.assertEqual(self.settings()["disable_user_pass_login"], 0)
		self.save_settings()

	def test_the_patch_leaves_a_github_site_as_it_is(self):
		self.enable_github()

		patch.execute()

		self.assertEqual(self.settings()["disable_user_pass_login"], 1)
