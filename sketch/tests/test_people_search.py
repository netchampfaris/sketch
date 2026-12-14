# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""People search: what the Share dialog suggests as the owner types a username.

The rules this file holds:

- Two characters at least, six people at most, matched on the start of the
  username or of a word of the name. A typed % or _ is a letter, not a wildcard.
- The exact username first, then people the owner knows, then username matches,
  then name matches, alphabetical within each.
- Never the owner, a disabled user, Administrator or Guest, and never an email.
- Never an editor of this prototype: an exact invite of one still says they are in already.
- The owner of the prototype only. A Guest never reaches it.
"""

import frappe
from frappe.tests import IntegrationTestCase, set_user

from sketch import api, comments, sharing
from sketch.tests import utils
from sketch.tests.test_comments import ANCHOR


class PeopleSearchCase(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		utils.require_runtime()
		cls.owner = cls.user("psown", "zqown")
		cls.exact = cls.user("psexact", "zqexa")
		cls.stranger = cls.user("psstr", "zqexab")
		cls.friend = cls.user("psfr", "zqexfriend")
		cls.boss = cls.user("psboss", "zqexboss")
		cls.talker = cls.user("pstalk", "zqextalker")
		cls.named = cls.user("psnamed", "yyplain", full_name="Ada Zqexa Lovelace")
		cls.gone = cls.user("psgone", "zqexgone")
		# A Desk user's username is their scrubbed first name, which no Sketch username can be.
		cls.desk = cls.user("psdesk", "zqexdesk")
		frappe.db.set_value("User", cls.desk, "username", "zqex_desk")
		frappe.db.set_value("User", cls.gone, "enabled", 0)
		frappe.db.commit()

		# Someone the owner knows three ways: an editor of their other prototype, the owner of one they
		# edit, and a commenter on theirs.
		mine = utils.make_prototype(cls.owner, "ps-mine", is_public=True)
		cls.addClassCleanup(utils.drop_prototype, mine.name)
		frappe.get_doc({"doctype": sharing.EDITOR, "prototype": mine.name, "user": cls.friend}).insert(
			ignore_permissions=True
		)
		theirs = utils.make_prototype(cls.boss, "ps-theirs")
		cls.addClassCleanup(utils.drop_prototype, theirs.name)
		frappe.get_doc({"doctype": sharing.EDITOR, "prototype": theirs.name, "user": cls.owner}).insert(
			ignore_permissions=True
		)
		comments.add_thread(mine.name, comments.Actor("zqextalker", cls.talker, False), ANCHOR, "hello")
		frappe.db.commit()

	@classmethod
	def user(cls, suffix, username, full_name=None):
		email = utils.make_user(suffix, username)
		cls.addClassCleanup(utils.drop_user, email)
		frappe.db.set_value("User", email, "full_name", full_name or f"Person {username}")
		return email

	def setUp(self):
		super().setUp()
		self.doc = utils.make_prototype(self.owner, "ps-share")
		self.addCleanup(utils.drop_prototype, self.doc.name)

	def search(self, query, user=None):
		with set_user(user or self.owner):
			return api.search_people(self.doc.slug, query)

	def usernames(self, query):
		return [row["username"] for row in self.search(query)]

	def test_ranks_exact_then_known_then_username_then_name(self):
		self.assertEqual(
			self.usernames("zqexa"),
			["zqexa", "zqexab", "yyplain"],
		)
		self.assertEqual(
			self.usernames("zqex"),
			# Nobody is called zqex exactly. Known people come first, then the rest by username.
			["zqexboss", "zqexfriend", "zqextalker", "zqexa", "zqexab", "yyplain"],
		)

	def test_matches_case_insensitively_and_on_any_word_of_the_name(self):
		self.assertIn("yyplain", self.usernames("LOVE"))
		self.assertIn("yyplain", self.usernames("ada"))
		self.assertNotIn("yyplain", self.usernames("velace"))
		self.assertEqual(self.usernames(" @ZQEXA "), ["zqexa", "zqexab", "yyplain"])

	def test_needs_two_characters(self):
		self.assertEqual(self.search("z"), [])
		self.assertEqual(self.search(" @z "), [])
		self.assertEqual(self.search(""), [])
		self.assertTrue(self.search("zq"))

	def test_answers_with_six_at_most(self):
		for i in range(8):
			self.user(f"psmany{i}", f"zqmany{i}")

		self.assertEqual(self.usernames("zqmany"), [f"zqmany{i}" for i in range(6)])

		# Editors are left out before the six are counted, so six people who can be invited still come back.
		with set_user(self.owner):
			api.invite_editor(self.doc.slug, "zqmany0")
			api.invite_editor(self.doc.slug, "zqmany1")

		self.assertEqual(self.usernames("zqmany"), [f"zqmany{i}" for i in range(2, 8)])

	def test_leaves_out_usernames_an_invite_would_refuse(self):
		self.assertNotIn("zqex_desk", self.usernames("zqex"))
		self.assertEqual(self.search("zqex_"), [])

	def test_leaves_out_the_owner_disabled_users_and_administrator(self):
		self.assertEqual(self.usernames("zqow"), [])
		self.assertNotIn("zqexgone", self.usernames("zqexg"))
		self.assertEqual(self.usernames("administrator"), [])
		self.assertEqual(self.usernames("guest"), [])

	def test_returns_no_email(self):
		row = self.search("zqexa")[0]
		self.assertEqual(set(row), {"username", "full_name", "user_image"})
		self.assertNotIn("@", "".join(str(v) for v in row.values()))

	def test_leaves_out_editors_of_this_prototype(self):
		with set_user(self.owner):
			api.invite_editor(self.doc.slug, "zqexab")
			api.invite_editor(self.doc.slug, "zqexfriend")

		# Known or not, someone already in takes no row from someone who can still be invited.
		self.assertEqual(self.usernames("zqexa"), ["zqexa", "yyplain"])
		self.assertEqual(self.usernames("zqex"), ["zqexboss", "zqextalker", "zqexa", "yyplain"])

	def test_an_existing_editor_typed_in_full_is_still_refused_by_name(self):
		with set_user(self.owner):
			api.invite_editor(self.doc.slug, "zqexab")
			self.assertEqual(self.usernames("zqexab"), [])
			with self.assertRaisesRegex(frappe.ValidationError, "is already an editor"):
				api.invite_editor(self.doc.slug, "zqexab")

	def test_like_wildcards_are_literal(self):
		self.assertEqual(self.search("zq%"), [])
		self.assertEqual(self.search("zq_xa"), [])
		self.assertEqual(self.search("%%"), [])
		self.assertEqual(self.search("__"), [])

	def test_owner_only(self):
		with self.assertRaises(frappe.DoesNotExistError):
			self.search("zqexa", user=self.stranger)

	def test_guest_is_refused(self):
		with set_user("Guest"):
			with self.assertRaises(frappe.PermissionError):
				frappe.is_whitelisted(api.search_people)

			with self.assertRaises(frappe.DoesNotExistError):
				api.search_people(self.doc.slug, "zqexa")
