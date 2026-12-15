# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""What happens to a person's Sketch rows when an admin deletes or renames them, or they have no username.

The rules this file holds:

- A deleted person's Prototypes go with everything in them. Their token stops working
  and their editor seats and read marks go.
- Their comments on other people's Prototypes stay, shown as "Deleted user", and a later
  account with the same username cannot edit, resolve or delete them.
- Nothing keeps a deleted person's username: mentions of them read "@Deleted user" and
  their versions as an editor say "Deleted user". A later account that takes the
  username gets none of their mentions, history or variants.
- A renamed person keeps their token and read marks. The old email never opens the token again.
- Whoever makes a Prototype without a username gets one from their email, so no link
  carries `None` or `//`. A username that is set is never changed.
"""

import json
import os
from unittest import mock

import frappe
from frappe.tests import IntegrationTestCase, set_user

from sketch import (
	agents,
	api,
	badges,
	comments,
	prototype,
	prototype_files,
	sharing,
	snapshots,
	user_hooks,
	variant_order,
	versions,
)
from sketch.mcp import tools
from sketch.sketch.doctype.sketch_token import sketch_token
from sketch.tests import utils
from sketch.viewer import SketchViewerRenderer

ANCHOR = {"route": "/", "selector": "main", "offset": {"x": 0.5, "y": 0.5}}


def say(name: str, username: str, user: str, text: str = "Looks off") -> str:
	with set_user(user):
		return comments.add_thread(name, comments.commenter(name, username, user), ANCHOR, text)


class TestDeleteUser(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		self.host = utils.make_user("lchost", "d2tlchost")
		self.addCleanup(utils.drop_user, self.host)
		self.gone = utils.make_user("lcgone", "d2tlcgone")
		self.addCleanup(utils.drop_user, self.gone)
		self.doc = utils.make_prototype(
			self.host, "d2t-lc-host", files={"src/App.vue": "<template><p /></template>\n"}, is_public=True
		)
		self.own = utils.make_prototype(
			self.gone, "d2t-lc-own", files={"src/App.vue": "<template><p /></template>\n"}
		)

	def delete_gone(self):
		frappe.delete_doc("User", self.gone, ignore_permissions=True)

	def test_their_prototypes_token_seats_and_marks_go(self):
		say(self.own.name, "d2tlcgone", self.gone, "on my own")
		token = sketch_token.get_or_create(self.gone)
		frappe.get_doc(
			{"doctype": "Sketch Prototype Editor", "prototype": self.doc.name, "user": self.gone}
		).insert(ignore_permissions=True)
		badges.record(self.doc.name, self.gone, "Thread", "t1", frappe.utils.now())
		tree, snaps = prototype_files.prototype_dir(self.own.name), snapshots.store_dir(self.own.name)

		self.delete_gone()

		self.assertFalse(frappe.db.exists("User", self.gone))
		self.assertFalse(frappe.db.exists("Sketch Prototype", self.own.name))
		self.assertEqual(frappe.db.count("Sketch Prototype Version", {"prototype": self.own.name}), 0)
		self.assertEqual(frappe.db.count("Sketch Comment", {"prototype": self.own.name}), 0)
		self.assertFalse(os.path.isdir(tree))
		self.assertFalse(os.path.isdir(snaps))
		self.assertIsNone(sketch_token.resolve(token))
		self.assertEqual(frappe.db.count("Sketch Token", {"user": self.gone}), 0)
		self.assertEqual(frappe.db.count("Sketch Prototype Editor", {"user": self.gone}), 0)
		self.assertEqual(frappe.db.count("Sketch Seen", {"user": self.gone}), 0)
		self.assertTrue(frappe.db.exists("Sketch Prototype", self.doc.name))

	def test_their_comments_elsewhere_stay_as_deleted_user(self):
		thread = say(self.doc.name, "d2tlcgone", self.gone, "on the host's")
		self.delete_gone()

		self.assertEqual(frappe.db.get_value("Sketch Comment", thread, "author"), sharing.DELETED_AUTHOR)
		listed = next(t for t in comments.list_threads(self.doc.name) if t["id"] == thread)
		self.assertEqual(listed["name"], "Deleted user")
		self.assertEqual(comments.people_in([listed])[sharing.DELETED_AUTHOR]["name"], "Deleted user")
		self.assertNotIn(sharing.DELETED_AUTHOR, [p["username"] for p in comments.mentionable(self.doc.name)])
		card = badges.card(self.doc.name, self.host)
		self.assertNotIn(sharing.DELETED_AUTHOR, [p["username"] for p in (card or {}).get("by", [])])

	def test_a_new_holder_of_the_username_cannot_touch_the_old_comments(self):
		thread = say(self.doc.name, "d2tlcgone", self.gone)
		self.delete_gone()
		heir = utils.make_user("lcheir", "d2tlcgone")
		self.addCleanup(utils.drop_user, heir)

		with set_user(heir):
			actor = comments.commenter(self.doc.name, "d2tlcgone", heir)
			for attempt in (
				lambda: comments.edit(self.doc.name, actor, thread, "rewritten"),
				lambda: comments.set_resolved(self.doc.name, actor, thread, True),
				lambda: comments.delete(self.doc.name, actor, thread),
			):
				with self.assertRaises(frappe.PermissionError):
					attempt()

	def test_the_owner_keeps_their_powers_over_the_old_comments(self):
		thread = say(self.doc.name, "d2tlcgone", self.gone)
		self.delete_gone()
		with set_user(self.host):
			actor = comments.commenter(self.doc.name, "d2tlchost", self.host)
			comments.set_resolved(self.doc.name, actor, thread, True)
			comments.delete(self.doc.name, actor, thread)
		self.assertFalse(frappe.db.exists("Sketch Comment", thread))


VARIANT = '<variant set="KPI strip" name="Compact" />\n<template><p>Compact</p></template>\n'


class TestUsernameTakenAgain(IntegrationTestCase):
	"""An admin deletes a person, and a later account signs up with the same username."""

	def setUp(self):
		super().setUp()
		self.host = utils.make_user("lchost", "d2tlchost")
		self.addCleanup(utils.drop_user, self.host)
		self.gone = utils.make_user("lcgone", "d2tlcgone")
		self.addCleanup(utils.drop_user, self.gone)
		self.doc = utils.make_prototype(
			self.host, "d2t-lc-host", files={"src/App.vue": "<template><p /></template>\n"}, is_public=True
		)

	def take_the_name(self, left_behind: bool = False) -> str:
		"""Delete the person and make a later account with their username.

		`left_behind`: their folder stays under the username, as a delete did before
		`variant_folders.move_out` (and as `move_deleted_peoples_variants` finds it).
		"""
		if left_behind:
			with mock.patch("sketch.variant_folders.move_out"):
				frappe.delete_doc("User", self.gone, ignore_permissions=True)
		else:
			frappe.delete_doc("User", self.gone, ignore_permissions=True)
		heir = utils.make_user("lcheir", "d2tlcgone")
		self.addCleanup(utils.drop_user, heir)
		return heir

	def mention_gone(self) -> str:
		say(self.doc.name, "d2tlcgone", self.gone, "first")
		return say(self.doc.name, "d2tlchost", self.host, "@[d2tlcgone] can you look?")

	def test_mentions_of_them_read_deleted_user_and_name_nobody(self):
		thread = self.mention_gone()
		self.take_the_name()

		row = frappe.db.get_value("Sketch Comment", thread, ["text", "mentions"], as_dict=True)
		self.assertEqual(row.text, "@Deleted user can you look?")
		self.assertEqual(badges.mentions(row), [])

	def test_the_new_holder_gets_no_mention_badge_and_no_conversation(self):
		self.mention_gone()
		heir = self.take_the_name()

		self.assertIsNone(badges.page(self.doc.name, heir))
		self.assertNotIn(self.doc.name, comments.conversations("d2tlcgone", heir))

	def test_their_editor_versions_say_deleted_user_and_the_new_holder_reads_none(self):
		frappe.get_doc(
			{"doctype": "Sketch Prototype Editor", "prototype": self.doc.name, "user": self.gone}
		).insert(ignore_permissions=True)
		path = "src/variants/@d2tlcgone/compact.vue"
		prototype_files.write_files(self.doc.name, [{"path": path, "content": VARIANT}])
		versions.note(self.doc.name, path, versions.ADDED, "d2tlcgone")
		version = versions.commit(self.doc, "my secret prompt", by="d2tlcgone")
		heir = self.take_the_name()

		self.assertEqual(
			frappe.db.get_value(versions.VERSION, version.name, "author"), sharing.DELETED_AUTHOR
		)
		row = next(r for r in versions.history(self.doc.name) if r.get("sequence") == version.sequence)
		self.assertIn("(by Deleted user)", tools.version_line(tools.version_row(row)))
		self.assertEqual(api._author(row["author"]), {"username": "", "full_name": "Deleted user"})
		frappe.get_doc(
			{"doctype": "Sketch Prototype Editor", "prototype": self.doc.name, "user": heir}
		).insert(ignore_permissions=True)
		theirs = [r for r in versions.history(self.doc.name) if r.get("author") == "d2tlcgone"]
		self.assertEqual(theirs, [])

	def test_their_variants_are_never_credited_to_the_new_holder(self):
		path = "src/variants/@d2tlcgone/compact.vue"
		prototype_files.write_files(self.doc.name, [{"path": path, "content": VARIANT}])
		versions.note(self.doc.name, path, versions.ADDED, "d2tlcgone")
		versions.commit(self.doc, "theirs", by="d2tlcgone")
		adopted = {
			"src/variants/adopted/old.vue": {
				"author": "d2tlcgone",
				"default": False,
				"at": frappe.utils.now(),
			}
		}
		self.take_the_name()

		tree = prototype_files.read_tree(self.doc.name)
		self.assertNotIn("d2tlcgone", sharing.credited(self.doc.name, tree, {})[0])
		authors, shown = sharing.credited(self.doc.name, [], adopted)
		self.assertNotIn("d2tlcgone", authors)
		self.assertEqual(shown["src/variants/adopted/old.vue"]["author"], sharing.DELETED_AUTHOR)

	def test_a_new_holders_own_variants_are_still_theirs(self):
		"""Only work older than the account is held back: the heir's own folder, made after, is credited."""
		self.take_the_name()
		path = "src/variants/@d2tlcgone/fresh.vue"
		prototype_files.write_files(self.doc.name, [{"path": path, "content": VARIANT}])
		versions.note(self.doc.name, path, versions.ADDED, "d2tlcgone")
		versions.commit(self.doc, "mine", by="d2tlcgone")
		adopted = {
			"src/variants/adopted/new.vue": {"author": "d2tlcgone", "default": True, "at": frappe.utils.now()}
		}

		authors, shown = sharing.credited(self.doc.name, [path], adopted)
		self.assertIn("d2tlcgone", authors)
		self.assertEqual(shown, adopted)

	def commit_variant(self, username: str, prompt: str = "a variant") -> int:
		"""A variant in `username`'s folder, committed. Returns the version's sequence."""
		path = f"src/variants/@{username}/compact.vue"
		prototype_files.write_files(self.doc.name, [{"path": path, "content": VARIANT}])
		versions.note(self.doc.name, path, versions.ADDED, username)
		return versions.commit(self.doc, prompt, by=username).sequence

	def prune_through(self, sequence: int) -> None:
		"""The owner commits once more, then deletes `sequence` and every version before it."""
		prototype_files.write_files(self.doc.name, [{"path": "src/later.txt", "content": "later\n"}])
		versions.note(self.doc.name, "src/later.txt", versions.ADDED)
		versions.commit(self.doc, "later")
		versions.prune(self.doc, sequence)
		self.assertFalse(
			frappe.db.exists(versions.VERSION, {"prototype": self.doc.name, "sequence": sequence})
		)

	def forget_times(self) -> None:
		"""The kept first-seen state as it was before it kept times."""
		state = variant_order._read(self.doc.name)
		state.pop("files_at")
		variant_order._write(self.doc.name, state)

	def test_a_folder_left_behind_is_not_the_new_holders_after_its_first_version_is_pruned(self):
		sequence = self.commit_variant("d2tlcgone")
		self.take_the_name(left_behind=True)
		self.prune_through(sequence)

		self.assertIn("d2tlcgone", sharing.stale(self.doc.name, {"d2tlcgone"}))
		tree = prototype_files.read_tree(self.doc.name)
		self.assertNotIn("d2tlcgone", sharing.credited(self.doc.name, tree, {})[0])

	def test_a_holders_own_folder_stays_theirs_after_its_first_version_is_pruned(self):
		"""Someone who joined after the Prototype was made, so only the kept time can tell."""
		mate = utils.make_user("lcmate", "d2tlcmate")
		self.addCleanup(utils.drop_user, mate)
		sequence = self.commit_variant("d2tlcmate")
		self.prune_through(sequence)

		self.assertNotIn("d2tlcmate", sharing.stale(self.doc.name, {"d2tlcmate"}))
		tree = prototype_files.read_tree(self.doc.name)
		self.assertIn("d2tlcmate", sharing.credited(self.doc.name, tree, {})[0])

	def pruned_before_upgrade(self, sequence: int) -> None:
		"""`sequence` and every version before it went in a prune from before first-seen kept times."""
		variant_order.catch_up(self.doc.name)
		self.forget_times()
		frappe.db.delete(versions.VERSION, {"prototype": self.doc.name, "sequence": ["<=", sequence]})

	def add_variant(self, username: str, name: str = "compact") -> int:
		"""A variant `username`'s agent adds to their folder, as the write tool does, committed. Returns the sequence."""
		path = f"src/variants/@{username}/{name}.vue"
		prototype_files.write_files(self.doc.name, [{"path": path, "content": VARIANT}])
		versions.note_write(self.doc.name, [path], set(), username)
		return versions.commit(self.doc, "a variant", by=username).sequence

	def removed_mate(self) -> str:
		"""An editor who joined after the Prototype was made, and whom the owner took off."""
		mate = utils.make_user("lcmate", "d2tlcmate")
		self.addCleanup(utils.drop_user, mate)
		frappe.get_doc(
			{"doctype": "Sketch Prototype Editor", "prototype": self.doc.name, "user": mate}
		).insert(ignore_permissions=True)
		return mate

	def test_a_removed_teammates_folder_stays_theirs_when_a_version_of_theirs_is_left(self):
		self.removed_mate()
		sequence = self.commit_variant("d2tlcmate")
		self.commit_variant("d2tlcmate", "a second pass")
		sharing.remove(self.doc, "d2tlcmate")
		self.pruned_before_upgrade(sequence)

		self.assertNotIn("d2tlcmate", sharing.stale(self.doc.name, {"d2tlcmate"}))
		tree = prototype_files.read_tree(self.doc.name)
		self.assertIn("d2tlcmate", sharing.credited(self.doc.name, tree, {})[0])

	def test_a_removed_teammates_folder_stays_theirs_when_every_version_of_theirs_is_pruned(self):
		self.removed_mate()
		sequence = self.add_variant("d2tlcmate")
		sharing.remove(self.doc, "d2tlcmate")
		self.pruned_before_upgrade(sequence)

		self.assertFalse(
			frappe.db.exists(versions.VERSION, {"prototype": self.doc.name, "author": "d2tlcmate"})
		)
		self.assertNotIn(
			"d2tlcmate", sharing.stale(self.doc.name, {"d2tlcmate"}), "the file their agent added"
		)

	def test_a_deleted_persons_folder_pruned_before_upgrade_is_not_the_new_holders(self):
		sequence = self.add_variant("d2tlcgone")
		self.add_variant("d2tlcgone", "roomy")
		self.take_the_name(left_behind=True)
		self.pruned_before_upgrade(sequence)

		self.assertIn("d2tlcgone", sharing.stale(self.doc.name, {"d2tlcgone"}))
		tree = prototype_files.read_tree(self.doc.name)
		self.assertNotIn("d2tlcgone", sharing.credited(self.doc.name, tree, {})[0])

	def test_a_folder_pruned_before_times_were_kept_is_the_holders_only_when_certain(self):
		mate = utils.make_user("lcmate", "d2tlcmate")
		self.addCleanup(utils.drop_user, mate)
		sequence = self.commit_variant("d2tlcmate")
		self.pruned_before_upgrade(sequence)

		self.assertIsNone(variant_order.first_held(self.doc.name)["src/variants/@d2tlcmate/compact.vue"])
		self.assertIn(
			"d2tlcmate",
			sharing.stale(self.doc.name, {"d2tlcmate"}),
			"no seat, no version left, no file added, newer than the Prototype",
		)
		frappe.get_doc(
			{"doctype": "Sketch Prototype Editor", "prototype": self.doc.name, "user": mate}
		).insert(ignore_permissions=True)
		self.assertNotIn("d2tlcmate", sharing.stale(self.doc.name, {"d2tlcmate"}), "a seat is theirs")
		frappe.db.delete("Sketch Prototype Editor", {"user": mate})
		self.assertNotIn("d2tlcgone", sharing.stale(self.doc.name, {"d2tlcgone"}), "older than the Prototype")

	def test_times_kept_before_they_were_recorded_are_filled_in_from_history(self):
		sequence = self.commit_variant("d2tlcgone")
		variant_order.catch_up(self.doc.name)
		self.forget_times()

		made = frappe.db.get_value(
			versions.VERSION, {"prototype": self.doc.name, "sequence": sequence}, "creation"
		)
		held = variant_order.first_held(self.doc.name)
		self.assertEqual(held["src/variants/@d2tlcgone/compact.vue"], str(made))

	def adopt_from_gone(self) -> dict:
		"""The owner adopted one of the person's variants: the file is the owner's, the registry names who made it."""
		registry = {
			"src/variants/adopted/compact.vue": {
				"author": "d2tlcgone",
				"default": True,
				"at": frappe.utils.now(),
			}
		}
		prototype_files.write_files(
			self.doc.name,
			[
				{"path": "src/variants/adopted/compact.vue", "content": VARIANT},
				{"path": sharing.ADOPTED_FILE, "content": json.dumps(registry)},
			],
		)
		return registry

	def frame(self) -> dict:
		renderer = SketchViewerRenderer(path=f"u/d2tlchost/{self.doc.slug}")
		self.assertTrue(renderer.can_render())
		with set_user(self.host):
			return renderer.frame_payload()

	def test_a_variant_the_owner_adopted_from_them_stays_by_deleted_user(self):
		registry = self.adopt_from_gone()
		frappe.delete_doc("User", self.gone, ignore_permissions=True)

		frame = self.frame()
		shown = json.loads(frame["files"][sharing.ADOPTED_FILE])
		self.assertEqual(shown["src/variants/adopted/compact.vue"]["author"], sharing.DELETED_AUTHOR)
		self.assertEqual(frame["authors"][sharing.DELETED_AUTHOR]["name"], "Deleted user")
		self.assertIn("src/variants/adopted/compact.vue", frame["files"])
		self.assertEqual(json.loads(prototype_files.read_tree(self.doc.name)[sharing.ADOPTED_FILE]), registry)

	def test_a_variant_adopted_from_them_is_not_the_new_holders(self):
		self.adopt_from_gone()
		heir = self.take_the_name()

		frame = self.frame()
		shown = json.loads(frame["files"][sharing.ADOPTED_FILE])
		self.assertEqual(shown["src/variants/adopted/compact.vue"]["author"], sharing.DELETED_AUTHOR)
		self.assertNotIn("d2tlcgone", frame["authors"])
		frappe.get_doc(
			{"doctype": "Sketch Prototype Editor", "prototype": self.doc.name, "user": heir}
		).insert(ignore_permissions=True)
		owner = sharing.people({"d2tlchost"}).get("d2tlchost")
		who = badges.standing(self.doc.name, heir)
		self.assertIsNone(badges._adopted(self.doc.name, who, {}, owner))

	def test_while_they_exist_the_adopted_variant_is_still_theirs(self):
		self.adopt_from_gone()

		frame = self.frame()
		shown = json.loads(frame["files"][sharing.ADOPTED_FILE])
		self.assertEqual(shown["src/variants/adopted/compact.vue"]["author"], "d2tlcgone")
		self.assertNotIn(sharing.DELETED_AUTHOR, frame["authors"])

	def test_an_adoption_with_no_readable_time_is_nobodys(self):
		"""Nothing shows it is the holder's, so it is not: the one rule for a missing time (`sharing.belongs`)."""
		for at in (None, "", "not a time", "2026-01-01T00:00:00+05:30", 12):
			with self.subTest(at=at):
				registry = {
					"src/variants/adopted/compact.vue": {"author": "d2tlcgone", "default": True, "at": at}
				}
				shown = sharing.credited(self.doc.name, [], registry)[1]
				self.assertEqual(shown["src/variants/adopted/compact.vue"]["author"], sharing.DELETED_AUTHOR)

	def test_undo_of_an_old_delete_does_not_hand_their_rows_to_the_new_holder(self):
		say(self.doc.name, "d2tlcgone", self.gone, "first")
		thread = say(self.doc.name, "d2tlcgone", self.gone, "@[d2tlchost] mine")
		with set_user(self.host):
			actor = comments.commenter(self.doc.name, "d2tlchost", self.host)
			comments.delete(self.doc.name, actor, thread)
		self.take_the_name()

		with set_user(self.host):
			comments.restore(self.doc.name, actor, thread)
		self.assertEqual(frappe.db.get_value("Sketch Comment", thread, "author"), sharing.DELETED_AUTHOR)

	def test_undo_does_not_bring_back_a_mention_of_them(self):
		thread = self.mention_gone()
		with set_user(self.host):
			actor = comments.commenter(self.doc.name, "d2tlchost", self.host)
			comments.delete(self.doc.name, actor, thread)
		heir = self.take_the_name()

		with set_user(self.host):
			comments.restore(self.doc.name, actor, thread)
		row = frappe.db.get_value("Sketch Comment", thread, ["text", "mentions"], as_dict=True)
		self.assertEqual((row.text, badges.mentions(row)), ("@Deleted user can you look?", []))
		self.assertIsNone(badges.page(self.doc.name, heir))


