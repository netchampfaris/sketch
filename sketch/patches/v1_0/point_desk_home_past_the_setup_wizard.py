# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Point Desk's home page at the desktop once setup is complete.

Frappe sets the site default `desktop:home_page` to "setup-wizard" at install.
On a site whose setup is marked complete, opening /desk then loads the setup
wizard page, which sees setup is done and sends the browser back to /desk,
which loads the wizard again: /desk reloads a few times a second, forever.
Setting the default to "desktop" breaks the loop. A site still in setup, or one
whose admin chose another home page, is left as it is.
"""

import frappe

KEY = "desktop:home_page"


def execute():
	if frappe.db.get_default(KEY) != "setup-wizard":
		return
	if not frappe.is_setup_complete():
		return
	frappe.db.set_default(KEY, "desktop")
