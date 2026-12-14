# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Sharing: the owner invites people by username, their agents add variants.

The rules this file holds:

- Invite by exact username only; the three refusals read as the dialog prints them.
- An editor writes under `src/variants/@<own username>/` and nowhere else.
- "Made by" is the folder the token could write, never a name in the file.
- An editor never changes the default or the owner's files. Their notes are their own, both ways.
- A private Prototype is for the owner and the invited. A removed editor is out at once,
  and their variants stay.
- A restore brings editors' variants back and never deletes one added since. An editor's commit carries their name.
"""

import json
import time
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase, set_user

from sketch import (
	annotations,
	api,
	editor_variants,
	prototype,
	prototype_files,
	sharing,
	variant_default,
	versions,
	viewer_api,
)
from sketch.mcp import tools
from sketch.tests import utils
from sketch.tests.test_viewer_api import delete_session, open_session, post
from sketch.viewer import SketchViewerRenderer

HOME = """<script setup>
import { Variants } from 'sketch:variants'
</script>

<template>
  <Variants name="KPI strip">
    <template #wide><p>Wide</p></template>
    <template #tall><p>Tall</p></template>
  </Variants>
</template>
"""

FILES = {
	"src/App.vue": "<template><RouterView /></template>\n",
	"src/router.ts": "export default []\n",
	"src/pages/Home.vue": HOME,
	"src/components/KpiStrip.vue": "<template><div>strip</div></template>\n",
}

PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
COMPACT = '<variant set="KPI strip" name="Compact" />\n<template><p>Compact</p></template>\n'
WRAP = '<variant component="src/components/KpiStrip.vue" name="Dense" />\n<template><p>Dense</p></template>\n'


class ShareCase(IntegrationTestCase):
	"""An owner, an editor-to-be, a reader and a prototype with one set."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		utils.require_runtime()
		cls.owner = utils.make_user("shown", "d2tshown")
		cls.addClassCleanup(utils.drop_user, cls.owner)
		cls.ed = utils.make_user("shed", "d2tshed")
		cls.addClassCleanup(utils.drop_user, cls.ed)
		cls.other = utils.make_user("shoth", "d2tshoth")
		cls.addClassCleanup(utils.drop_user, cls.other)
		cls.reader = utils.make_user("shrd", "d2tshrd")
		cls.addClassCleanup(utils.drop_user, cls.reader)

	def setUp(self):
		super().setUp()
		self.doc = utils.make_prototype(self.owner, "d2t-share", files=FILES)
		self.addCleanup(utils.drop_prototype, self.doc.name)
		self.folder = "src/variants/@d2tshed/"

	def invite(self, user=None):
		with set_user(self.owner):
			return api.invite_editor(self.doc.slug, utils.username_of(user or self.ed))

	def agent(self, user, tool, **args):
		"""One MCP tool call as `user`. Returns the whole reply."""
		with set_user(user):
			if tool not in ("list_prototypes", "list_runtimes", "get_skill"):
				args.setdefault("prototype", self.ref(user))
			return tools.call_tool(tool, args)

	def ref(self, user):
		return self.doc.slug if user == self.owner else f"{utils.username_of(self.owner)}/{self.doc.slug}"

	def ok(self, reply):
		self.assertFalse(reply["isError"], reply["content"][0]["text"])
		return reply

	def refused(self, reply):
		self.assertTrue(reply["isError"], reply["content"][0]["text"])
		return reply["content"][0]["text"]

	def tree(self):
		return prototype_files.read_tree(self.doc.name)

	def page_data_for(self, user):
		"""What the Viewer gives this person: the shell's boot JSON over the frame's data slot."""
		renderer = SketchViewerRenderer(path=f"u/d2tshown/{self.doc.slug}")
		with set_user(user):
			self.assertTrue(renderer.can_render(), user)
			return {**renderer.frame_payload(), **renderer.shell_payload()}

	def delete_as(self, user, option):
		"""The shell's delete, with this person's session."""
		with set_user(user):
			return viewer_api.delete_variant(self.doc.name, option=option)

	def undo_delete_as(self, user, option, sequence):
		with set_user(user):
			return viewer_api.undo_delete_variant(self.doc.name, option=option, sequence=str(sequence))

	def add_variant(self, content=COMPACT, name="compact.vue", commit=True):
		self.invite()
		self.ok(self.agent(self.ed, "write_files", files=[{"path": self.folder + name, "content": content}]))
		if commit:
			self.ok(self.agent(self.ed, "commit", prompt="Add a compact KPI strip"))


class TestInvite(ShareCase):
	def test_the_owner_invites_by_exact_username_and_the_editor_is_listed(self):
		state = self.invite()
		self.assertEqual([e["username"] for e in state["editors"]], ["d2tshed"])
		self.assertEqual(state["owner"]["username"], "d2tshown")
		self.assertFalse(state["is_public"])
		self.assertTrue(state["public_url"].endswith("/u/d2tshown/d2t-share"))
		with set_user(self.owner):
			self.assertEqual(api.share_info(self.doc.slug)["editors"], state["editors"])

	def test_the_share_state_never_carries_an_email(self):
		"""A username is public, a login email is not: inviting then removing must not map one to the other."""
		states = [self.invite()]
		with set_user(self.owner):
			states.append(api.share_info(self.doc.slug))
			states.append(api.remove_editor(self.doc.slug, "d2tshed"))

		for state in states:
			for person in [state["owner"], *state["editors"]]:
				self.assertEqual(set(person), {"username", "full_name", "user_image"})
			self.assertNotIn("@example.com", frappe.as_json(state))

	def test_the_editor_cap_holds(self):
		with patch.object(sharing, "MAX_EDITORS", 1):
			self.invite()
			with self.assertRaises(frappe.ValidationError):
				self.invite(self.other)

		self.assertEqual(frappe.db.count(sharing.EDITOR, {"prototype": self.doc.name}), 1)

	def test_an_at_sign_and_capitals_still_name_the_person(self):
		with set_user(self.owner):
			state = api.invite_editor(self.doc.slug, " @D2TSHED ")
		self.assertEqual(len(state["editors"]), 1)

	def test_the_refusals_read_as_the_dialog_prints_them(self):
		with set_user(self.owner):
			with self.assertRaises(frappe.ValidationError) as unknown:
				api.invite_editor(self.doc.slug, "xyz")
			self.assertIn("No Sketch user called “xyz”", str(unknown.exception))
			with self.assertRaises(frappe.ValidationError) as me:
				api.invite_editor(self.doc.slug, "d2tshown")
			self.assertIn("That's you", str(me.exception))
			api.invite_editor(self.doc.slug, "d2tshed")
			with self.assertRaises(frappe.ValidationError) as twice:
				api.invite_editor(self.doc.slug, "d2tshed")
			self.assertIn("Sketch Test shed is already an editor", str(twice.exception))

	def test_a_part_of_a_username_names_nobody(self):
		with set_user(self.owner):
			for typed in ("d2tsh", "d2tshe", "d2t%", "%", "*"):
				with self.subTest(typed=typed), self.assertRaises(frappe.ValidationError):
					api.invite_editor(self.doc.slug, typed)

		self.assertEqual(sharing.editors(self.doc.name), [])

	def test_only_the_owner_shares(self):
		self.invite()
		for user in (self.ed, self.reader):
			with set_user(user):
				for call in (
					lambda: api.share_info(self.doc.slug),
					lambda: api.invite_editor(self.doc.slug, "d2tshrd"),
					lambda: api.remove_editor(self.doc.slug, "d2tshed"),
				):
					with self.subTest(user=user), self.assertRaises(frappe.DoesNotExistError):
						call()

	def test_remove_then_invite_again_is_undo(self):
		self.invite()
		with set_user(self.owner):
			gone = api.remove_editor(self.doc.slug, "d2tshed")
			self.assertEqual(gone["editors"], [])
			with self.assertRaises(frappe.DoesNotExistError):
				api.remove_editor(self.doc.slug, "d2tshed")
			back = api.invite_editor(self.doc.slug, "d2tshed")
		self.assertEqual([e["username"] for e in back["editors"]], ["d2tshed"])

	def test_twenty_editors_all_list(self):
		made = []
		for n in range(20):
			email = utils.make_user(f"shmany{n}", f"d2tshmany{n}")
			made.append(email)
			self.addCleanup(utils.drop_user, email)
			with set_user(self.owner):
				api.invite_editor(self.doc.slug, f"d2tshmany{n}")

		with set_user(self.owner):
			self.assertEqual(len(api.share_info(self.doc.slug)["editors"]), 20)

	def test_deleting_the_prototype_drops_its_invitations(self):
		self.invite()
		utils.drop_prototype(self.doc.name)
		self.assertEqual(frappe.db.count("Sketch Prototype Editor", {"prototype": self.doc.name}), 0)


