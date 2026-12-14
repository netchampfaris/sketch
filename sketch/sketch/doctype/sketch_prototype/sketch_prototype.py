# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document

#: Undone when the account cap refuses a row already inserted.
ROOM = "sketch_prototype_room"

#: Fields Sketch alone writes, through `frappe.db.set_value`, with what a new Prototype starts with.
SERVER_FIELDS = {"pending_changes": None, "annotations": None, "annotations_epoch": 0, "moved_from_pin": None}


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
		"""The rules of a new Prototype, on every path that makes one: the app, MCP, REST and Desk.

		The owner's row held for the account cap (`after_insert` counts it), a
		slug made from the title (or a slug sent with it), freed per owner, and
		an installed Pin. An empty tree sorts by its creation,
		the way the gallery card reads it, whatever `tree_modified` was sent.
		"""
		from sketch import prototype

		prototype.hold_room(self.owner)
		frappe.db.savepoint(ROOM)
		self.slug = prototype.free_slug(prototype.slugify(self.slug or self.title), self.owner)
		self.pin = self.pin or prototype.newest_pin()
		for field, start in SERVER_FIELDS.items():
			self.set(field, start)
		self.tree_modified = self.creation

	def after_insert(self):
		"""The account cap, counted now the row is in (`prototype.check_room`) and before anything else is written.

		A refused row is undone here, so it is gone whoever catches the error.
		"""
		from sketch import prototype

		try:
			prototype.check_room(self.owner)
		except frappe.ValidationError:
			frappe.db.rollback(save_point=ROOM)
			raise

		frappe.db.release_savepoint(ROOM)

	def validate(self):
		from sketch import prototype

		if self.has_value_changed("pin"):
			prototype.check_pin(self.pin)

		self._keep_fixed_fields()

	def _keep_fixed_fields(self):
		"""Refuse a save that moves the slug, which is in every shared link. Keep what Sketch alone writes.

		A save writes every field, so one from a doc loaded before an agent's
		commit would put back the pending list as it was then. The stored value
		stays, whoever sent another. `tree_modified` too: the files set it
		(`prototype_files.sync_tree_modified`), and the public feed sorts on it.
		"""
		before = self.get_doc_before_save()
		if not before:
			return

		if before.slug != self.slug:
			frappe.throw(frappe._("The slug can't be changed: it is in every shared link"), frappe.ValidationError)

		for field in (*SERVER_FIELDS, "tree_modified"):
			self.set(field, before.get(field))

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
