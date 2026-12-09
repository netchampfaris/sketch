# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Remove from Shared: a card a person took off their list stays off until something new is for them.

- Removing hides it from Shared (conversations and invitations) and from nothing else: access stays.
- A mention, a reply in a thread they are in (wrote in, or were mentioned in), or an invitation after the removal brings it back.
- A comment by someone else in another thread does not.
- Undo puts it back.
"""

import frappe
from frappe.tests import set_user

from sketch import api, shared_list, viewer_api
from sketch.tests.test_comments import CommentCase


class TestRemoveFromShared(CommentCase):
	def listed(self, user):
		with set_user(user):
			return [r["name"] for r in api.conversations()]

	def invited(self, user):
		with set_user(user):
			return [r["name"] for r in api.shared_prototypes()]

	def remove(self, user):
		with set_user(user):
			api.remove_from_shared(self.doc.name)

	def removed_rows(self):
		return frappe.get_all("Sketch Seen", filters={"prototype": self.doc.name, "kind": "Removed"})

	def setUp(self):
		super().setUp()
		self.addCleanup(setattr, frappe.flags, "commit", False)

	def reply(self, username, thread, text="Agreed"):
		return self.call(viewer_api.comment_reply, username, thread=thread, text=text)

	def removed_after_a_comment(self) -> str:
		"""The reader left one comment, then took the prototype off their list. Returns the thread id."""
		thread = self.start(self.reader_name)["id"]
		self.assertEqual(self.listed(self.reader), [self.doc.name])
		self.remove(self.reader)
		self.assertEqual(self.listed(self.reader), [])
		return thread

	def test_removing_hides_it_and_changes_nothing_else(self):
		self.removed_after_a_comment()
		self.assertEqual(len(self.rows()), 1, "the comment stays")
		with set_user(self.reader):
			self.assertTrue(viewer_api.comments_list(self.doc.name), "the reader still sees the comments")

	def test_it_stays_gone_on_the_next_read(self):
		self.removed_after_a_comment()
		frappe.clear_cache()
		self.assertEqual(self.listed(self.reader), [])

	def test_undo_puts_it_back(self):
		self.removed_after_a_comment()
		with set_user(self.reader):
			api.restore_to_shared(self.doc.name)
		self.assertEqual(self.listed(self.reader), [self.doc.name])

	def test_a_mention_brings_it_back(self):
		self.removed_after_a_comment()
		self.start(self.owner_name, f"@[{self.reader_name}] one more look?")
		self.assertEqual(self.listed(self.reader), [self.doc.name])

	def test_a_reply_in_their_thread_brings_it_back(self):
		thread = self.removed_after_a_comment()
		self.reply(self.owner_name, thread)
		self.assertEqual(self.listed(self.reader), [self.doc.name])

	def test_a_reply_by_a_third_person_in_a_thread_they_were_mentioned_in_brings_it_back(self):
		# Only someone who has commented on a public prototype can be mentioned on it.
		own = self.start(self.reader_name, "First look")["id"]
		thread = self.start(self.owner_name, f"@[{self.reader_name}] thoughts?")["id"]
		self.assertEqual(self.listed(self.reader), [self.doc.name])
		# Apart by a minute either side of the removal, so no two moments can tie.
		for comment in (own, thread):
			frappe.db.set_value(
				"Sketch Comment",
				comment,
				"creation",
				frappe.utils.add_to_date(None, minutes=-2),
				update_modified=False,
			)
		self.remove(self.reader)
		frappe.db.set_value(
			"Sketch Seen",
			{"prototype": self.doc.name, "kind": "Removed"},
			"seen_at",
			frappe.utils.add_to_date(None, minutes=-1),
			update_modified=False,
		)
		self.assertEqual(self.listed(self.reader), [], "the mention came before the removal")

		self.reply(self.other_name, thread, "No mention here")
		self.assertEqual(self.listed(self.reader), [self.doc.name])

	def test_once_back_the_row_goes_and_it_can_be_removed_again(self):
		thread = self.removed_after_a_comment()
		self.reply(self.owner_name, thread)
		self.assertEqual(self.listed(self.reader), [self.doc.name])
		self.assertFalse(self.removed_rows(), "the read that found it back dropped the row")
		self.assertTrue(frappe.flags.commit, "a GET read must commit that delete")

		self.remove(self.reader)
		self.assertEqual(len(self.removed_rows()), 1)
		self.assertEqual(self.listed(self.reader), [], "the old reply is not news after the new removal")

	def test_a_read_that_changes_nothing_writes_nothing(self):
		self.removed_after_a_comment()
		frappe.flags.commit = False
		self.assertEqual(self.listed(self.reader), [])
		self.assertEqual(len(self.removed_rows()), 1)
		self.assertFalse(frappe.flags.commit)

	def test_read_only_mode_shows_it_back_and_writes_nothing(self):
		thread = self.removed_after_a_comment()
		self.reply(self.owner_name, thread)
		self.addCleanup(setattr, frappe.flags, "read_only", False)
		frappe.flags.read_only = True
		self.assertEqual(self.listed(self.reader), [self.doc.name])
		self.assertEqual(len(self.removed_rows()), 1)
		self.assertFalse(frappe.flags.commit)

	def test_a_removal_made_after_the_read_is_kept(self):
		self.removed_after_a_comment()
		where = {"prototype": self.doc.name, "kind": "Removed"}
		frappe.db.set_value("Sketch Seen", where, "seen_at", frappe.utils.add_to_date(None, minutes=-1))
		read = frappe.db.get_value("Sketch Seen", where, "seen_at")
		self.remove(self.reader)  # removed again since that read: seen_at moves on
		shared_list._forget_returned({self.doc.name: read}, self.reader)
		self.assertEqual(len(self.removed_rows()), 1)

	def test_a_comment_in_another_thread_does_not(self):
		self.removed_after_a_comment()
		other = self.start(self.other_name, "Unrelated")["id"]
		self.reply(self.owner_name, other)
		self.assertEqual(self.listed(self.reader), [])

	def test_their_own_new_comment_does_not(self):
		thread = self.removed_after_a_comment()
		self.reply(self.reader_name, thread, "one more thing")
		self.assertEqual(self.listed(self.reader), [], "their own words are not news to them")

	def test_an_invitation_hides_and_a_new_one_brings_it_back(self):
		with set_user(self.owner):
			api.invite_editor(self.doc.slug, self.reader_name)
		self.assertEqual(self.invited(self.reader), [self.doc.name])
		self.remove(self.reader)
		self.assertEqual(self.invited(self.reader), [])

		with set_user(self.owner):
			api.remove_editor(self.doc.slug, self.reader_name)
			api.invite_editor(self.doc.slug, self.reader_name)
		self.assertEqual(self.invited(self.reader), [self.doc.name])

	def test_the_owner_and_a_stranger_to_a_private_one_cannot_remove_it(self):
		with self.assertRaises(frappe.DoesNotExistError):
			self.remove(self.owner)
		frappe.db.set_value("Sketch Prototype", self.doc.name, "is_public", 0)
		with self.assertRaises(frappe.DoesNotExistError):
			self.remove(self.reader)

	def test_removing_twice_keeps_one_row(self):
		self.removed_after_a_comment()
		self.remove(self.reader)
		self.assertEqual(len(self.removed_rows()), 1)