class TestSharedWithMe(ShareCase):
	def test_an_editor_sees_it_with_the_owner_and_nobody_else_does(self):
		self.invite()
		with set_user(self.ed):
			rows = api.shared_prototypes()
		self.assertEqual([r["slug"] for r in rows], ["d2t-share"])
		self.assertEqual(rows[0]["owner"]["username"], "d2tshown")
		self.assertEqual(rows[0]["viewer_path"], "/u/d2tshown/d2t-share")
		for user in (self.reader, self.owner):
			with set_user(user):
				self.assertEqual(api.shared_prototypes(), [])

	def test_the_gallery_card_says_who_it_is_shared_with_and_a_shared_card_does_not(self):
		with set_user(self.owner):
			self.assertEqual(api.list_prototypes()[0]["editors"], [])

		self.invite()
		with set_user(self.owner):
			row = api.list_prototypes()[0]
		self.assertEqual([e["username"] for e in row["editors"]], ["d2tshed"])
		self.assertEqual(sorted(row["editors"][0]), ["full_name", "user_image", "username"], "no email goes out")
		with set_user(self.ed):
			self.assertEqual(api.shared_prototypes()[0]["editors"], [])

	def test_the_list_is_empty_for_a_user_nobody_invited(self):
		with set_user(self.reader):
			self.assertEqual(api.shared_prototypes(), [])

	def test_list_prototypes_for_an_editor_marks_the_role_and_the_owner(self):
		self.invite()
		mine = utils.make_prototype(self.ed, "d2t-share", files=FILES)
		self.addCleanup(utils.drop_prototype, mine.name)
		with set_user(self.ed):
			rows = tools.call_tool("list_prototypes", {})["structuredContent"]["prototypes"]

		by_slug = {r["slug"]: r for r in rows}
		self.assertEqual(by_slug["d2t-share"]["role"], "owner", "the editor's own, same slug")
		shared = by_slug["d2tshown/d2t-share"]
		self.assertEqual(shared["role"], "editor")
		self.assertEqual(shared["owner"]["username"], "d2tshown")
		self.assertEqual(shared["id"], self.doc.name)
		with set_user(self.owner):
			own = tools.call_tool("list_prototypes", {})["structuredContent"]["prototypes"]
		self.assertEqual([(r["slug"], r["role"]) for r in own], [("d2t-share", "owner")])


class TestWritePaths(ShareCase):
	def test_an_editor_writes_inside_their_folder(self):
		self.invite()
		self.ok(self.agent(self.ed, "write_files", files=[{"path": self.folder + "compact.vue", "content": COMPACT}]))
		self.assertEqual(self.tree()[self.folder + "compact.vue"], COMPACT)
		self.ok(
			self.agent(
				self.ed,
				"edit_file",
				path=self.folder + "compact.vue",
				old_string="Compact</p>",
				new_string="Compacter</p>",
			)
		)
		self.ok(self.agent(self.ed, "delete_file", path=self.folder + "compact.vue"))
		self.assertNotIn(self.folder + "compact.vue", self.tree())

	def test_an_editor_is_refused_everywhere_else(self):
		self.invite()
		before = self.tree()
		outside = (
			"src/App.vue",
			"src/pages/Home.vue",
			"src/variants/@d2tshown/x.vue",
			"src/variants/@d2tshoth/x.vue",
			"src/variants/@d2tshed/../../App.vue",
			"src/variants/@d2tshed/../@d2tshoth/x.vue",
			"src/variants/@d2tshedder/x.vue",
			"src/variants/@d2tshed",
			"src/variants/adopted/x.vue",
			"src/variants/adopted.json",
			"/etc/passwd",
			"src/variants/@d2tshed/x.css",
		)
		for path in outside:
			with self.subTest(path=path):
				self.refused(self.agent(self.ed, "write_files", files=[{"path": path, "content": COMPACT}]))

		self.refused(self.agent(self.ed, "edit_file", path="src/pages/Home.vue", old_string="Wide", new_string="x"))
		self.refused(
			self.agent(self.ed, "edit_files", edits=[{"path": "src/App.vue", "old_string": "Router", "new_string": "x"}])
		)
		self.refused(self.agent(self.ed, "delete_file", path="src/pages/Home.vue"))
		self.refused(
			self.agent(
				self.ed,
				"upload_asset",
				path="src/assets/logo.js",
				data_base64="iVBORw0KGgo=",
				mime_type="image/png",
			)
		)
		self.assertEqual(self.tree(), before, "not one byte of the owner's tree moved")

	def test_one_bad_path_in_a_batch_writes_none(self):
		self.invite()
		self.refused(
			self.agent(
				self.ed,
				"write_files",
				files=[
					{"path": self.folder + "good.vue", "content": COMPACT},
					{"path": "src/App.vue", "content": "x"},
				],
			)
		)
		self.assertNotIn(self.folder + "good.vue", self.tree())

	def test_a_variant_tag_that_cannot_work_is_refused_when_written(self):
		self.invite()
		for bad in (
			"<variant set='KPI strip' />",
			'<variant name="x" />',
			'<variant set="a" component="src/components/A.vue" name="x" />',
			'<variant component="components/A.vue" name="x" />',
			f'<variant set="a" name="{"x" * 61}" />',
		):
			with self.subTest(bad=bad):
				self.refused(self.agent(self.ed, "write_files", files=[{"path": self.folder + "a.vue", "content": bad}]))

		self.ok(self.agent(self.ed, "write_files", files=[{"path": self.folder + "helper.vue", "content": "<template><i/></template>"}]))

	def test_a_tag_with_no_end_is_read_in_linear_time(self):
		"""`<variant ` repeated with no `>` took 18 s at 200 KB, on a web worker, before the folder quota ran."""
		self.invite()
		started = time.monotonic()
		self.ok(
			self.agent(
				self.ed,
				"write_files",
				files=[{"path": self.folder + "open.vue", "content": "<variant " * 22_000}],
			)
		)
		self.assertLess(time.monotonic() - started, 5)

		started = time.monotonic()
		self.assertIsNone(sharing.variant_meta("<variant " * 110_000))
		self.assertLess(time.monotonic() - started, 1)

	def test_the_tag_reader_finds_what_it_always_found(self):
		for source, meta in (
			('<variant set="A" name="B" />', {"name": "B", "set": "A", "component": "", "from": ""}),
			(
				"<p>x</p><VARIANT set='A' name='B' from=\"c\">",
				{"name": "B", "set": "A", "component": "", "from": "c"},
			),
			('<variants><variant set="A" name="B"/>', {"name": "B", "set": "A", "component": "", "from": ""}),
			("<variant set=A name=B", None),
			("no tag", None),
		):
			with self.subTest(source=source):
				self.assertEqual(sharing.variant_meta(source), meta)

	def test_an_editors_folder_is_small(self):
		self.invite()
		files = [{"path": f"{self.folder}f{n}.vue", "content": "<template><i/></template>"} for n in range(31)]
		self.refused(self.agent(self.ed, "write_files", files=files))
		big = [{"path": self.folder + "big.vue", "content": "<template>" + "x" * 500_000 + "</template>"}]
		self.refused(self.agent(self.ed, "write_files", files=big))

	def test_an_edit_cannot_grow_an_editors_folder_past_its_size_or_break_its_tag(self):
		self.add_variant()
		path = self.folder + "compact.vue"
		grow = {"path": path, "old_string": "Compact</p>", "new_string": "x" * 500_000 + "</p>"}
		self.assertIn("400 KB", self.refused(self.agent(self.ed, "edit_file", **grow)))
		self.assertIn("400 KB", self.refused(self.agent(self.ed, "edit_files", edits=[grow])))
		self.refused(self.agent(self.ed, "edit_file", path=path, old_string='name="Compact"', new_string='name=""'))
		self.assertEqual(self.tree()[path], COMPACT)

	def test_an_editors_picture_goes_in_their_folder(self):
		self.invite()
		self.ok(
			self.agent(
				self.ed,
				"upload_asset",
				path=self.folder + "assets/logo.js",
				data_base64=PNG,
				mime_type="image/png",
			)
		)
		self.assertIn(self.folder + "assets/logo.js", self.tree())

	def test_a_reader_and_a_removed_editor_write_nothing(self):
		self.invite()
		with set_user(self.owner):
			api.remove_editor(self.doc.slug, "d2tshed")
		for user in (self.reader, self.ed):
			with self.subTest(user=user):
				text = self.refused(
					self.agent(
						user,
						"write_files",
						prototype=f"d2tshown/{self.doc.slug}",
						files=[{"path": self.folder + "a.vue", "content": COMPACT}],
					)
				)
				self.assertIn("No prototype", text)

		self.assertNotIn(self.folder + "a.vue", self.tree())

	def test_the_owners_agent_keeps_the_whole_tree_editor_folders_included(self):
		self.add_variant()
		self.ok(self.agent(self.owner, "edit_file", path=self.folder + "compact.vue", old_string="Compact</p>", new_string="Fixed</p>"))
		self.ok(self.agent(self.owner, "write_files", files=[{"path": "src/App.vue", "content": "<template>x</template>"}]))
		self.ok(self.agent(self.owner, "delete_file", path=self.folder + "compact.vue"))


