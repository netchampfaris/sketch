# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Turn password login back on where it was turned off before any way in was enabled.

Install used to turn it off at once, while the GitHub key is created disabled.
Core then refuses every save of System Settings (`validate_user_pass_login`), and
nobody can sign in. Install now waits for an enabled GitHub key
(`sketch.install.disable_email_login`). A site where GitHub, another Social Login
Key, LDAP or the email link is on is left as it is, so production stays GitHub-only.
"""

import frappe


def execute():
	if not frappe.db.get_single_value("System Settings", "disable_user_pass_login"):
		return

	if frappe.db.exists("Social Login Key", {"enable_social_login": 1}):
		return
	if frappe.db.get_single_value("LDAP Settings", "enabled"):
		return
	if frappe.db.get_single_value("System Settings", "login_with_email_link"):
		return

	frappe.db.set_single_value("System Settings", "disable_user_pass_login", 0)
