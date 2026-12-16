# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""/desk stops reloading itself once setup is complete.

With setup complete and the home page still "setup-wizard", the wizard page
sends the browser to /desk, which opens the wizard again. The patch points the
home page at the desktop, and only on a site whose setup is complete.
"""

from unittest import mock

import frappe
from frappe.tests import IntegrationTestCase

from sketch.patches.v1_0 import point_desk_home_past_the_setup_wizard as patch


class TestDeskHomePage(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		before = frappe.db.get_default(patch.KEY)
		self.addCleanup(self.restore, before)
		frappe.db.set_default(patch.KEY, "setup-wizard")

	def restore(self, value):
		if value is None:
			frappe.db.sql("delete from `tabDefaultValue` where parent='__default' and defkey=%s", patch.KEY)
			frappe.clear_cache()
		else:
			frappe.db.set_default(patch.KEY, value)
		frappe.db.commit()

	def run_patch(self, setup_complete: bool):
		with mock.patch("frappe.is_setup_complete", return_value=setup_complete):
			patch.execute()

	def test_a_set_up_site_gets_the_desktop_as_home(self):
		self.run_patch(setup_complete=True)
		self.assertEqual(frappe.db.get_default(patch.KEY), "desktop")

	def test_a_site_still_in_setup_keeps_the_wizard(self):
		self.run_patch(setup_complete=False)
		self.assertEqual(frappe.db.get_default(patch.KEY), "setup-wizard")

	def test_another_home_page_is_left_alone(self):
		frappe.db.set_default(patch.KEY, "workspace")
		self.run_patch(setup_complete=True)
		self.assertEqual(frappe.db.get_default(patch.KEY), "workspace")

	def test_running_twice_is_harmless(self):
		self.run_patch(setup_complete=True)
		self.run_patch(setup_complete=True)
		self.assertEqual(frappe.db.get_default(patch.KEY), "desktop")
