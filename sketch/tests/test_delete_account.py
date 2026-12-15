# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""A person deletes their own account (`sketch.account`, `sketch.api.delete_account`).

The rules this file holds:

- The preview counts their Prototypes, the shared ones and the people who lose
  access, their comments on other people's Prototypes, and their variants there.
- Only the person, signed in, deletes their account: a Guest, Administrator and the
  only System Manager are refused. The username must be typed; anything else is
  refused and deletes nothing.
- Their Prototypes go, shared ones too, and no copy stays in Deleted Document.
  Their token, editor seats, uploaded photo and GitHub link go with the User row.
- Their comments elsewhere stay, by "Deleted user" with a plain picture, and so do
  their variants there: adopted ones, and ones still in their folder, which move to a
  `-deleted-<n>` folder (`sketch.variant_folders.move_out`).
- Their Sketch Agent rows go (`sketch.agents.on_user_trash`).
- A User row that other records still point at stays, disabled and nameless, under a
  `deleted-user-` address, with the same cleanup done; the email is free again.
- Every session of theirs is signed out, and /u/<username> is a 404.
- Signing in with GitHub again makes a fresh, empty account.

What an admin's delete cleans is `test_user_lifecycle`; this file covers the
person's own door to it and what that door adds.
"""

import json
import os
from unittest import mock

import frappe
from frappe.sessions import delete_session
from frappe.tests import IntegrationTestCase, set_user
from frappe.utils.password import update_password

from sketch import account, agents, api, comments, profile, prototype_files, sharing
from sketch.sketch.doctype.sketch_token import sketch_token
from sketch.tests import utils
from sketch.tests.test_profile import picture
from sketch.tests.test_viewer_api import open_session

ANCHOR = {"route": "/", "selector": "main", "offset": {"x": 0.5, "y": 0.5}}
VARIANT = '<variant set="KPI strip" name="Compact" />\n<template><p>Compact</p></template>\n'
APP = {"src/App.vue": "<template><p /></template>\n"}
GITHUB_ID = "d2t-88001"


def say(name: str, username: str, user: str, text: str = "Looks off") -> str:
	with set_user(user):
		return comments.add_thread(name, comments.commenter(name, username, user), ANCHOR, text)


def invite(name: str, user: str) -> None:
	frappe.get_doc({"doctype": sharing.EDITOR, "prototype": name, "user": user}).insert(
		ignore_permissions=True
	)


class AccountCase(IntegrationTestCase):
	"""Mia deletes her account. Hal owns a Prototype she works on; Ivy is invited to hers."""

	def setUp(self):
		super().setUp()
		self.hal = utils.make_user("dahal", "d2tdahal")
		self.addCleanup(utils.drop_user, self.hal)
		self.ivy = utils.make_user("daivy", "d2tdaivy")
		self.addCleanup(utils.drop_user, self.ivy)
		self.mia = utils.make_user("damia", "d2tdamia")
		self.addCleanup(self.drop_mia)

		self.host = utils.make_prototype(self.hal, "d2t-da-host", files=APP, is_public=True)
		invite(self.host.name, self.mia)
		frappe.db.commit()

	def drop_mia(self):
		if frappe.db.exists("User", self.mia):
			utils.drop_user(self.mia)

	def delete_mia(self, confirm: str = "d2tdamia"):
		with set_user(self.mia):
			account.delete(self.mia, confirm)


class TestPreview(AccountCase):
	def test_an_empty_account_counts_nothing(self):
		frappe.db.delete(sharing.EDITOR, {"user": self.mia})
		with set_user(self.mia):
			self.assertEqual(
				api.delete_account_preview(),
				{
					"username": "d2tdamia",
					"prototypes": 0,
					"shared_prototypes": 0,
					"shared_people": 0,
					"comments_elsewhere": 0,
					"variants_elsewhere": 0,
				},
			)

	def test_a_prototype_with_no_adopted_variants_leaves_no_message(self):
		"""A missing registry is not an error the dialog should show."""
		frappe.local.message_log = []
		with set_user(self.mia):
			self.assertEqual(api.delete_account_preview()["variants_elsewhere"], 0)
		self.assertEqual(frappe.local.message_log, [])

	def test_it_counts_what_goes_and_what_stays(self):
		one = utils.make_prototype(self.mia, "d2t-da-one", files=APP)
		two = utils.make_prototype(self.mia, "d2t-da-two", files=APP)
		utils.make_prototype(self.mia, "d2t-da-three", files=APP)
		invite(one.name, self.ivy)
		invite(two.name, self.ivy)
		invite(two.name, self.hal)
		say(one.name, "d2tdamia", self.mia, "on my own, not counted")
		thread = say(self.host.name, "d2tdamia", self.mia)
		with set_user(self.mia):
			comments.add_reply(
				self.host.name, comments.commenter(self.host.name, "d2tdamia", self.mia), thread, "and"
			)
		prototype_files.write_files(
			self.host.name,
			[
				{"path": "src/variants/@d2tdamia/dense.vue", "content": VARIANT},
				{"path": "src/variants/adopted/compact.vue", "content": VARIANT},
				{
					"path": sharing.ADOPTED_FILE,
					"content": json.dumps(
						{"src/variants/adopted/compact.vue": {"author": "d2tdamia", "default": True}}
					),
				},
			],
		)

		with set_user(self.mia):
			preview = api.delete_account_preview()

		self.assertEqual(
			preview,
			{
				"username": "d2tdamia",
				"prototypes": 3,
				"shared_prototypes": 2,
				"shared_people": 2,
				"comments_elsewhere": 2,
				"variants_elsewhere": 2,
			},
		)

	def test_a_person_with_no_username_gets_one_to_type(self):
		"""A Desk user has none until their first Prototype (`user_hooks.ensure_username`)."""
		frappe.db.set_value("User", self.mia, "username", None, update_modified=False)

		with set_user(self.mia):
			username = api.delete_account_preview()["username"]

		self.assertTrue(username)
		self.assertEqual(frappe.db.get_value("User", self.mia, "username"), username)
		self.delete_mia(f"@{username}")
		self.assertFalse(frappe.db.exists("User", self.mia))

	def test_a_variant_left_in_a_prototype_they_were_taken_off_counts(self):
		prototype_files.write_files(
			self.host.name, [{"path": "src/variants/@d2tdamia/dense.vue", "content": VARIANT}]
		)
		frappe.db.delete(sharing.EDITOR, {"prototype": self.host.name, "user": self.mia})

		with set_user(self.mia):
			preview = api.delete_account_preview()

		self.assertEqual(preview["variants_elsewhere"], 1)


class TestWhoMayDelete(AccountCase):
	def test_a_guest_is_refused(self):
		with set_user("Guest"):
			with self.assertRaises(frappe.PermissionError):
				api.delete_account_preview()
			with self.assertRaises(frappe.PermissionError):
				api.delete_account("Guest")

	def test_administrator_is_refused(self):
		with set_user("Administrator"):
			with self.assertRaises(frappe.PermissionError):
				api.delete_account_preview()
			with self.assertRaises(frappe.PermissionError):
				api.delete_account("administrator")
		self.assertTrue(frappe.db.exists("User", "Administrator"))

	def test_the_only_system_manager_is_refused(self):
		frappe.get_doc("User", self.mia).add_roles("System Manager")
		others = account.other_system_managers(self.mia)
		for name in others:
			frappe.db.set_value("User", name, "enabled", 0, update_modified=False)
		self.addCleanup(
			lambda: [frappe.db.set_value("User", n, "enabled", 1, update_modified=False) for n in others]
		)

		with set_user(self.mia):
			with self.assertRaisesRegex(frappe.PermissionError, "only System Manager"):
				api.delete_account("d2tdamia")
		self.assertTrue(frappe.db.exists("User", self.mia))

	def test_a_system_manager_with_another_one_may_delete(self):
		frappe.get_doc("User", self.mia).add_roles("System Manager")
		frappe.get_doc("User", self.ivy).add_roles("System Manager")

		self.delete_mia()

		self.assertFalse(frappe.db.exists("User", self.mia))

	def test_a_wrong_confirmation_deletes_nothing(self):
		own = utils.make_prototype(self.mia, "d2t-da-keep", files=APP)
		for typed in ("", "D2tdamia", " d2tdamia", "d2tdamia ", "d2tdaivy", "@@d2tdamia", "d2tdami"):
			with self.subTest(typed=typed), set_user(self.mia):
				with self.assertRaisesRegex(frappe.ValidationError, "Type your username"):
					api.delete_account(typed)

		self.assertTrue(frappe.db.exists("User", self.mia))
		self.assertTrue(frappe.db.exists("Sketch Prototype", own.name))
		self.assertTrue(frappe.db.exists(sharing.EDITOR, {"user": self.mia}))

	def test_the_username_with_or_without_the_at_sign_confirms(self):
		self.delete_mia("@d2tdamia")
		self.assertFalse(frappe.db.exists("User", self.mia))


class TestWhatGoes(AccountCase):
	def test_their_prototypes_go_shared_ones_too_and_leave_no_copy(self):
		own = utils.make_prototype(self.mia, "d2t-da-own", files=APP)
		shared = utils.make_prototype(self.mia, "d2t-da-shared", files=APP, is_public=True)
		invite(shared.name, self.ivy)
		say(shared.name, "d2tdaivy", self.ivy, "Ivy on Mia's")
		trees = [prototype_files.prototype_dir(n) for n in (own.name, shared.name)]

		self.delete_mia()

		for name in (own.name, shared.name):
			self.assertFalse(frappe.db.exists("Sketch Prototype", name))
			self.assertFalse(frappe.db.exists("Sketch Comment", {"prototype": name}))
			self.assertFalse(frappe.db.exists(sharing.EDITOR, {"prototype": name}))
		for tree in trees:
			self.assertFalse(os.path.isdir(tree))
		self.assertEqual(sharing.shared_with(self.ivy), [])
		self.assertFalse(
			frappe.db.exists(
				"Deleted Document", {"deleted_doctype": "Sketch Prototype", "deleted_name": own.name}
			)
		)
		self.assertFalse(
			frappe.db.exists("Deleted Document", {"deleted_doctype": "User", "deleted_name": self.mia})
		)

	def test_their_token_seat_photo_and_github_link_go(self):
		token = sketch_token.get_or_create(self.mia)
		photo = self.upload_photo()
		path = photo.get_full_path()
		user = frappe.get_doc("User", self.mia)
		user.set_social_login_userid("github", userid=GITHUB_ID, username="d2tdamia")
		user.save(ignore_permissions=True)

		self.delete_mia()

		self.assertIsNone(sketch_token.resolve(token))
		self.assertFalse(frappe.db.exists("Sketch Token", {"user": self.mia}))
		self.assertFalse(frappe.db.exists(sharing.EDITOR, {"user": self.mia}))
		self.assertTrue(frappe.db.exists("Sketch Prototype", self.host.name))
		self.assertFalse(frappe.db.exists("File", photo.name))
		self.assertFalse(os.path.exists(path))
		self.assertFalse(frappe.db.exists("User Social Login", {"userid": GITHUB_ID}))

	def test_their_agent_rows_go(self):
		hello = {"jsonrpc": "2.0", "id": 0, "method": "initialize"}
		hello["params"] = {"clientInfo": {"name": "claude-code", "version": "2.1.0"}}
		agents.observe(self.mia, json.dumps(hello), "claude-cli/2.1.0")
		self.assertEqual(frappe.db.count(agents.DOCTYPE, {"user": self.mia}), 1)

		self.delete_mia()

		self.assertEqual(frappe.db.count(agents.DOCTYPE, {"user": self.mia}), 0)

	def upload_photo(self):
		"""A photo uploaded the way Settings > Profile does it (`sketch.profile.upload_photo`)."""
		profile.upload_photo(self.mia, picture("PNG"))
		file = frappe.get_doc("File", {"attached_to_name": self.mia, "attached_to_field": "user_image"})
		self.assertTrue(os.path.exists(file.get_full_path()))
		return file


class TestWhatStays(AccountCase):
	def test_their_comment_shows_deleted_user_with_a_plain_picture(self):
		thread = say(self.host.name, "d2tdamia", self.mia, "Mia was here")
		frappe.db.set_value("User", self.mia, "user_image", "/files/d2t-mia.png")

		self.delete_mia()

		listed = next(t for t in comments.list_threads(self.host.name) if t["id"] == thread)
		self.assertEqual(listed["text"], "Mia was here")
		person = comments.people_in([listed])[sharing.DELETED_AUTHOR]
		self.assertEqual(
			(listed["name"], person["name"], person["image"]), ("Deleted user", "Deleted user", "")
		)

	def test_a_variant_the_owner_adopted_from_them_stays(self):
		registry = {
			"src/variants/adopted/compact.vue": {
				"author": "d2tdamia",
				"default": True,
				"at": frappe.utils.now(),
			}
		}
		prototype_files.write_files(
			self.host.name,
			[
				{"path": "src/variants/adopted/compact.vue", "content": VARIANT},
				{"path": sharing.ADOPTED_FILE, "content": json.dumps(registry)},
			],
		)

		self.delete_mia()

		tree = prototype_files.read_tree(self.host.name)
		self.assertIn("src/variants/adopted/compact.vue", tree)
		authors, shown = sharing.credited(self.host.name, list(tree), registry)
		self.assertEqual(shown["src/variants/adopted/compact.vue"]["author"], sharing.DELETED_AUTHOR)
		self.assertEqual(authors[sharing.DELETED_AUTHOR]["name"], "Deleted user")

	def test_a_variant_still_in_their_folder_stays_as_a_suggestion(self):
		prototype_files.write_files(
			self.host.name, [{"path": "src/variants/@d2tdamia/dense.vue", "content": VARIANT}]
		)

		self.delete_mia()

		tree = prototype_files.read_tree(self.host.name)
		self.assertNotIn("src/variants/@d2tdamia/dense.vue", tree)
		moved = [path for path in tree if path.endswith("/dense.vue")]
		self.assertEqual(len(moved), 1)
		self.assertTrue(sharing.is_deleted_folder(sharing.author_of_path(moved[0])), moved)


class TestWhenLinksKeepTheRow(AccountCase):
	"""Core refuses to delete a User row that other records point at (`LinkExistsError`)."""

	def setUp(self):
		super().setUp()
		# A Desk user's dashboard layout: core links it to the User and never clears it.
		frappe.get_doc({"doctype": "Dashboard Settings", "name": self.mia, "user": self.mia}).insert(
			ignore_permissions=True
		)
		self.before = set(self.kept_rows())
		self.addCleanup(self.drop_kept)
		# Core moves owner fields to the new name in a background job (`User.after_rename`), and
		# while one waits it refuses to delete the next fixture of this email. The sweep is core's.
		skip_sweep = mock.patch.dict(frappe.flags, {"in_personal_data_deletion": True})
		skip_sweep.start()
		self.addCleanup(skip_sweep.stop)

	@staticmethod
	def kept_rows() -> list[str]:
		return frappe.get_all(
			"User", filters={"email": ["like", f"deleted-user-%@{account.ANON_DOMAIN}"]}, pluck="name"
		)

	def drop_kept(self):
		"""Only the row this test kept: another one on the site is someone's real record."""
		for name in set(self.kept_rows()) - self.before:
			frappe.db.delete("Dashboard Settings", {"user": name})
			frappe.delete_doc("User", name, force=True, ignore_permissions=True)
		frappe.db.delete("Dashboard Settings", {"user": self.mia})

	def test_the_row_stays_disabled_and_nameless_and_the_rest_goes(self):
		mine = utils.make_prototype(self.mia, "d2t-da-kept", files=APP)
		token = sketch_token.get_or_create(self.mia)
		user = frappe.get_doc("User", self.mia)
		user.set_social_login_userid("github", userid=GITHUB_ID, username="d2tdamia")
		user.user_image = "/files/d2t-mia.png"
		user.save(ignore_permissions=True)
		update_password(self.mia, frappe.generate_hash(length=16))
		hello = {"jsonrpc": "2.0", "id": 0, "method": "initialize"}
		hello["params"] = {"clientInfo": {"name": "claude-code", "version": "2.1.0"}}
		agents.observe(self.mia, json.dumps(hello), "claude-cli/2.1.0")
		say(self.host.name, "d2tdamia", self.mia, "Mia was here")
		prototype_files.write_files(
			self.host.name, [{"path": "src/variants/@d2tdamia/dense.vue", "content": VARIANT}]
		)
		frappe.local.message_log = []

		self.delete_mia()

		self.assertFalse(frappe.db.exists("User", self.mia), "the email is free for a fresh sign-in")
		self.assertEqual(frappe.local.message_log, [], "core's refusal leaves no message behind")
		kept = set(self.kept_rows()) - self.before
		self.assertEqual(len(kept), 1)
		row = frappe.db.get_value("User", kept.pop(), ["*"], as_dict=True)
		self.assertEqual(
			(row.enabled, row.username, row.user_image, row.full_name, row.last_name),
			(0, None, None, "Deleted user", None),
		)
		self.assertTrue(frappe.db.exists("Dashboard Settings", {"user": row.name}))
		# Nothing on the kept row leads back to them: no rename note, no old versions, no Contact.
		self.assertFalse(
			frappe.db.exists("Comment", {"reference_doctype": "User", "reference_name": row.name})
		)
		self.assertFalse(frappe.db.exists("Version", {"ref_doctype": "User", "docname": row.name}))
		self.assertFalse(frappe.db.exists("Contact", {"user": row.name}))
		self.assertFalse(frappe.db.count("__Auth", {"doctype": "User", "name": row.name}))
		self.assertFalse(frappe.db.exists("User Social Login", {"userid": GITHUB_ID}))
		self.assertFalse(frappe.db.exists("Sketch Prototype", mine.name))
		self.assertIsNone(sketch_token.resolve(token))
		self.assertFalse(frappe.db.exists(sharing.EDITOR, {"user": ["in", [self.mia, row.name]]}))
		self.assertEqual(frappe.db.count(agents.DOCTYPE, {"user": ["in", [self.mia, row.name]]}), 0)
		self.assertFalse(frappe.db.exists(comments.COMMENT, {"author": "d2tdamia"}))
		tree = prototype_files.read_tree(self.host.name)
		self.assertNotIn("src/variants/@d2tdamia/dense.vue", tree)
		self.assertEqual(len([path for path in tree if path.endswith("/dense.vue")]), 1)


