# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Fill `tree_modified` on every Prototype from its files on disk.

The field is new. The feed sorts and pages on it, and a row left empty would
sort below every other and fall out of the cursor's comparison.
"""

import frappe

from sketch import prototype_files


def execute():
	for name in frappe.get_all("Sketch Prototype", pluck="name"):
		prototype_files.sync_tree_modified(name)