class TestEditorsCannotDecide(ShareCase):
	def test_every_owner_only_tool_refuses_an_editor(self):
		self.invite()
		for tool, args in (
			("set_public", {"is_public": True}),
			("set_name", {"name": "Mine now"}),
			("set_runtime", {"version": utils.newest_runtime()}),
			("restore_version", {"sequence": 1}),
		):
			with self.subTest(tool=tool):
				text = self.refused(self.agent(self.ed, tool, **args))
				self.assertIn("Only the owner", text)

		self.doc.reload()
		self.assertFalse(self.doc.is_public)
		self.assertEqual(self.doc.title, "d2t-share")

	def test_an_editor_cannot_make_a_default_by_any_door(self):
		self.add_variant()
		with set_user(self.ed):
			with self.assertRaises(frappe.DoesNotExistError):
				api.set_variant_default(self.doc.slug, "src/pages/Home.vue", "KPI strip", "tall")

			with self.assertRaises(frappe.DoesNotExistError):
				api.set_variant_default("d2tshown/d2t-share", "src/pages/Home.vue", "KPI strip", "tall")

		# The shell's session API has no default door at all: Make default is the owner's, by slug.
		self.assertFalse(hasattr(viewer_api, "set_variant_default"))
		self.assertEqual(self.page_data_for(self.ed)["role"], "editor")

		self.assertEqual(self.tree()["src/pages/Home.vue"], HOME)



class TestEditorNotes(ShareCase):
	"""An editor keeps notes of their own. Theirs and the owner's never meet, by any door."""

	NOTE = {"id": "n1", "route": "/", "note": "owner's", "offset": {"x": 0, "y": 0}, "rect": {}}

	def body(self, note: str, id: str = "n1") -> str:
		return json.dumps({"notes": [{**self.NOTE, "id": id, "note": note}], "tweaks": [], "prompt": ""})

	def save_as(self, user, note: str, id: str = "e1"):
		"""The shell's save, with `user`'s session and the epoch their page read."""
		epoch = self.page_data_for(user)["annotations_epoch"]
		with set_user(user):
			return viewer_api.save_annotations(self.doc.name, self.body(note, id), str(epoch))

	def save_as_editor(self, note: str, id: str = "e1"):
		return self.save_as(self.ed, note, id)

	def setUp(self):
		super().setUp()
		self.invite()
		annotations.save(self.doc.name, self.body("owner's"), 0)

	def notes(self, reply) -> list[str]:
		return [n["note"] for n in self.ok(reply)["structuredContent"]["notes"]]

	def test_the_editors_page_carries_their_own_notes_and_never_the_owners(self):
		page = self.page_data_for(self.ed)
		self.assertEqual(page["role"], "editor")
		self.assertEqual(page["annotations"]["notes"], [])
		self.assertNotIn("owner's", json.dumps(page))

	def test_an_editor_saves_their_own_and_the_owner_never_sees_them(self):
		self.save_as_editor("editor's")
		self.assertEqual(self.notes(self.agent(self.owner, "get_annotations")), ["owner's"])
		self.assertEqual(self.notes(self.agent(self.ed, "get_annotations")), ["editor's"])
		self.assertEqual(self.page_data_for(self.owner)["annotations"]["notes"][0]["note"], "owner's")
		self.assertEqual(self.page_data_for(self.ed)["annotations"]["notes"][0]["note"], "editor's")

	def test_clearing_touches_only_the_callers_notes(self):
		self.save_as_editor("editor's")
		self.ok(self.agent(self.ed, "clear_annotations"))
		self.assertEqual(self.notes(self.agent(self.ed, "get_annotations")), [])
		self.assertEqual(self.notes(self.agent(self.owner, "get_annotations")), ["owner's"])

		self.save_as_editor("again")
		self.ok(self.agent(self.owner, "clear_annotations"))
		self.assertEqual(self.notes(self.agent(self.owner, "get_annotations")), [])
		self.assertEqual(self.notes(self.agent(self.ed, "get_annotations")), ["again"])

	def test_the_owners_session_writes_the_owners_notes_never_an_editors(self):
		self.save_as(self.owner, "owner again", id="n1")
		self.assertEqual(self.notes(self.agent(self.owner, "get_annotations")), ["owner again"])
		self.assertEqual(self.notes(self.agent(self.ed, "get_annotations")), [])

	def test_a_removed_editors_session_saves_nothing(self):
		epoch = self.page_data_for(self.ed)["annotations_epoch"]
		with set_user(self.owner):
			api.remove_editor(self.doc.slug, "d2tshed")
		with set_user(self.ed), self.assertRaises(frappe.DoesNotExistError):
			viewer_api.save_annotations(self.doc.name, self.body("late", "e1"), str(epoch))

	def test_a_disabled_editors_session_saves_nothing(self):
		frappe.db.commit()  # the request runs on its own connection
		sid, token = open_session(self.ed)
		self.addCleanup(delete_session, sid)
		path = "/api/method/sketch.viewer_api.save_annotations"
		form = {"name": self.doc.name, "data": self.body("late", "e1"), "epoch": "0"}
		headers = {"Cookie": f"sid={sid}", "X-Frappe-CSRF-Token": token}

		# Disabling a person ends their sessions, so the shell they still have open writes nothing.
		self.set_enabled(self.ed, 0)
		self.addCleanup(self.set_enabled, self.ed, 1)
		frappe.db.commit()
		self.assertNotEqual(post(path, form, headers), 200)
		self.assertEqual(annotations.read(self.doc.name, editor=self.ed)["notes"], [])

	def set_enabled(self, user, enabled):
		doc = frappe.get_doc("User", user)
		doc.enabled = enabled
		doc.save(ignore_permissions=True)

	def test_a_reader_and_a_stranger_get_no_notes(self):
		for user in (self.reader, self.other):
			with self.subTest(user=user):
				self.refused(self.agent(user, "get_annotations"))
				self.refused(self.agent(user, "clear_annotations"))


class TestStamping(ShareCase):
	def test_made_by_is_the_folder_and_the_page_gets_the_name_from_the_user_row(self):
		self.add_variant()
		page = self.page_data_for(self.owner)
		self.assertEqual(page["authors"]["d2tshed"]["name"], "Sketch Test shed")
		self.assertEqual(page["role"], "owner")

	def test_a_file_cannot_name_another_author(self):
		self.invite()
		forged = '<variant set="KPI strip" name="Compact" author="d2tshown" by="d2tshown" made-by="@d2tshown" />\n<template><p>x</p></template>\n'
		self.ok(self.agent(self.ed, "write_files", files=[{"path": self.folder + "forged.vue", "content": forged}]))
		page = self.page_data_for(self.owner)
		self.assertEqual(sharing.author_of_path(self.folder + "forged.vue"), "d2tshed")
		self.assertNotIn("d2tshown", page["authors"], "the file's claim is never read")
		self.assertIn("d2tshed", page["authors"])

	def test_an_editor_cannot_write_into_another_editors_folder(self):
		self.invite()
		with set_user(self.owner):
			api.invite_editor(self.doc.slug, "d2tshoth")
		self.refused(
			self.agent(self.ed, "write_files", files=[{"path": "src/variants/@d2tshoth/x.vue", "content": COMPACT}])
		)
		self.assertNotIn("src/variants/@d2tshoth/x.vue", self.tree())

	def test_a_folder_that_matches_no_user_has_no_author(self):
		prototype_files.write_files(self.doc.name, [{"path": "src/variants/@d2tnobody/a.vue", "content": COMPACT}])
		page = self.page_data_for(self.owner)
		self.assertNotIn("d2tnobody", page["authors"])

	def test_the_owners_variants_carry_no_author(self):
		self.assertIsNone(sharing.author_of_path("src/pages/Home.vue"))
		self.assertIsNone(sharing.author_of_path("src/variants/adopted/a.vue"))
		self.assertEqual(sharing.author_of_path("src/variants/@a-b/x/y.vue"), "a-b")


