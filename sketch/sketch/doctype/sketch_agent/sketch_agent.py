# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""One agent app that used one person's token: its MCP client name and when.

Written by `sketch.agents` only, from `/mcp` requests. A Sketch User has no desk
access to this table; Settings reads their own rows through `sketch.api`.
"""

import frappe
from frappe.model.document import Document


class SketchAgent(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		client: DF.Data
		first_seen: DF.Datetime
		last_used: DF.Datetime
		user: DF.Data
		version: DF.Data | None
	# end: auto-generated types

	pass


def on_doctype_update():
	"""One row per person and client name."""
	frappe.db.add_unique("Sketch Agent", ["user", "client"], constraint_name="unique_sketch_agent")