class TestSigningInAgain(AccountCase):
	def test_github_sign_in_makes_a_fresh_empty_account(self):
		from frappe.utils import oauth

		user = frappe.get_doc("User", self.mia)
		user.set_social_login_userid("github", userid=GITHUB_ID, username="d2tdamia")
		user.save(ignore_permissions=True)
		old_creation = user.creation
		utils.make_prototype(self.mia, "d2t-da-old", files=APP)
		thread = say(self.host.name, "d2tdamia", self.mia)
		sketch_token.get_or_create(self.mia)
		self.delete_mia()

		github = {"id": GITHUB_ID, "login": "d2tdamia", "email": self.mia, "name": "Mia Again"}
		with mock.patch(
			"frappe.integrations.doctype.social_login_key.social_login_key.provider_allows_signup",
			return_value=True,
		):
			oauth.update_oauth_user(self.mia, github, "github")

		fresh = frappe.get_doc("User", self.mia)
		self.assertNotEqual(fresh.creation, old_creation)
		self.assertEqual(fresh.username, "d2tdamia")
		self.assertEqual(fresh.full_name, "Mia Again")
		self.assertIn(utils.TEST_ROLE, frappe.get_roles(self.mia))
		self.assertEqual([r.userid for r in fresh.social_logins if r.provider == "github"], [GITHUB_ID])
		self.assertEqual(frappe.db.count("Sketch Prototype", {"owner": self.mia}), 0)
		self.assertFalse(frappe.db.exists("Sketch Token", {"user": self.mia}))
		self.assertEqual(sharing.shared_with(self.mia), [])
		self.assertEqual(frappe.db.get_value("Sketch Comment", thread, "author"), sharing.DELETED_AUTHOR)
		with set_user(self.mia):
			self.assertEqual(api.delete_account_preview()["comments_elsewhere"], 0)