class TestPrivate(ShareCase):
	def test_the_owner_and_the_invited_see_it_and_a_reader_does_not(self):
		self.invite()
		for user, sees in ((self.owner, True), (self.ed, True), (self.reader, False), ("Guest", False)):
			with self.subTest(user=user):
				renderer = SketchViewerRenderer(path=f"u/d2tshown/{self.doc.slug}")
				with set_user(user):
					self.assertEqual(renderer.can_render(), sees)
					self.assertEqual(sharing.can_view(self.doc.name, user), sees)

	def test_the_editor_reads_the_source_and_the_reader_cannot(self):
		self.invite()
		with set_user(self.ed):
			self.assertTrue(api.list_prototype_files(self.doc.slug, "d2tshown"))
		with set_user(self.reader), self.assertRaises(frappe.DoesNotExistError):
			api.list_prototype_files(self.doc.slug, "d2tshown")

	def test_the_editor_comments_on_a_private_prototype_and_the_reader_cannot(self):
		self.invite()
		for user, ok in ((self.ed, True), (self.reader, False)):
			with self.subTest(user=user), set_user(user):
				if ok:
					self.assertEqual(viewer_api.comments_list(self.doc.name)["threads"], [])
				else:
					with self.assertRaises(frappe.DoesNotExistError):
						viewer_api.comments_list(self.doc.name)

	def test_a_removed_editor_loses_everything_at_once_and_their_variants_stay(self):
		self.add_variant()
		with set_user(self.ed):
			self.assertEqual(viewer_api.comments_list(self.doc.name)["threads"], [], "they could comment a moment ago")
		with set_user(self.owner):
			api.remove_editor(self.doc.slug, "d2tshed")

		renderer = SketchViewerRenderer(path=f"u/d2tshown/{self.doc.slug}")
		with set_user(self.ed):
			self.assertFalse(renderer.can_render())
			self.assertEqual(api.shared_prototypes(), [])
			with self.assertRaises(frappe.DoesNotExistError):
				api.list_prototype_files(self.doc.slug, "d2tshown")

		with set_user(self.ed), self.assertRaises(frappe.DoesNotExistError):
			viewer_api.comments_list(self.doc.name)
		with self.assertRaises(frappe.DoesNotExistError):
			self.delete_as(self.ed, "@d2tshed/compact")

		listed = self.agent(self.ed, "list_prototypes")["structuredContent"]["prototypes"]
		self.assertEqual(listed, [])
		self.assertIn(self.folder + "compact.vue", self.tree(), "their variants stay")

	def test_making_it_public_opens_it_to_a_reader_again(self):
		with set_user(self.owner):
			api.set_public(self.doc.slug, True)
		with set_user(self.reader):
			self.assertTrue(sharing.can_view(self.doc.name, self.reader))
			self.assertEqual(sharing.role_of(self.doc.name, self.reader), "viewer")

	def test_the_five_standings(self):
		self.invite()
		roles = {
			self.owner: "owner",
			self.ed: "editor",
			self.reader: "viewer",
			"Guest": "guest",
		}
		for user, role in roles.items():
			with self.subTest(user=user):
				self.assertEqual(sharing.role_of(self.doc.name, user), role)

	def test_the_viewer_over_http_serves_the_editor_and_not_the_reader(self):
		utils.require_webserver()
		self.invite()
		path = f"/u/d2tshown/{self.doc.slug}"
		for params in ("", "?frame=1"):
			with self.subTest(params=params):
				editor = utils.request("GET", path + params, headers=utils.api_auth_header(self.ed))
				reader = utils.request("GET", path + params, headers=utils.api_auth_header(self.reader))
				guest = utils.request("GET", path + params)
				self.assertEqual((editor.status_code, reader.status_code, guest.status_code), (200, 404, 404))

		shell = utils.shell_slot(utils.request("GET", path, headers=utils.api_auth_header(self.ed)).text)
		self.assertEqual(shell["role"], "editor")
		self.assertEqual(shell["annotations"]["notes"], [], "an editor keeps notes of their own")
		frame = utils.data_slot(utils.request("GET", path + "?frame=1", headers=utils.api_auth_header(self.ed)).text)
		self.assertIn("src/pages/Home.vue", frame["files"])
		self.assertEqual(utils.credential_keys(frame), [])


class TestVersions(ShareCase):
	def test_an_editors_commit_carries_their_name_and_leaves_the_owners_pending(self):
		self.invite()
		self.ok(self.agent(self.owner, "write_files", files=[{"path": "src/pages/New.vue", "content": "<template>n</template>"}]))
		self.ok(self.agent(self.ed, "write_files", files=[{"path": self.folder + "a.vue", "content": COMPACT}]))
		made = self.ok(self.agent(self.ed, "commit", prompt="Add a compact strip"))["structuredContent"]
		self.assertEqual(made["changes"], [{"path": self.folder + "a.vue", "action": "added"}])
		row = versions.history(self.doc.name)[0]
		self.assertEqual(row["author"], "d2tshed")
		self.assertEqual(versions.pending(self.doc.name), [{"path": "src/pages/New.vue", "action": "added"}])
		owner_made = self.ok(self.agent(self.owner, "commit", prompt="Add a page"))["structuredContent"]
		self.assertEqual([c["path"] for c in owner_made["changes"]], ["src/pages/New.vue"])
		self.assertIsNone(versions.history(self.doc.name)[0]["author"])

	def test_the_owner_sees_the_author_in_the_list_and_an_editor_sees_only_their_own(self):
		self.add_variant()
		self.ok(self.agent(self.owner, "write_files", files=[{"path": "src/pages/New.vue", "content": "<template>n</template>"}]))
		self.ok(self.agent(self.owner, "commit", prompt="Owner private prompt"))
		with set_user(self.owner):
			rows = api.list_versions(self.doc.slug)
		self.assertEqual(rows[1]["author"], {"username": "d2tshed", "full_name": "Sketch Test shed"})
		self.assertIsNone(rows[0]["author"])
		mine = self.ok(self.agent(self.ed, "list_versions"))["structuredContent"]["versions"]
		self.assertEqual([v["prompt"] for v in mine], ["Add a compact KPI strip"])
		self.assertEqual(mine[0]["author"], "d2tshed")

	def test_changes_noted_one_call_at_a_time_all_reach_the_version(self):
		"""Each write, edit and delete notes one file. A later note must not drop an earlier one, or from another person."""
		self.invite()
		self.ok(self.agent(self.owner, "write_files", files=[{"path": "src/pages/New.vue", "content": "<template>n</template>"}]))
		for name in ("a", "b", "c"):
			self.ok(self.agent(self.ed, "write_files", files=[{"path": self.folder + name + ".vue", "content": COMPACT}]))
		self.ok(self.agent(self.ed, "commit", prompt="Three"))
		for name in ("a", "b", "c"):
			self.ok(self.agent(self.ed, "delete_file", path=self.folder + name + ".vue"))
		made = self.ok(self.agent(self.ed, "commit", prompt="Remove them"))["structuredContent"]
		self.assertEqual(sorted(c["path"] for c in made["changes"]), [self.folder + n + ".vue" for n in "abc"])
		self.assertEqual(versions.pending(self.doc.name), [{"path": "src/pages/New.vue", "action": "added"}])

	def test_an_editors_uncommitted_count_is_their_own(self):
		self.invite()
		self.ok(self.agent(self.owner, "write_files", files=[{"path": "src/pages/New.vue", "content": "<template>n</template>"}]))
		self.assertEqual(versions.pending_count(self.doc.name, "d2tshed"), 0)
		self.ok(self.agent(self.ed, "write_files", files=[{"path": self.folder + "a.vue", "content": COMPACT}]))
		self.assertEqual(versions.pending_count(self.doc.name, "d2tshed"), 1)
		self.assertEqual(versions.pending_count(self.doc.name), 1)


