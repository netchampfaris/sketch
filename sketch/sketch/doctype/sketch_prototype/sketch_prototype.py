# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class SketchPrototype(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		annotations: DF.LongText | None
		annotations_epoch: DF.Int
		is_public: DF.Check
		pending_changes: DF.LongText | None
		moved_from_pin: DF.Data | None
		pin: DF.Data
		slug: DF.Data
		title: DF.Data
		tree_modified: DF.Datetime | None
	# end: auto-generated types

	def before_insert(self):
		"""An empty tree sorts by its creation, the way the gallery card reads it."""
		self.tree_modified = self.tree_modified or self.creation

	def on_trash(self):
		"""Delete the on-disk tree. Without this, orphan directories build up.

		A force delete skips the link check, so the Version rows go too. The
		card images (`sketch/thumbnails.py`) and the version snapshots
		(`sketch/snapshots.py`) live outside the tree, so they need their own
		lines.
		"""
		from functools import partial

		from sketch import snapshots, thumbnails
		from sketch.prototype_files import delete_tree

		frappe.db.delete("Sketch Prototype Version", {"prototype": self.name})
		frappe.db.delete("Sketch Comment", {"prototype": self.name})
		frappe.db.delete("Sketch Prototype Editor", {"prototype": self.name})
		frappe.db.delete("Sketch Seen", {"prototype": self.name})
		frappe.db.delete("Sketch Variant Stamp", {"prototype": self.name})
		delete_tree(self.name)
		thumbnails.forget(self.name)
		# After the commit, so a delete that rolls back keeps its history.
		frappe.db.after_commit.add(partial(snapshots.forget, self.name))


def on_doctype_update():
	"""One slug per owner, and the two indexes the public feed pages on (`sketch/feed.py`).

	Two users can both hold the slug `dashboard`. The feed reads newest first,
	from everyone or from one owner, and its cursor is the whole sort key.
	"""
	frappe.db.add_unique("Sketch Prototype", ["owner", "slug"], constraint_name="unique_owner_slug")
	frappe.db.add_index("Sketch Prototype", ["is_public", "tree_modified", "creation", "name"], "public_feed")
	frappe.db.add_index(
		"Sketch Prototype", ["is_public", "owner", "tree_modified", "creation", "name"], "public_feed_owner"
	)
