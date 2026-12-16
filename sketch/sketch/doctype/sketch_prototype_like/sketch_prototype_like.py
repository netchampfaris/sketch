# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""One person's like of one public Prototype.

Every write goes through `sketch.likes`, which keeps `Sketch Prototype.like_count`
in step in the same transaction. A Sketch User has no desk access to this table.
"""

import frappe
from frappe.model.document import Document


class SketchPrototypeLike(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		prototype: DF.Data
		user: DF.Link
	# end: auto-generated types

	pass


def on_doctype_update():
	"""One like per person and Prototype, and the Popular tab's recent-window count (`sketch/feed.py`)."""
	frappe.db.add_unique(
		"Sketch Prototype Like", ["prototype", "user"], constraint_name="unique_prototype_like"
	)
	frappe.db.add_index("Sketch Prototype Like", ["prototype", "creation"], "prototype_like_recent")