class TestRestore(ShareCase):
	def test_a_restore_never_deletes_or_reverts_an_editors_variant(self):
		self.ok(self.agent(self.owner, "commit", prompt="start") if versions.pending(self.doc.name) else self._first())
		v1 = versions.history(self.doc.name)[0]["sequence"]
		self.add_variant()
		self.ok(self.agent(self.owner, "write_files", files=[{"path": "src/pages/Home.vue", "content": HOME + "<!-- later -->\n"}]))
		self.ok(self.agent(self.owner, "commit", prompt="Later change"))

		with set_user(self.owner):
			preview = api.restore_version(self.doc.slug, v1, 1)
			self.assertEqual(preview["kept_editor_files"], 1)
			self.assertEqual([c["path"] for c in preview["changes"]], ["src/pages/Home.vue"])
			done = api.restore_version(self.doc.slug, v1)

		self.assertEqual(done["kept_editor_files"], 1)
		tree = self.tree()
		self.assertEqual(tree["src/pages/Home.vue"], HOME, "the owner's file went back")
		self.assertEqual(tree[self.folder + "compact.vue"], COMPACT, "the editor's variant stayed")

	def test_an_editor_file_changed_since_goes_back_as_the_version_held_it(self):
		self.add_variant()
		v_with = versions.history(self.doc.name)[0]["sequence"]
		self.ok(self.agent(self.ed, "edit_file", path=self.folder + "compact.vue", old_string="Compact</p>", new_string="Newer</p>"))
		self.ok(self.agent(self.ed, "commit", prompt="Tweak it"))
		with set_user(self.owner):
			api.restore_version(self.doc.slug, v_with)

		self.assertEqual(self.tree()[self.folder + "compact.vue"], COMPACT)

	def test_restoring_back_forward_leaves_the_editor_alone_too(self):
		self._first()
		v1 = versions.history(self.doc.name)[0]["sequence"]
		self.add_variant()
		with set_user(self.owner):
			restored = api.restore_version(self.doc.slug, v1)
			self.assertFalse(restored["recorded"] is True and restored["files_deleted"], "no file of the editor's was deleted")
		self.assertIn(self.folder + "compact.vue", self.tree())

	def test_a_restore_that_would_go_past_the_tree_cap_with_the_editors_files_is_refused(self):
		self._first()
		v1 = versions.history(self.doc.name)[0]["sequence"]
		held = len(self.tree())
		self.ok(self.agent(self.owner, "delete_file", path="src/extra.vue"))
		self.ok(self.agent(self.owner, "commit", prompt="room for one"))
		with patch.object(prototype_files, "MAX_TREE_FILES", held):
			self.add_variant()
			with set_user(self.owner), self.assertRaisesRegex(frappe.ValidationError, "keeps the 1 files invited editors added"):
				api.restore_version(self.doc.slug, v1)

			self.assertEqual(len(self.tree()), held, "nothing was written")
			self.ok(self.agent(self.owner, "edit_file", path="src/App.vue", old_string="RouterView", new_string="RouterView "))

	def test_a_restore_that_would_go_past_the_folder_cap_with_the_editors_files_is_refused(self):
		self.ok(self.agent(self.owner, "write_files", files=[{"path": "src/extra/one.vue", "content": "<template>e</template>"}]))
		self.ok(self.agent(self.owner, "commit", prompt="start"))
		v1 = versions.history(self.doc.name)[0]["sequence"]
		self.ok(self.agent(self.owner, "delete_file", path="src/extra/one.vue"))
		self.ok(self.agent(self.owner, "commit", prompt="room for one folder"))
		self.add_variant()
		held = len(prototype_files.folders_of(self.tree()))
		with patch.object(prototype_files, "MAX_TREE_DIRS", held):
			with set_user(self.owner), self.assertRaisesRegex(
				frappe.ValidationError, f"keeps the 1 files invited editors added since, so the prototype would hold {held + 1} folders"
			):
				api.restore_version(self.doc.slug, v1)

		self.assertNotIn("src/extra/one.vue", self.tree(), "nothing was written")

	def _first(self):
		self.ok(self.agent(self.owner, "write_files", files=[{"path": "src/extra.vue", "content": "<template>e</template>"}]))
		return self.ok(self.agent(self.owner, "commit", prompt="start"))