class TestRenameUser(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		self.old = utils.make_user("lcold", "d2tlcold")
		self.new = f"{utils.PREFIX}-lcnew@example.com"
		self.addCleanup(utils.drop_user, self.old)
		self.addCleanup(utils.drop_user, self.new)
		self.doc = utils.make_prototype(self.old, "d2t-lc-rename")

	def rename(self):
		# Core queues a sweep of owner fields; the test does not need it, and a queued one
		# refuses the next rename or delete of this user (`validate_no_pending_owner_sweep`).
		with mock.patch("frappe.enqueue"):
			frappe.rename_doc("User", self.old, self.new, force=True, show_alert=False)

	def test_the_token_moves_with_the_person(self):
		token = sketch_token.get_or_create(self.old)
		self.rename()

		self.assertEqual(sketch_token.resolve(token), self.new)
		self.assertTrue(sketch_token.get_token(self.new))
		self.assertFalse(frappe.db.exists("Sketch Token", self.old))

	def test_the_old_email_never_opens_the_token_again(self):
		token = sketch_token.get_or_create(self.old)
		self.rename()
		utils.make_user("lcold", "d2tlcold2")

		self.assertEqual(sketch_token.resolve(token), self.new)

	def test_read_marks_move_with_the_person(self):
		badges.record(self.doc.name, self.old, "Thread", "t1", frappe.utils.now())
		self.rename()

		self.assertEqual(frappe.db.count("Sketch Seen", {"user": self.old}), 0)
		self.assertEqual(frappe.db.count("Sketch Seen", {"user": self.new}), 1)

	def test_their_agents_move_with_the_token(self):
		sketch_token.get_or_create(self.old)
		agents.observe(self.old, _initialize("claude-code"), None)
		self.rename()

		self.assertEqual([row["client"] for row in agents.rows(self.new)], ["claude-code"])
		self.assertEqual(agents.rows(self.old), [])


def _initialize(client: str) -> bytes:
	params = {"clientInfo": {"name": client, "version": "1"}}
	return json.dumps({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": params}).encode()


class TestMergeUser(IntegrationTestCase):
	"""An admin renames one person onto another with "Merge with existing". The person lives on as the other."""

	def setUp(self):
		super().setUp()
		self.host = utils.make_user("lchost", "d2tlchost")
		self.addCleanup(utils.drop_user, self.host)
		self.old = utils.make_user("lcmerga", "d2tlcmerga")
		self.addCleanup(utils.drop_user, self.old)
		self.new = utils.make_user("lcmergb", "d2tlcmergb")
		self.addCleanup(utils.drop_user, self.new)
		self.doc = utils.make_prototype(
			self.host, "d2t-lc-host", files={"src/App.vue": "<template><p /></template>\n"}, is_public=True
		)
		self.own = utils.make_prototype(
			self.old, "d2t-lc-merged", files={"src/App.vue": "<template><p /></template>\n"}
		)

	def merge(self) -> list:
		"""Merge, and return the jobs core queued (its owner sweep among them)."""
		with mock.patch("frappe.enqueue") as enqueue:
			frappe.rename_doc("User", self.old, self.new, merge=True, force=True, show_alert=False)
		return [
			{"method": c.args[0] if c.args else c.kwargs.get("method"), **c.kwargs}
			for c in enqueue.call_args_list
		]

	def test_a_merge_into_someone_with_a_token_drops_the_old_agents(self):
		"""The old token is dropped, so its agents can no longer connect."""
		sketch_token.get_or_create(self.old)
		sketch_token.get_or_create(self.new)
		agents.observe(self.old, _initialize("codex-mcp-client"), None)
		agents.observe(self.new, _initialize("claude-code"), None)

		self.merge()

		self.assertEqual([row["client"] for row in agents.rows(self.new)], ["claude-code"])
		self.assertEqual(frappe.db.count("Sketch Agent", {"user": self.old}), 0)

	def test_their_prototypes_stay_and_reach_the_person_merged_into(self):
		thread = say(self.doc.name, "d2tlcmerga", self.old, "@[d2tlchost] on the host's")
		path = "src/variants/@d2tlcmerga/compact.vue"
		prototype_files.write_files(self.doc.name, [{"path": path, "content": VARIANT}])
		versions.note(self.doc.name, path, versions.ADDED, "d2tlcmerga")
		version = versions.commit(self.doc, "theirs", by="d2tlcmerga")
		tree = prototype_files.prototype_dir(self.own.name)

		jobs = self.merge()

		self.assertFalse(frappe.db.exists("User", self.old))
		self.assertTrue(frappe.db.exists("Sketch Prototype", self.own.name))
		self.assertTrue(os.path.isdir(tree))
		self.assertEqual(frappe.db.get_value("Sketch Comment", thread, "author"), "d2tlcmerga")
		self.assertEqual(frappe.db.get_value(versions.VERSION, version.name, "author"), "d2tlcmerga")

		sweep = next(j for j in jobs if str(j["method"]).endswith("rewrite_owner_fields"))
		frappe.get_attr(sweep["method"])(old_name=sweep["old_name"], new_name=sweep["new_name"])
		self.assertEqual(frappe.db.get_value("Sketch Prototype", self.own.name, "owner"), self.new)

	def test_a_merge_keeps_one_token_one_seat_and_folds_the_read_marks(self):
		sketch_token.get_or_create(self.old)
		kept = sketch_token.get_or_create(self.new)
		for user in (self.old, self.new):
			badges.record(self.doc.name, user, "Thread", "t1", frappe.utils.now())
		badges.record(self.doc.name, self.old, "Thread", "t2", frappe.utils.now())

		for user in (self.old, self.new):
			frappe.get_doc(
				{"doctype": "Sketch Prototype Editor", "prototype": self.doc.name, "user": user}
			).insert(ignore_permissions=True)

		self.merge()

		self.assertEqual(
			frappe.db.count("Sketch Prototype Editor", {"prototype": self.doc.name, "user": self.new}), 1
		)
		self.assertEqual(sketch_token.resolve(kept), self.new)
		self.assertFalse(frappe.db.exists("Sketch Token", self.old))
		self.assertEqual(frappe.db.count("Sketch Seen", {"user": self.old}), 0)
		self.assertEqual(frappe.db.count("Sketch Seen", {"user": self.new}), 2)


class TestForgetPatch(IntegrationTestCase):
	"""People deleted before Sketch forgot them on delete: the patch forgets them after."""

	def setUp(self):
		super().setUp()
		self.host = utils.make_user("lchost", "d2tlchost")
		self.addCleanup(utils.drop_user, self.host)
		self.gone = utils.make_user("lcgone", "d2tlcgone")
		self.addCleanup(utils.drop_user, self.gone)
		self.doc = utils.make_prototype(
			self.host, "d2t-lc-host", files={"src/App.vue": "<template><p /></template>\n"}, is_public=True
		)

	def delete_the_old_way(self):
		"""A delete from before `after_delete` forgot anything: the rows keep the username."""
		with mock.patch.object(user_hooks, "after_delete"):
			frappe.delete_doc("User", self.gone, ignore_permissions=True)

	def test_rows_older_than_the_account_that_holds_the_name_now_are_forgotten(self):
		from sketch.patches.v1_0 import forget_deleted_people

		old = say(self.doc.name, "d2tlcgone", self.gone, "theirs")
		mention = say(self.doc.name, "d2tlchost", self.host, "@[d2tlcgone] look")
		self.delete_the_old_way()
		heir = utils.make_user("lcheir", "d2tlcgone")
		self.addCleanup(utils.drop_user, heir)
		mine = say(self.doc.name, "d2tlcgone", heir, "mine, @[d2tlchost]")
		again = say(self.doc.name, "d2tlchost", self.host, "@[d2tlcgone] and you")

		forget_deleted_people.execute()

		def author(comment):
			return frappe.db.get_value("Sketch Comment", comment, "author")

		self.assertEqual(author(old), sharing.DELETED_AUTHOR)
		self.assertEqual(author(mine), "d2tlcgone")
		row = frappe.db.get_value("Sketch Comment", mention, ["text", "mentions"], as_dict=True)
		self.assertEqual((row.text, badges.mentions(row)), ("@Deleted user look", []))
		self.assertEqual(
			badges.mentions(frappe.db.get_value("Sketch Comment", again, ["mentions"], as_dict=True)),
			["d2tlcgone"],
		)

	def test_it_runs_before_owners_are_given_a_username(self):
		"""The backfill may hand a deleted person's username to an owner; forgetting comes first."""
		lines = [line.strip() for line in open(frappe.get_app_path("sketch", "patches.txt"))]
		forget = lines.index("sketch.patches.v1_0.forget_deleted_people")
		self.assertLess(forget, lines.index("sketch.patches.v1_0.give_prototype_owners_a_username"))


class TestUsernameOnCreate(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		self.user = utils.make_user("lcblank", "d2tlcblank")
		self.addCleanup(utils.drop_user, self.user)
		frappe.db.set_value("User", self.user, "username", None)

	def test_a_prototype_gives_its_owner_a_username_from_their_email(self):
		with set_user(self.user):
			doc = prototype.create("d2t blank owner")
		self.addCleanup(utils.drop_prototype, doc.name)

		username = utils.username_of(self.user)
		self.assertEqual(username, "d2t-lcblank")
		link = prototype.public_url(doc)
		self.assertTrue(link.endswith(f"/u/d2t-lcblank/{doc.slug}"), link)

	def test_a_taken_username_gets_a_number(self):
		taken = utils.make_user("lctaken", "d2t-lcblank")
		self.addCleanup(utils.drop_user, taken)
		with set_user(self.user):
			doc = prototype.create("d2t blank owner")
		self.addCleanup(utils.drop_prototype, doc.name)

		self.assertEqual(utils.username_of(self.user), "d2t-lcblank-2")

	def test_a_name_a_deleted_editor_left_in_history_gets_a_number(self):
		"""This account is older than the deleted editor's folder, so with their name it would be credited with it."""
		host = utils.make_user("lchost", "d2tlchost")
		self.addCleanup(utils.drop_user, host)
		gone = utils.make_user("lcgone", "d2t-lcblank")
		self.addCleanup(utils.drop_user, gone)
		doc = utils.make_prototype(host, "d2t-lc-host", files={"src/App.vue": "<template><p /></template>\n"})
		path = "src/variants/@d2t-lcblank/compact.vue"
		prototype_files.write_files(doc.name, [{"path": path, "content": VARIANT}])
		versions.note(doc.name, path, versions.ADDED, "d2t-lcblank")
		versions.commit(doc, "theirs", by="d2t-lcblank")
		frappe.delete_doc("User", gone, ignore_permissions=True)

		with set_user(self.user):
			mine = prototype.create("d2t blank owner")
		self.addCleanup(utils.drop_prototype, mine.name)

		self.assertEqual(utils.username_of(self.user), "d2t-lcblank-2")

	def test_names_sketch_still_holds_are_passed_over(self):
		self.assertFalse(user_hooks.is_named("d2t-lcnobody"))
		host = utils.make_user("lchost", "d2tlchost")
		self.addCleanup(utils.drop_user, host)
		doc = utils.make_prototype(
			host, "d2t-lc-host", files={"src/App.vue": "<template><p /></template>\n"}, is_public=True
		)
		say(doc.name, "d2tlchost", host, "@[d2tlchost] note to self")
		self.assertTrue(user_hooks.is_named("d2tlchost"), "a comment's author")
		frappe.db.set_value(
			"Sketch Comment", {"prototype": doc.name}, {"author": "x", "mentions": '["d2t-lcmentioned"]'}
		)
		self.assertTrue(user_hooks.is_named("d2t-lcmentioned"), "a mention")
		frappe.db.set_value(
			"Sketch Comment", {"prototype": doc.name}, {"mentions": "[]", "text": "@[d2t-lcsaid] hi"}
		)
		self.assertTrue(
			user_hooks.is_named("d2t-lcsaid"), "a mention in the words only, as forget_mentions finds it"
		)

	def test_a_set_username_is_never_changed(self):
		frappe.db.set_value("User", self.user, "username", "d2tlcblank")
		with set_user(self.user):
			doc = prototype.create("d2t blank owner")
		self.addCleanup(utils.drop_prototype, doc.name)

		self.assertEqual(utils.username_of(self.user), "d2tlcblank")


class TestUsernameFromEmail(IntegrationTestCase):
	def test_the_local_part_is_fitted_to_the_rules(self):
		cases = {
			"Jane.Doe+work@x.com": "jane-doe-work",
			"42-ops@x.com": "ops",
			"a@x.com": "a-user",
			"__@x.com": "user",
			f"{'x' * 40}@x.com": "x" * 30,
			"anna--b-@x.com": "anna-b",
		}
		for email, expected in cases.items():
			with self.subTest(email=email):
				value = user_hooks.username_from_email(email)
				self.assertEqual(value, expected)
				user_hooks.check_format(value)

	def test_a_suffix_still_fits_thirty(self):
		with mock.patch.object(user_hooks, "is_taken", side_effect=lambda v: not v.endswith("-3")):
			self.assertEqual(user_hooks.free_username("y" * 30), "y" * 28 + "-3")
