# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Move the variants of people deleted before `User.after_delete` moved them.

A deleted person's variants in someone else's Prototype stayed under their username,
hidden. Once someone else takes the username, the folder is that account's to write,
read and delete. Each Prototype's left-behind files move to a folder of their own and
show as suggestions by "Deleted user", as `sketch.variant_folders.move_out` does for a
delete now. Each move is a version of that Prototype.

It runs after `forget_deleted_people` and before `give_prototype_owners_a_username`,
which may hand an old username to an owner who had none.
"""

import frappe

from sketch import variant_folders


def execute():
	for name in frappe.get_all("Sketch Prototype", pluck="name", order_by="creation asc"):
		# A Prototype whose move fails keeps its files where they were and is logged; the rest still move.
		frappe.db.savepoint("move_left_behind")
		try:
			variant_folders.move_left_behind(name)
		except Exception:
			variant_folders.put_back(name)
			frappe.db.rollback(save_point="move_left_behind")
			frappe.log_error(
				title="Could not move a deleted person's variants",
				reference_doctype="Sketch Prototype",
				reference_name=name,
			)