class TestDeleteAndDefault(ShareCase):
	def test_an_editor_deletes_their_own_and_undo_brings_it_back(self):
		self.add_variant()
		done = self.delete_as(self.ed, "@d2tshed/compact")
		self.assertNotIn(self.folder + "compact.vue", self.tree())
		self.assertEqual(done["label"], "Compact")
		self.assertEqual(versions.history(self.doc.name)[0]["author"], "d2tshed")
		self.undo_delete_as(self.ed, "@d2tshed/compact", done["sequence"])
		self.assertEqual(self.tree()[self.folder + "compact.vue"], COMPACT)

	def undo_delete_with(self, values):
		"""Delete Compact, set `values` on its version, undo, and return the undo's prompt."""
		self.add_variant()
		done = self.delete_as(self.ed, "@d2tshed/compact")
		row = frappe.db.get_value(versions.VERSION, {"prototype": self.doc.name, "sequence": done["sequence"]})
		frappe.db.set_value(versions.VERSION, row, values)
		self.undo_delete_as(self.ed, "@d2tshed/compact", done["sequence"])
		self.assertEqual(self.tree()[self.folder + "compact.vue"], COMPACT)
		return versions.history(self.doc.name)[0]["prompt"]

	def test_undo_delete_reads_the_action_not_the_wording(self):
		self.assertEqual(self.undo_delete_with({"prompt": "Compact is gone"}), "Undid deleting the variant “Compact”")

	def test_undo_delete_of_a_version_saved_before_the_action_field(self):
		prompt = self.undo_delete_with({"action": None, "action_label": None})
		self.assertEqual(prompt, "Undid deleting the variant “Compact”")

	def test_an_editor_cannot_delete_the_owners_or_another_editors(self):
		self.add_variant()
		with set_user(self.owner):
			api.invite_editor(self.doc.slug, "d2tshoth")
		other = "src/variants/@d2tshoth/theirs.vue"
		prototype_files.write_files(self.doc.name, [{"path": other, "content": COMPACT}])
		with self.assertRaises((frappe.PermissionError, frappe.DoesNotExistError)):
			self.delete_as(self.other, "@d2tshed/compact")

		with self.assertRaises((frappe.PermissionError, frappe.ValidationError)):
			self.delete_as(self.ed, "../../pages/Home")

		with self.assertRaises((frappe.PermissionError, frappe.ValidationError)):
			self.delete_as(self.ed, "adopted/anything")

		self.assertIn(self.folder + "compact.vue", self.tree())
		self.assertIn("src/pages/Home.vue", self.tree())

	def test_the_owner_deletes_any_and_an_editor_cannot_undo_it(self):
		self.add_variant()
		done = self.delete_as(self.owner, "@d2tshed/compact")
		self.assertIsNone(versions.history(self.doc.name)[0]["author"])
		with self.assertRaises(frappe.PermissionError):
			self.undo_delete_as(self.ed, "@d2tshed/compact", done["sequence"])

		self.undo_delete_as(self.owner, "@d2tshed/compact", done["sequence"])
		self.assertIn(self.folder + "compact.vue", self.tree())

	def test_undo_is_refused_when_the_file_came_back_changed(self):
		self.add_variant()
		done = self.delete_as(self.ed, "@d2tshed/compact")
		self.ok(self.agent(self.ed, "write_files", files=[{"path": self.folder + "compact.vue", "content": "<template>again</template>"}]))
		with self.assertRaises(frappe.ValidationError):
			self.undo_delete_as(self.ed, "@d2tshed/compact", done["sequence"])

	def test_undo_of_a_delete_holds_the_editor_folder_cap(self):
		with patch.object(sharing, "MAX_EDITOR_FILES", 1):
			self.add_variant()
			done = self.delete_as(self.ed, "@d2tshed/compact")
			self.ok(self.agent(self.ed, "write_files", files=[{"path": self.folder + "other.vue", "content": COMPACT}]))
			with self.assertRaisesRegex(frappe.ValidationError, "Your folder holds at most 1 files"):
				self.undo_delete_as(self.ed, "@d2tshed/compact", done["sequence"])

		self.assertEqual([p for p in self.tree() if p.startswith(self.folder)], [self.folder + "other.vue"])

	def test_the_owners_undo_names_the_editor_whose_folder_is_full(self):
		with patch.object(sharing, "MAX_EDITOR_FILES", 1):
			self.add_variant()
			done = self.delete_as(self.owner, "@d2tshed/compact")
			self.ok(self.agent(self.ed, "write_files", files=[{"path": self.folder + "other.vue", "content": COMPACT}]))
			with self.assertRaisesRegex(frappe.ValidationError, "d2tshed's folder past its 1 files"):
				self.undo_delete_as(self.owner, "@d2tshed/compact", done["sequence"])

	def test_an_undo_that_swaps_one_file_for_another_fits_a_full_folder(self):
		with patch.object(sharing, "MAX_EDITOR_FILES", 1):
			self.add_variant()
			versions._check_editor_folders(
				self.doc.name, {self.folder + "other.vue": COMPACT}, [self.folder + "compact.vue"]
			)
			with self.assertRaises(frappe.ValidationError):
				versions._check_editor_folders(self.doc.name, {self.folder + "other.vue": COMPACT}, [])

	def tile_thread(self, option="@d2tshed/compact"):
		"""The editor's thread on the canvas tile of `option`. Returns its id."""
		anchor = {
			"route": "/",
			"viewport": "1440x900",
			"offset": {"x": 0.5, "y": 0.5},
			"tile": {"kind": "set", "page": "Home", "group": "KPI strip", "groupKey": "src/pages/Home.vue::KPI strip", "option": option},
		}
		with set_user(self.ed):
			return viewer_api.comment_add(self.doc.name, anchor=json.dumps(anchor), text="Tighter?")["id"]

	def tile_option(self, thread):
		return json.loads(frappe.db.get_value("Sketch Comment", thread, "anchor"))["tile"]["option"]

	def test_threads_on_an_editors_variant_follow_it_when_it_is_made_default_and_back_on_undo(self):
		self.add_variant()
		thread = self.tile_thread()
		with set_user(self.owner):
			done = api.set_variant_default(self.doc.slug, "src/pages/Home.vue", "KPI strip", "@d2tshed/compact")
			self.assertEqual(self.tile_option(thread), "adopted/compact")
			api.undo_variant_default(self.doc.slug, "src/pages/Home.vue", done["sequence"], "KPI strip", "adopted/compact")

		self.assertEqual(self.tile_option(thread), "@d2tshed/compact")

	def test_an_undo_moves_threads_back_to_the_editor_whose_variant_was_adopted(self):
		"""Two editors' files share a name: the adopted one's author picks which option the threads go back to."""
		self.add_variant()
		with set_user(self.owner):
			api.invite_editor(self.doc.slug, "d2tshoth")
		prototype_files.write_files(self.doc.name, [{"path": "src/variants/@d2tshoth/compact.vue", "content": COMPACT}])
		versions.note(self.doc.name, "src/variants/@d2tshoth/compact.vue", versions.ADDED, "d2tshoth")
		versions.commit(self.doc, "theirs", by="d2tshoth")
		thread = self.tile_thread("@d2tshoth/compact")
		with set_user(self.owner):
			done = api.keep_variant(self.doc.slug, "src/pages/Home.vue", "KPI strip", "@d2tshoth/compact")
			self.assertEqual(self.tile_option(thread), "adopted/compact")
			api.undo_keep_variant(self.doc.slug, "src/pages/Home.vue", done["sequence"], "KPI strip", "@d2tshoth/compact")

		self.assertEqual(self.tile_option(thread), "@d2tshoth/compact")

	def test_a_restore_to_before_the_adopt_moves_the_threads_back_to_the_editors_variant(self):
		self.add_variant()
		thread = self.tile_thread()
		before = versions.history(self.doc.name)[0]["sequence"]
		with set_user(self.owner):
			done = api.set_variant_default(self.doc.slug, "src/pages/Home.vue", "KPI strip", "@d2tshed/compact")
			self.assertEqual(
				editor_variants.read_registry(self.doc.name)["src/variants/adopted/compact.vue"]["from"],
				"src/variants/@d2tshed/compact.vue",
			)
			api.restore_version(self.doc.slug, before)
			self.assertEqual(self.tile_option(thread), "@d2tshed/compact")

			# Forward again: the editor's file stays (a restore never deletes an editor's work),
			# so its tile is still there and the threads stay on it.
			api.restore_version(self.doc.slug, done["sequence"])
		self.assertTrue(frappe.db.exists("Sketch Comment", thread))
		self.assertEqual(self.tile_option(thread), "@d2tshed/compact")

	def test_threads_follow_an_adopted_variant_both_ways_between_trees(self):
		"""`follow` itself: a tree that swaps the editor's file for the adopted one moves threads forward, and back."""
		self.add_variant()
		thread = self.tile_thread()
		editor_path, adopted_path = self.folder + "compact.vue", "src/variants/adopted/compact.vue"
		entry = {"author": "d2tshed", "default": True, "at": frappe.utils.now()}
		blobs = {
			"with-from": json.dumps({adopted_path: {**entry, "from": editor_path}}).encode(),
			"without-from": json.dumps({adopted_path: entry}).encode(),
		}
		with_editor = {editor_path: "a"}
		with_adopted = {adopted_path: "b", sharing.ADOPTED_FILE: "with-from"}
		with patch.object(editor_variants.snapshots, "read_blob", side_effect=lambda _name, sha: blobs[sha]):
			editor_variants.follow(self.doc.name, with_editor, with_adopted)
			self.assertEqual(self.tile_option(thread), "adopted/compact")
			editor_variants.follow(self.doc.name, with_adopted, with_editor)
			self.assertEqual(self.tile_option(thread), "@d2tshed/compact")

			# An adoption recorded before `from` existed never moved its threads, so nothing moves.
			editor_variants.follow(self.doc.name, with_editor, {**with_adopted, sharing.ADOPTED_FILE: "without-from"})
			self.assertEqual(self.tile_option(thread), "@d2tshed/compact")

	def test_make_default_copies_the_variant_into_the_owners_files_and_keeps_the_author(self):
		self.add_variant()
		with set_user(self.owner):
			done = api.set_variant_default(self.doc.slug, "src/pages/Home.vue", "KPI strip", "@d2tshed/compact")

		tree = self.tree()
		self.assertNotIn(self.folder + "compact.vue", tree)
		self.assertEqual(tree["src/variants/adopted/compact.vue"], COMPACT)
		registry = json.loads(tree["src/variants/adopted.json"])
		self.assertEqual(list(registry), ["src/variants/adopted/compact.vue"])
		# `at` is when the owner adopted it: the editor's card says so until they next open the prototype.
		self.assertEqual({k: v for k, v in registry["src/variants/adopted/compact.vue"].items() if k != "at"}, {"author": "d2tshed", "default": True, "from": "src/variants/@d2tshed/compact.vue"})
		self.assertTrue(registry["src/variants/adopted/compact.vue"]["at"])
		self.assertEqual(done["option"], "adopted/compact")
		self.assertEqual(tree["src/pages/Home.vue"], HOME, "the page's source is not rewritten")
		self.assertEqual(versions.history(self.doc.name)[0]["prompt"], "Made “Compact” the default for KPI strip")
		page = self.page_data_for(self.owner)
		self.assertEqual(page["authors"]["d2tshed"]["name"], "Sketch Test shed")

		with set_user(self.owner):
			api.undo_variant_default(self.doc.slug, "src/pages/Home.vue", done["sequence"], "KPI strip", "wide")

		tree = self.tree()
		self.assertEqual(tree[self.folder + "compact.vue"], COMPACT)
		self.assertNotIn("src/variants/adopted/compact.vue", tree)
		self.assertNotIn("src/variants/adopted.json", tree)

	def test_the_owners_own_option_takes_the_lead_back_from_an_adopted_one(self):
		self.add_variant()
		with set_user(self.owner):
			api.set_variant_default(self.doc.slug, "src/pages/Home.vue", "KPI strip", "@d2tshed/compact")
			api.set_variant_default(self.doc.slug, "src/pages/Home.vue", "KPI strip", "wide")

		registry = json.loads(self.tree()["src/variants/adopted.json"])
		self.assertFalse(registry["src/variants/adopted/compact.vue"]["default"])
		# The owner's pick is recorded on the tag, even for the first slot: no slot moves.
		self.assertEqual(self.tree()["src/pages/Home.vue"], HOME.replace('name="KPI strip"', 'name="KPI strip" default="wide"'))

	def test_an_adopted_option_leads_again_and_that_undoes(self):
		self.add_variant()
		with set_user(self.owner):
			api.set_variant_default(self.doc.slug, "src/pages/Home.vue", "KPI strip", "@d2tshed/compact")
			api.set_variant_default(self.doc.slug, "src/pages/Home.vue", "KPI strip", "wide")
			done = api.set_variant_default(self.doc.slug, "src/pages/Home.vue", "KPI strip", "adopted/compact")

		registry = json.loads(self.tree()["src/variants/adopted.json"])
		self.assertTrue(registry["src/variants/adopted/compact.vue"]["default"])
		# Stored on the version, not read back from the prompt's wording.
		row = {"prototype": self.doc.name, "sequence": done["sequence"]}
		stored = frappe.db.get_value(versions.VERSION, row, ["action", "action_label"])
		self.assertEqual(tuple(stored), (versions.MADE_DEFAULT, "Compact"))

		with set_user(self.owner):
			api.undo_variant_default(
				self.doc.slug, "src/pages/Home.vue", done["sequence"], "KPI strip", "adopted/compact"
			)

		registry = json.loads(self.tree()["src/variants/adopted.json"])
		self.assertFalse(registry["src/variants/adopted/compact.vue"]["default"])
		self.assertEqual(
			versions.history(self.doc.name)[0]["prompt"], "Undid making “Compact” the default for KPI strip"
		)

	def test_make_default_on_a_component_variant_and_back_to_the_original(self):
		self.add_variant(WRAP, "dense.vue")
		with set_user(self.owner):
			api.set_variant_default(self.doc.slug, "src/components/KpiStrip.vue", "Kpi strip", "@d2tshed/dense")
			registry = json.loads(self.tree()["src/variants/adopted.json"])
			self.assertTrue(registry["src/variants/adopted/dense.vue"]["default"])
			api.set_variant_default(self.doc.slug, "src/components/KpiStrip.vue", "Kpi strip", "original")

		registry = json.loads(self.tree()["src/variants/adopted.json"])
		self.assertFalse(registry["src/variants/adopted/dense.vue"]["default"])

	def test_a_variant_cannot_be_made_default_of_a_set_it_does_not_target(self):
		self.add_variant()
		with set_user(self.owner), self.assertRaises(frappe.ValidationError):
			api.set_variant_default(self.doc.slug, "src/pages/Home.vue", "Another set", "@d2tshed/compact")

		self.assertIn(self.folder + "compact.vue", self.tree())

	def test_the_option_value_is_a_name_never_a_place(self):
		for bad in ("../../App", "@d2tshed/../../App", "src/App", "/etc/passwd", "@d2tshed", ""):
			with self.subTest(bad=bad):
				self.assertFalse(editor_variants.is_extra(bad))