class TestOverTheWire(AccountCase):
	"""The real request: CSRF, the session that asks, the other sessions, and /u/<username>."""

	def setUp(self):
		super().setUp()
		utils.require_webserver()
		utils.make_prototype(self.mia, "d2t-da-public", files=APP, is_public=True)
		frappe.db.set_value("User", self.mia, "simultaneous_sessions", 5)
		frappe.db.commit()
		self.sid, self.csrf = open_session(self.mia)
		self.addCleanup(delete_session, self.sid)
		self.other_sid, _ = open_session(self.mia)
		self.addCleanup(delete_session, self.other_sid)

	def post(self, confirm: str):
		return utils.request(
			"POST",
			"/api/method/sketch.api.delete_account",
			json={"confirm": confirm},
			headers={"Cookie": f"sid={self.sid}", "X-Frappe-CSRF-Token": self.csrf},
		)

	def signed_in_as(self, sid: str) -> str:
		response = utils.request(
			"GET", "/api/method/frappe.auth.get_logged_user", headers={"Cookie": f"sid={sid}"}
		)
		return response.json().get("message") if response.ok else "Guest"

	def test_a_wrong_confirmation_keeps_them_signed_in(self):
		response = self.post("someone-else")

		self.assertEqual(response.status_code, 417, response.text[:300])
		self.assertIn("Type your username", response.text)
		self.assertEqual(self.signed_in_as(self.sid), self.mia)
		self.assertEqual(self.signed_in_as(self.other_sid), self.mia)
		self.assertEqual(utils.request("GET", "/u/d2tdamia").status_code, 302)

	def test_the_delete_signs_out_every_session_and_the_profile_link_is_gone(self):
		self.assertEqual(utils.request("GET", "/u/d2tdamia").status_code, 302)

		response = self.post("d2tdamia")

		self.assertEqual(response.status_code, 200, response.text[:300])
		self.assertEqual(response.json()["message"], {"deleted": True})
		self.assertIn("sid=", response.headers.get("Set-Cookie", ""))
		frappe.db.rollback()
		self.assertFalse(frappe.db.exists("User", self.mia))
		self.assertEqual(self.signed_in_as(self.sid), "Guest")
		self.assertEqual(self.signed_in_as(self.other_sid), "Guest")
		# A session of a deleted user is refused anyway (`Session.validate_user`); none is left behind either.
		self.assertEqual(frappe.db.count("Sessions", {"user": self.mia}), 0)
		self.assertEqual(utils.request("GET", "/u/d2tdamia").status_code, 404)