class TestKeepOnly(ShareCase):
	def keep_as_page(self, option, name="KPI strip", file="src/pages/Home.vue", user=None):
		"""The shell's Keep only this: the owner's own call, by slug, with the session."""
		with set_user(user or self.owner):
			return api.keep_variant(self.doc.slug, file, name, option)

	def undo_keep_as_page(self, file, sequence, name, option, user=None):
		with set_user(user or self.owner):
			return api.undo_keep_variant(self.doc.slug, file, sequence, name, option)

	def test_a_restore_brings_back_an_editors_option_that_keep_only_this_deleted(self):
		self.add_variant()
		v_with = versions.history(self.doc.name)[0]["sequence"]
		self.keep_as_page("tall")
		self.assertNotIn(self.folder + "compact.vue", self.tree(), "Keep only this removed the editor's option")
		with set_user(self.owner):
			done = api.restore_version(self.doc.slug, v_with)

		self.assertEqual(self.tree()[self.folder + "compact.vue"], COMPACT, "the owner's restore wrote in the editor's folder")
		self.assertEqual(done["kept_editor_files"], 0)

	def test_keep_only_cuts_the_other_slots_and_every_editor_variant(self):
		self.add_variant()
		with set_user(self.owner):
			api.set_variant_default(self.doc.slug, "src/pages/Home.vue", "KPI strip", "@d2tshed/compact")

		self.ok(self.agent(self.ed, "write_files", files=[{"path": self.folder + "again.vue", "content": COMPACT}]))
		done = self.keep_as_page("tall")
		tree = self.tree()
		self.assertEqual(done["label"], "Tall")
		self.assertIn("<template #tall><p>Tall</p></template>", tree["src/pages/Home.vue"])
		self.assertNotIn("#wide", tree["src/pages/Home.vue"])
		self.assertIn("<Variants name=\"KPI strip\">\n    <template #tall>", tree["src/pages/Home.vue"])
		self.assertEqual([p for p in tree if p.startswith("src/variants/")], [])
		self.assertEqual(versions.history(self.doc.name)[0]["prompt"], "Kept \u201cTall\u201d as the only option of KPI strip")

	def test_keep_only_a_wrapped_component_removes_its_variants_and_leaves_the_file(self):
		self.add_variant(WRAP, "dense.vue")
		done = self.keep_as_page("original", name="Kpi strip", file="src/components/KpiStrip.vue")
		self.assertEqual(done["label"], "Original")
		self.assertEqual(self.tree()["src/components/KpiStrip.vue"], FILES["src/components/KpiStrip.vue"])
		self.assertNotIn(self.folder + "dense.vue", self.tree())

	def test_only_the_owner_keeps_only_this(self):
		self.add_variant()
		before = self.tree()
		for user in (self.ed, self.reader, "Guest"):
			with self.subTest(user=user):
				with self.assertRaises(frappe.DoesNotExistError):
					self.keep_as_page("tall", user=user)
				with self.assertRaises(frappe.DoesNotExistError):
					self.keep_slug_as("d2tshown/d2t-share", user)

		# The shell's session API has no Keep only this door: it is the owner's, by slug.
		self.assertFalse(hasattr(viewer_api, "keep_variant"))
		self.assertEqual(self.tree(), before)

	def keep_slug_as(self, slug, user):
		with set_user(user):
			return api.keep_variant(slug, "src/pages/Home.vue", "KPI strip", "tall")

	def test_keep_only_refuses_an_option_the_set_does_not_have_and_a_set_with_one(self):
		self.add_variant()
		with self.assertRaises(frappe.ValidationError):
			self.keep_as_page("missing")

		with self.assertRaises(frappe.ValidationError):
			self.keep_as_page("@d2tshed/gone")

		with self.assertRaises(frappe.ValidationError):
			self.keep_as_page("adopted/gone")

		self.keep_as_page("wide")
		with self.assertRaises(frappe.ValidationError):
			self.keep_as_page("wide")

	def test_keep_only_says_how_many_options_went(self):
		self.add_variant()
		done = self.keep_as_page("tall")
		self.assertEqual(done["removed"], 2, "wide and the editor's Compact")

	def test_keep_only_on_an_editors_option_adopts_it_then_keeps_it(self):
		self.add_variant()
		done = self.keep_as_page("@d2tshed/compact")
		tree = self.tree()
		self.assertEqual(done["label"], "Compact")
		self.assertEqual(done["option"], "adopted/compact")
		self.assertEqual(done["removed"], 2, "wide and tall")
		self.assertEqual(tree["src/variants/adopted/compact.vue"], COMPACT)
		entry = json.loads(tree["src/variants/adopted.json"])["src/variants/adopted/compact.vue"]
		self.assertEqual((entry["author"], entry["default"]), ("d2tshed", True))
		self.assertTrue(entry["at"], "when it was adopted")
		self.assertEqual([p for p in tree if p.startswith(self.folder)], [])
		# One version holds the adoption and the cut: the history has no half step.
		history = versions.history(self.doc.name)
		self.assertEqual(history[0]["prompt"], "Kept \u201cCompact\u201d as the only option of KPI strip")
		self.assertNotIn("Made", history[1]["prompt"])

	def test_a_set_left_with_one_option_keeps_its_wrapper_and_editors_can_add_again(self):
		self.add_variant()
		self.keep_as_page("@d2tshed/compact")
		home = self.tree()["src/pages/Home.vue"]
		self.assertIn('<Variants name="KPI strip">', home)
		self.assertNotIn("<template #", home, "no slot of the owner's is left")

		self.ok(self.agent(self.ed, "write_files", files=[{"path": self.folder + "second.vue", "content": COMPACT}]))
		found = editor_variants.targeting(self.doc.name, "src/pages/Home.vue", "KPI strip")
		self.assertEqual(sorted(found), [self.folder + "second.vue", "src/variants/adopted/compact.vue"])

	def test_keep_only_on_an_adopted_option_removes_the_rest(self):
		self.add_variant()
		with set_user(self.owner):
			api.set_variant_default(self.doc.slug, "src/pages/Home.vue", "KPI strip", "@d2tshed/compact")

		self.ok(self.agent(self.ed, "write_files", files=[{"path": self.folder + "again.vue", "content": COMPACT}]))
		done = self.keep_as_page("adopted/compact")
		tree = self.tree()
		self.assertEqual(done["removed"], 3, "wide, tall and the editor's second")
		self.assertEqual(done["label"], "Compact")
		self.assertEqual([p for p in tree if p.startswith("src/variants/")], ["src/variants/adopted.json", "src/variants/adopted/compact.vue"])
		self.assertNotIn("<template #", tree["src/pages/Home.vue"])

	def test_keep_only_on_an_editors_option_of_a_wrapped_component_replaces_the_component(self):
		self.add_variant(WRAP, "dense.vue")
		self.ok(self.agent(self.ed, "write_files", files=[{"path": self.folder + "more.vue", "content": WRAP}]))
		done = self.keep_as_page("@d2tshed/dense", name="Kpi strip", file="src/components/KpiStrip.vue")
		tree = self.tree()
		self.assertEqual(done["removed"], 2, "the component's own version and the other variant")
		self.assertEqual(done["label"], "Dense")
		self.assertEqual(done["option"], "original")
		self.assertTrue(done["replaced"], "no set is left, so the toast names the component")
		self.assertEqual(tree["src/components/KpiStrip.vue"], "<template><p>Dense</p></template>\n")
		self.assertEqual([p for p in tree if p.startswith("src/variants/")], [], "no variant, no registry, so no set")
		self.assertEqual(versions.history(self.doc.name)[0]["prompt"], "Kept \u201cDense\u201d as the only option of Kpi strip")

	def test_keeping_a_wrapped_components_option_leaves_one_other_to_report_when_it_was_alone(self):
		self.add_variant(WRAP, "dense.vue")
		done = self.keep_as_page("@d2tshed/dense", name="Kpi strip", file="src/components/KpiStrip.vue")
		self.assertEqual(done["removed"], 1, "the owner's original")

	def test_a_replacement_that_reads_as_the_component_still_removes_the_variant(self):
		self.add_variant('<variant component="src/components/KpiStrip.vue" name="Dense" />\n' + FILES["src/components/KpiStrip.vue"], "same.vue")
		done = self.keep_as_page("@d2tshed/same", name="Kpi strip", file="src/components/KpiStrip.vue")
		tree = self.tree()
		self.assertEqual(done["removed"], 1)
		self.assertEqual(tree["src/components/KpiStrip.vue"], FILES["src/components/KpiStrip.vue"])
		self.assertEqual([p for p in tree if p.startswith("src/variants/")], [])

	def test_the_replacement_keeps_its_relative_imports_pointing_at_the_same_files(self):
		wrap = (
			'<variant component="src/components/KpiStrip.vue" name="Dense" />\n'
			'<script setup>\nimport Tile from "../../components/Tile.vue"\nimport { x } from \'./local.ts\'\n'
			'import Alias from "@/components/Alias.vue"\n</script>\n<template><Tile /></template>\n'
		)
		self.add_variant(wrap, "dense.vue")
		self.keep_as_page("@d2tshed/dense", name="Kpi strip", file="src/components/KpiStrip.vue")
		component = self.tree()["src/components/KpiStrip.vue"]
		self.assertNotIn("<variant", component)
		self.assertIn('import Tile from "./Tile.vue"', component)
		self.assertIn("import { x } from '../variants/@d2tshed/local.ts'", component)
		self.assertIn('import Alias from "@/components/Alias.vue"', component)

	def test_keep_only_on_an_adopted_option_of_a_wrapped_component_replaces_it_too(self):
		self.add_variant(WRAP, "dense.vue")
		with set_user(self.owner):
			api.set_variant_default(self.doc.slug, "src/components/KpiStrip.vue", "Kpi strip", "@d2tshed/dense")

		done = self.keep_as_page("adopted/dense", name="Kpi strip", file="src/components/KpiStrip.vue")
		tree = self.tree()
		self.assertEqual(done["removed"], 1)
		self.assertEqual(tree["src/components/KpiStrip.vue"], "<template><p>Dense</p></template>\n")
		self.assertEqual([p for p in tree if p.startswith("src/variants/")], [])

	def test_undo_after_replacing_a_wrapped_component_restores_every_file_exactly(self):
		self.add_variant(WRAP, "dense.vue")
		self.ok(self.agent(self.ed, "write_files", files=[{"path": self.folder + "more.vue", "content": WRAP}]))
		self.ok(self.agent(self.ed, "commit", prompt="Add another"))
		before = self.tree()
		done = self.keep_as_page("@d2tshed/dense", name="Kpi strip", file="src/components/KpiStrip.vue")
		self.assertNotEqual(self.tree(), before)
		self.undo_keep_as_page("src/components/KpiStrip.vue", done["sequence"], "Kpi strip", done["option"])

		self.assertEqual(self.tree(), before)
		self.assertEqual(versions.history(self.doc.name)[0]["prompt"], "Undid keeping only \u201cDense\u201d in Kpi strip")

	def test_keep_only_on_another_sets_variant_is_refused(self):
		self.add_variant()
		before = self.tree()
		with self.assertRaises(frappe.ValidationError):
			self.keep_as_page("@d2tshed/compact", name="Another set")

		self.assertEqual(self.tree(), before)

	def test_undo_restores_the_slots_and_the_editors_variants_exactly(self):
		self.add_variant()
		with set_user(self.owner):
			api.set_variant_default(self.doc.slug, "src/pages/Home.vue", "KPI strip", "@d2tshed/compact")

		self.ok(self.agent(self.ed, "write_files", files=[{"path": self.folder + "second.vue", "content": COMPACT}]))
		self.ok(self.agent(self.ed, "commit", prompt="Add another"))
		before = self.tree()
		done = self.keep_as_page("tall")
		self.assertNotEqual(self.tree(), before)
		self.undo_keep_as_page("src/pages/Home.vue", done["sequence"], "KPI strip", "tall")

		self.assertEqual(self.tree(), before)
		self.assertEqual(versions.history(self.doc.name)[0]["prompt"], "Undid keeping only \u201cTall\u201d in KPI strip")

	def test_undo_after_keeping_an_editors_option_restores_every_file_exactly(self):
		self.add_variant()
		self.ok(self.agent(self.ed, "write_files", files=[{"path": self.folder + "second.vue", "content": COMPACT}]))
		self.ok(self.agent(self.ed, "commit", prompt="Add another"))
		before = self.tree()
		done = self.keep_as_page("@d2tshed/compact")
		self.assertNotEqual(self.tree(), before)
		self.undo_keep_as_page("src/pages/Home.vue", done["sequence"], "KPI strip", done["option"])

		self.assertEqual(self.tree(), before)
		self.assertEqual(versions.history(self.doc.name)[0]["prompt"], "Undid keeping only \u201cCompact\u201d in KPI strip")

	def test_undo_keep_brings_back_an_option_the_editor_had_not_committed(self):
		"""The editor's pending file goes in a version of theirs first, so the owner's version records its delete."""
		self.add_variant(commit=False)
		before = self.tree()
		done = self.keep_as_page("tall")
		self.assertNotIn(self.folder + "compact.vue", self.tree())
		self.assertEqual(versions.pending(self.doc.name, "d2tshed"), [])
		self.assertEqual(versions.history(self.doc.name)[1]["author"], "d2tshed")
		with set_user(self.owner):
			variant_default.undo_keep(self.doc, "src/pages/Home.vue", done["sequence"], "KPI strip", "tall")

		self.assertEqual(self.tree(), before)

	def test_undo_delete_brings_back_an_editors_uncommitted_change(self):
		self.add_variant()
		self.ok(self.agent(self.ed, "edit_file", path=self.folder + "compact.vue", old_string="Compact</p>", new_string="Newer</p>"))
		changed = self.tree()[self.folder + "compact.vue"]
		done = self.delete_as(self.owner, "@d2tshed/compact")
		self.undo_delete_as(self.owner, "@d2tshed/compact", done["sequence"])
		self.assertEqual(self.tree()[self.folder + "compact.vue"], changed)

	def test_undo_is_refused_when_the_page_changed_since_and_to_anyone_but_the_owner(self):
		self.add_variant()
		done = self.keep_as_page("tall")
		args = ("src/pages/Home.vue", done["sequence"], "KPI strip", "tall")
		for user in (self.ed, self.reader):
			with self.subTest(user=user), self.assertRaises(frappe.DoesNotExistError):
				self.undo_keep_as_page(*args, user=user)

		prototype_files.write_files(self.doc.name, [{"path": "src/pages/Home.vue", "content": HOME.replace("Tall", "Taller")}])
		with self.assertRaises(frappe.ValidationError):
			self.undo_keep_as_page(*args)

		self.assertNotIn(self.folder + "compact.vue", self.tree())

	def test_undo_keep_refuses_a_version_that_kept_nothing(self):
		self.add_variant()
		done = self.delete_as(self.owner, "@d2tshed/compact")
		with self.assertRaises(frappe.ValidationError):
			self.undo_keep_as_page("src/pages/Home.vue", done["sequence"], "KPI strip", "wide")


class TestFork(ShareCase):
	def test_a_fork_does_not_carry_what_other_people_added(self):
		self.add_variant()
		with set_user(self.owner):
			api.set_public(self.doc.slug, True)

		with set_user(self.reader):
			forked = api.fork_prototype("d2tshown", self.doc.slug)

		self.addCleanup(utils.drop_prototype, frappe.db.get_value("Sketch Prototype", {"owner": self.reader, "slug": forked["slug"]}))
		name = frappe.db.get_value("Sketch Prototype", {"owner": self.reader, "slug": forked["slug"]})
		paths = set(prototype_files.read_tree(name))
		self.assertIn("src/pages/Home.vue", paths)
		self.assertFalse([p for p in paths if sharing.is_editor_path(p)])
