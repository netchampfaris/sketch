# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Where a person's variant folder goes when the person does (`sketch.variant_folders`).

The rules this file holds:

- A deleted person's variants in someone else's Prototype move to a `-deleted-<n>` folder
  of that Prototype, as one version, and stay suggestions by "Deleted user" the owner can
  make the default or delete. Their old folder is gone.
- What points at a moved variant follows it: threads, the "new" mark, who has seen it,
  branch links, its place in its set. Files under `assets/` move with it.
- A variant the owner adopted from them does not move.
- A later account with the username starts clean: its own variants are its own, and it
  cannot write or delete the old ones.
- A restore or an undo of a version from before the delete never puts a file back under
  the username. A restore puts it back where the move put it.
- A merge moves the folder to the person merged into.
- People deleted before this have their left-behind files moved by a patch.
"""

import json
import os
from unittest import mock

import frappe
from frappe.tests import IntegrationTestCase, set_user

from sketch import (
	badges,
	editor_variants,
	prototype_files,
	sharing,
	variant_folders,
	variant_order,
	versions,
	viewer_api,
)
from sketch.patches.v1_0 import move_deleted_peoples_variants
from sketch.tests import utils
from sketch.viewer import SketchViewerRenderer

HOST = (
	"<script setup>\nimport { Variants } from 'sketch:variants'\n</script>\n\n"
	'<template>\n  <Variants name="KPI strip">\n    <template #totals><p>Totals</p></template>\n'
	"  </Variants>\n</template>\n"
)
GONE = "src/variants/@-deleted-1/"


def variant(name: str, extra: str = "", body: str = "") -> str:
	return f'<variant set="KPI strip" name="{name}"{extra} />\n<template><p>{name}</p></template>\n{body}'


def seat(doc, user: str) -> None:
	frappe.get_doc({"doctype": "Sketch Prototype Editor", "prototype": doc.name, "user": user}).insert(
		ignore_permissions=True
	)


def add(doc, username: str, files: dict, prompt: str = "a variant"):
	"""Files their agent writes in their folder ({name under it: content}), committed as theirs."""
	written = {f"{sharing.folder(username)}{rel}": content for rel, content in files.items()}
	paths = list(written)
	prototype_files.write_files(doc.name, [{"path": p, "content": c} for p, c in written.items()])
	versions.note_write(doc.name, paths, set(), username)
	return versions.commit(doc, prompt, by=username)


def tree(doc) -> dict:
	return prototype_files.read_tree(doc.name)


def latest(doc):
	return frappe.get_all(
		versions.VERSION,
		filters={"prototype": doc.name},
		fields=["sequence", "prompt", "author", "changes"],
		order_by="sequence desc",
		limit=1,
	)[0]


def count(doc) -> int:
	return frappe.db.count(versions.VERSION, {"prototype": doc.name})


class FolderCase(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		self.host = utils.make_user("vfhost", "d2tvfhost")
		self.addCleanup(utils.drop_user, self.host)
		self.gone = utils.make_user("vfgone", "d2tvfgone")
		self.addCleanup(utils.drop_user, self.gone)
		self.doc = utils.make_prototype(self.host, "d2t-vf-host", files={"src/App.vue": HOST}, is_public=True)
		seat(self.doc, self.gone)

	def delete(self, user: str | None = None) -> None:
		frappe.delete_doc("User", user or self.gone, ignore_permissions=True)

	def frame(self) -> dict:
		renderer = SketchViewerRenderer(path=f"u/d2tvfhost/{self.doc.slug}")
		self.assertTrue(renderer.can_render())
		with set_user(self.host):
			return renderer.frame_payload()


class TestDeletedPersonsFolder(FolderCase):
	def test_a_person_with_no_folder_changes_no_prototype(self):
		before = (count(self.doc), tree(self.doc))
		self.delete()
		self.assertEqual((count(self.doc), tree(self.doc)), before)

	def test_their_variants_move_and_stay_suggestions_by_deleted_user(self):
		add(self.doc, "d2tvfgone", {"compact.vue": variant("Compact"), "roomy.vue": variant("Roomy")})
		before = count(self.doc)

		self.delete()

		files = tree(self.doc)
		self.assertEqual(files[GONE + "compact.vue"], variant("Compact"))
		self.assertEqual(files[GONE + "roomy.vue"], variant("Roomy"))
		self.assertFalse([p for p in files if p.startswith("src/variants/@d2tvfgone/")])
		self.assertFalse(
			os.path.exists(
				os.path.join(prototype_files.prototype_dir(self.doc.name), "src/variants/@d2tvfgone")
			)
		)
		self.assertEqual(count(self.doc), before + 1)
		version = latest(self.doc)
		self.assertEqual(version.prompt, "Kept a deleted person's variants as suggestions")
		self.assertIsNone(version.author)

		frame = self.frame()
		self.assertEqual(frame["authors"]["-deleted-1"]["name"], "Deleted user")
		self.assertTrue(frame["authors"]["-deleted-1"]["deleted"])
		self.assertIn(GONE + "compact.vue", frame["files"])

	def test_the_owner_can_make_one_the_default_and_delete_another(self):
		add(self.doc, "d2tvfgone", {"compact.vue": variant("Compact"), "roomy.vue": variant("Roomy")})
		self.delete()

		with set_user(self.host):
			editor_variants.adopt(self.doc, "src/App.vue", "KPI strip", "@-deleted-1/compact")
			editor_variants.delete(self.doc, "d2tvfhost", True, "@-deleted-1/roomy")

		files = tree(self.doc)
		self.assertIn("src/variants/adopted/compact.vue", files)
		self.assertNotIn(GONE + "roomy.vue", files)
		registry = json.loads(files[sharing.ADOPTED_FILE])
		shown = sharing.credited(self.doc.name, files, registry)[1]
		self.assertEqual(shown["src/variants/adopted/compact.vue"]["author"], sharing.DELETED_AUTHOR)

	def test_assets_move_with_the_variant_that_imports_them(self):
		body = "<script setup>\nimport { chart } from './assets/chart.js'\n</script>\n"
		add(
			self.doc,
			"d2tvfgone",
			{"compact.vue": variant("Compact", body=body), "assets/chart.js": "export const chart = 1\n"},
		)
		self.delete()

		files = tree(self.doc)
		self.assertEqual(files[GONE + "assets/chart.js"], "export const chart = 1\n")
		self.assertIn("from './assets/chart.js'", files[GONE + "compact.vue"])

	def test_a_variant_the_owner_adopted_from_them_does_not_move(self):
		add(self.doc, "d2tvfgone", {"compact.vue": variant("Compact"), "roomy.vue": variant("Roomy")})
		with set_user(self.host):
			editor_variants.adopt(self.doc, "src/App.vue", "KPI strip", "@d2tvfgone/compact")
		registry = tree(self.doc)[sharing.ADOPTED_FILE]

		self.delete()

		files = tree(self.doc)
		self.assertEqual(files["src/variants/adopted/compact.vue"], variant("Compact"))
		self.assertEqual(files[sharing.ADOPTED_FILE], registry)
		self.assertEqual(sorted(p for p in files if p.startswith(GONE)), [GONE + "roomy.vue"])

	def test_threads_marks_order_and_branch_links_follow(self):
		add(self.doc, "d2tvfgone", {"compact.vue": variant("Compact")})
		add(self.doc, "d2tvfgone", {"roomy.vue": variant("Roomy", ' from="@d2tvfgone/compact"')})
		anchor = {
			"route": "/",
			"offset": {"x": 0.5, "y": 0.5},
			"tile": {
				"kind": "set",
				"group": "KPI strip",
				"groupKey": "src/App.vue::KPI strip",
				"option": "@d2tvfgone/compact",
			},
		}
		with set_user(self.host):
			thread = viewer_api.comment_add(self.doc.name, anchor=json.dumps(anchor), text="Tighter?")["id"]
		badges.record(self.doc.name, self.host, "Variant", "@d2tvfgone/compact", frappe.utils.now_datetime())
		places = variant_order.first_seen(self.doc.name)["extras"]

		self.delete()

		self.assertEqual(
			json.loads(frappe.db.get_value("Sketch Comment", thread, "anchor"))["tile"]["option"],
			"@-deleted-1/compact",
		)
		self.assertTrue(
			frappe.db.exists(badges.SEEN, {"prototype": self.doc.name, "item": "@-deleted-1/compact"})
		)
		self.assertEqual(
			frappe.db.count(badges.STAMP, {"prototype": self.doc.name, "path": ["like", GONE + "%"]}), 2
		)
		fresh = badges.new_variants(self.doc.name, badges.standing(self.doc.name, self.host), {})
		self.assertEqual({f["author"] for f in fresh}, {"-deleted-1"})
		now = variant_order.first_seen(self.doc.name)["extras"]
		self.assertEqual(now["@-deleted-1/compact"], places["@d2tvfgone/compact"])
		self.assertEqual(now["@-deleted-1/roomy"], places["@d2tvfgone/roomy"])
		self.assertNotIn("@d2tvfgone/compact", now)
		self.assertIn('from="@-deleted-1/compact"', tree(self.doc)[GONE + "roomy.vue"])

	def test_ten_and_more_prototypes_each_get_one_version(self):
		docs = [self.doc]
		for n in range(11):
			doc = utils.make_prototype(self.host, f"d2t-vf-more-{n}", files={"src/App.vue": HOST})
			seat(doc, self.gone)
			docs.append(doc)
		for doc in docs:
			add(doc, "d2tvfgone", {"compact.vue": variant("Compact")})
		before = {doc.name: count(doc) for doc in docs}

		self.delete()

		for doc in docs:
			self.assertIn(GONE + "compact.vue", tree(doc))
			self.assertEqual(count(doc), before[doc.name] + 1)

	def test_each_deleted_person_gets_a_folder_of_their_own(self):
		other = utils.make_user("vfother", "d2tvfother")
		self.addCleanup(utils.drop_user, other)
		seat(self.doc, other)
		add(self.doc, "d2tvfgone", {"compact.vue": variant("Compact")})
		add(self.doc, "d2tvfother", {"compact.vue": variant("Compact too")})

		self.delete()
		self.delete(other)

		files = tree(self.doc)
		self.assertEqual(files[GONE + "compact.vue"], variant("Compact"))
		self.assertEqual(files["src/variants/@-deleted-2/compact.vue"], variant("Compact too"))

	def test_a_folder_number_is_never_used_twice(self):
		other = utils.make_user("vfother", "d2tvfother")
		self.addCleanup(utils.drop_user, other)
		seat(self.doc, other)
		add(self.doc, "d2tvfgone", {"compact.vue": variant("Compact")})
		self.delete()
		with set_user(self.host):
			editor_variants.delete(self.doc, "d2tvfhost", True, "@-deleted-1/compact")
		add(self.doc, "d2tvfother", {"compact.vue": variant("Compact too")})

		self.delete(other)

		self.assertEqual(tree(self.doc)["src/variants/@-deleted-2/compact.vue"], variant("Compact too"))

	def test_a_failed_rename_puts_the_files_back(self):
		add(self.doc, "d2tvfgone", {"compact.vue": variant("Compact"), "roomy.vue": variant("Roomy")})
		before = tree(self.doc)
		rename = os.replace
		calls = []

		def fail_second(source, target):
			calls.append(source)
			if len(calls) == 2:
				raise OSError("disk full")
			return rename(source, target)

		with mock.patch("sketch.prototype_files.os.replace", side_effect=fail_second):
			with self.assertRaises(OSError):
				variant_folders.move_out("d2tvfgone")

		self.assertEqual(tree(self.doc), before)
		self.assertFalse(os.path.exists(os.path.join(prototype_files.prototype_dir(self.doc.name), GONE)))

	def test_a_rollback_after_the_move_puts_the_files_back(self):
		add(
			self.doc,
			"d2tvfgone",
			{"compact.vue": variant("Compact"), "assets/chart.js": "export const c = 1\n"},
		)
		before = tree(self.doc)
		held = variant_order.first_held(self.doc.name)

		variant_folders.move_out("d2tvfgone")
		self.assertIn(GONE + "compact.vue", tree(self.doc))
		self.assertNotIn("src/variants/@d2tvfgone/compact.vue", variant_order.first_held(self.doc.name))

		# Someone else's write after the move is not the move's to undo.
		prototype_files.write_files(
			self.doc.name, [{"path": "src/pages/Other.vue", "content": "<template/>\n"}]
		)
		before["src/pages/Other.vue"] = "<template/>\n"

		# What `frappe.db.rollback` runs: the transaction that made the move's version is gone.
		variant_folders._put_back_all()

		self.assertEqual(tree(self.doc), before)
		self.assertFalse(os.path.exists(os.path.join(prototype_files.prototype_dir(self.doc.name), GONE)))
		self.assertEqual(variant_order._read(self.doc.name)["files_at"], {p: t for p, t in held.items() if t})

	def test_a_failed_prototype_in_the_patch_keeps_its_files(self):
		add(self.doc, "d2tvfgone", {"compact.vue": variant("Compact")})
		with mock.patch("sketch.variant_folders.move_out"):
			self.delete()
		before = tree(self.doc)

		with mock.patch("sketch.variant_order.moved", side_effect=RuntimeError("no")):
			move_deleted_peoples_variants.execute()

		self.assertEqual(tree(self.doc), before)

	def test_the_move_keeps_the_prototypes_updated_time(self):
		add(self.doc, "d2tvfgone", {"compact.vue": variant("Compact")})
		root = prototype_files.prototype_dir(self.doc.name)
		for path, at in (
			("src/App.vue", 1_600_000_000),
			("src/variants/@d2tvfgone/compact.vue", 1_700_000_000),
		):
			os.utime(os.path.join(root, path), (at, at))
		prototype_files.sync_tree_modified(self.doc.name)
		before = frappe.db.get_value("Sketch Prototype", self.doc.name, "tree_modified")
		revision = prototype_files.revision(self.doc.name)

		self.delete()

		self.assertIn(GONE + "compact.vue", tree(self.doc))
		self.assertEqual(frappe.db.get_value("Sketch Prototype", self.doc.name, "tree_modified"), before)
		self.assertEqual(os.stat(os.path.join(root, "src/App.vue")).st_mtime_ns, 1_600_000_000 * 10**9)
		# An open Viewer still sees the change, and reloads.
		self.assertNotEqual(prototype_files.revision(self.doc.name), revision)

	def test_owner_deleting_their_own_account_takes_their_prototype(self):
		add(self.doc, "d2tvfgone", {"compact.vue": variant("Compact")})
		self.delete(self.host)
		self.assertFalse(frappe.db.exists("Sketch Prototype", self.doc.name))


class TestTheNextHolder(FolderCase):
	def take_the_name(self) -> str:
		self.delete()
		heir = utils.make_user("vfheir", "d2tvfgone")
		self.addCleanup(utils.drop_user, heir)
		seat(self.doc, heir)
		return heir

	def test_a_new_holder_starts_clean(self):
		add(self.doc, "d2tvfgone", {"compact.vue": variant("Compact")})
		heir = self.take_the_name()
		add(self.doc, "d2tvfgone", {"compact.vue": variant("Mine")}, "mine")

		files = tree(self.doc)
		self.assertEqual(files["src/variants/@d2tvfgone/compact.vue"], variant("Mine"))
		self.assertEqual(files[GONE + "compact.vue"], variant("Compact"))
		self.assertNotIn("d2tvfgone", sharing.stale(self.doc.name, {"d2tvfgone"}))
		self.assertIn("d2tvfgone", sharing.credited(self.doc.name, files, {})[0])
		with self.assertRaises(frappe.PermissionError):
			sharing.check_paths("d2tvfgone", [GONE + "compact.vue"])
		with set_user(heir), self.assertRaises(frappe.PermissionError):
			editor_variants.delete(self.doc, "d2tvfgone", False, "@-deleted-1/compact")

	def test_restoring_a_version_from_before_the_delete_puts_nothing_under_the_username(self):
		before = add(
			self.doc, "d2tvfgone", {"compact.vue": variant("Compact"), "roomy.vue": variant("Roomy")}
		)
		self.take_the_name()
		add(self.doc, "d2tvfgone", {"compact.vue": variant("Mine")}, "mine")
		with set_user(self.host):
			editor_variants.delete(self.doc, "d2tvfhost", True, "@-deleted-1/roomy")

		dry = versions.restore(self.doc, before.sequence, dry_run=True)
		versions.restore(self.doc, before.sequence)

		files = tree(self.doc)
		self.assertEqual(files["src/variants/@d2tvfgone/compact.vue"], variant("Mine"))
		self.assertEqual(
			sorted(p for p in files if p.startswith("src/variants/@d2tvfgone/")),
			["src/variants/@d2tvfgone/compact.vue"],
		)
		self.assertEqual(files[GONE + "compact.vue"], variant("Compact"))
		# The one the owner deleted since comes back where the move put it.
		self.assertEqual(files[GONE + "roomy.vue"], variant("Roomy"))
		self.assertEqual(
			sorted(c["path"] for c in dry["changes"] if c["path"].startswith("src/variants/")),
			[GONE + "roomy.vue"],
		)
		self.assertFalse([p for p in files if p.startswith("src/variants/@-deleted-2/")])

	def test_a_variant_changed_since_comes_back_in_place(self):
		before = add(self.doc, "d2tvfgone", {"compact.vue": variant("Compact")})
		add(self.doc, "d2tvfgone", {"compact.vue": variant("Compact, later")}, "later")
		self.take_the_name()

		dry = versions.restore(self.doc, before.sequence, dry_run=True)
		versions.restore(self.doc, before.sequence)

		files = tree(self.doc)
		self.assertEqual(files[GONE + "compact.vue"], variant("Compact"))
		self.assertEqual([p for p in files if p.startswith("src/variants/@")], [GONE + "compact.vue"])
		# The file it writes into is not one it left alone.
		self.assertEqual(dry["kept_editor_files"], 0)

	def test_a_new_holder_starts_clean_when_the_old_folder_was_adopted_or_dismissed(self):
		add(self.doc, "d2tvfgone", {"compact.vue": variant("Compact"), "roomy.vue": variant("Roomy")})
		with set_user(self.host):
			editor_variants.delete(self.doc, "d2tvfhost", True, "@d2tvfgone/compact")
			editor_variants.delete(self.doc, "d2tvfhost", True, "@d2tvfgone/roomy")
		self.take_the_name()
		add(self.doc, "d2tvfgone", {"fresh.vue": variant("Fresh")}, "mine")

		self.assertNotIn("d2tvfgone", sharing.stale(self.doc.name, {"d2tvfgone"}))
		self.assertIn("d2tvfgone", sharing.credited(self.doc.name, tree(self.doc), {})[0])
		extras = variant_order.first_seen(self.doc.name)["extras"]
		self.assertNotIn("@d2tvfgone/roomy", extras)
		self.assertFalse(
			frappe.get_all(badges.STAMP, filters={"path": ["like", "src/variants/@d2tvfgone/compact%"]})
		)

	def test_forgetting_a_folder_leaves_a_lookalike_username_alone(self):
		badges.stamp(self.doc.name, "src/variants/@d2tvf-gone/compact.vue")
		badges.forget_folder(sharing.folder("d2tvf_gone"))
		self.assertTrue(frappe.db.exists(badges.STAMP, {"path": "src/variants/@d2tvf-gone/compact.vue"}))

	def test_the_new_holders_own_file_of_the_same_name_is_theirs_on_undo_and_restore(self):
		add(self.doc, "d2tvfgone", {"compact.vue": variant("Compact")})
		with set_user(self.host):
			editor_variants.delete(self.doc, "d2tvfhost", True, "@d2tvfgone/compact")
		self.take_the_name()
		mine = add(self.doc, "d2tvfgone", {"compact.vue": variant("Mine")}, "mine")
		with set_user(self.host):
			dismissed = editor_variants.delete(self.doc, "d2tvfhost", True, "@d2tvfgone/compact")
			editor_variants.undo_delete(
				self.doc, "d2tvfhost", True, dismissed["sequence"], "@d2tvfgone/compact"
			)
		self.assertEqual(tree(self.doc)["src/variants/@d2tvfgone/compact.vue"], variant("Mine"))

		with set_user(self.host):
			editor_variants.delete(self.doc, "d2tvfhost", True, "@d2tvfgone/compact")
		versions.restore(self.doc, mine.sequence)
		files = tree(self.doc)
		self.assertEqual(files["src/variants/@d2tvfgone/compact.vue"], variant("Mine"))
		self.assertFalse([p for p in files if p.startswith("src/variants/@-deleted-")])

	def test_undo_of_an_older_delete_into_their_folder_is_refused(self):
		add(self.doc, "d2tvfgone", {"compact.vue": variant("Compact"), "roomy.vue": variant("Roomy")})
		with set_user(self.host):
			deleted = editor_variants.delete(self.doc, "d2tvfhost", True, "@d2tvfgone/roomy")
		self.take_the_name()

		with set_user(self.host), self.assertRaises(frappe.ValidationError) as caught:
			editor_variants.undo_delete(self.doc, "d2tvfhost", True, deleted["sequence"], "@d2tvfgone/roomy")
		self.assertIn("moved to another folder since", str(caught.exception))
		self.assertNotIn("src/variants/@d2tvfgone/roomy.vue", tree(self.doc))


class TestMergedPersonsFolder(FolderCase):
	def setUp(self):
		super().setUp()
		self.into = utils.make_user("vfinto", "d2tvfinto")
		self.addCleanup(utils.drop_user, self.into)
		seat(self.doc, self.into)

	def merge(self) -> None:
		with mock.patch("frappe.enqueue"):
			frappe.rename_doc("User", self.gone, self.into, merge=True, force=True, show_alert=False)

	def test_their_folder_moves_to_the_person_merged_into(self):
		add(self.doc, "d2tvfgone", {"compact.vue": variant("Compact")})
		self.merge()

		files = tree(self.doc)
		self.assertEqual(files["src/variants/@d2tvfinto/compact.vue"], variant("Compact"))
		self.assertFalse([p for p in files if p.startswith("src/variants/@d2tvfgone/")])
		self.assertFalse([p for p in files if p.startswith(GONE)])
		self.assertIn("d2tvfinto", sharing.credited(self.doc.name, files, {})[0])

	def test_a_name_taken_there_puts_theirs_in_a_merged_folder(self):
		add(self.doc, "d2tvfgone", {"compact.vue": variant("Compact")})
		add(self.doc, "d2tvfinto", {"compact.vue": variant("Theirs")})
		self.merge()

		files = tree(self.doc)
		self.assertEqual(files["src/variants/@d2tvfinto/compact.vue"], variant("Theirs"))
		self.assertEqual(files["src/variants/@d2tvfinto/merged/compact.vue"], variant("Compact"))

	def test_a_new_holder_starts_clean_after_a_merge_with_no_folder_left(self):
		add(self.doc, "d2tvfgone", {"compact.vue": variant("Compact")})
		with set_user(self.host):
			editor_variants.delete(self.doc, "d2tvfhost", True, "@d2tvfgone/compact")
		self.merge()
		heir = utils.make_user("vfheir", "d2tvfgone")
		self.addCleanup(utils.drop_user, heir)
		seat(self.doc, heir)
		add(self.doc, "d2tvfgone", {"fresh.vue": variant("Fresh")}, "mine")

		self.assertNotIn("d2tvfgone", sharing.stale(self.doc.name, {"d2tvfgone"}))

	def test_restoring_a_version_from_before_the_merge_puts_theirs_with_the_person_merged_into(self):
		before = add(self.doc, "d2tvfgone", {"compact.vue": variant("Compact")})
		add(self.doc, "d2tvfgone", {"compact.vue": variant("Compact, later")}, "later")
		self.merge()

		versions.restore(self.doc, before.sequence)

		files = tree(self.doc)
		self.assertEqual(files["src/variants/@d2tvfinto/compact.vue"], variant("Compact"))
		self.assertFalse(
			[p for p in files if p.startswith(("src/variants/@d2tvfgone/", "src/variants/@-deleted-"))]
		)

	def test_a_restored_file_never_replaces_the_merged_into_persons_own(self):
		before = add(self.doc, "d2tvfgone", {"a.vue": variant("A"), "b.vue": variant("B")})
		with set_user(self.host):
			editor_variants.delete(self.doc, "d2tvfhost", True, "@d2tvfgone/b")
		add(self.doc, "d2tvfinto", {"b.vue": variant("Theirs")})
		self.merge()

		versions.restore(self.doc, before.sequence)

		files = tree(self.doc)
		self.assertEqual(files["src/variants/@d2tvfinto/b.vue"], variant("Theirs"))
		self.assertEqual(files["src/variants/@d2tvfinto/merged/b.vue"], variant("B"))
		self.assertEqual(files["src/variants/@d2tvfinto/a.vue"], variant("A"))


class TestLeftBehindPatch(FolderCase):
	def test_only_the_files_older_than_the_new_holder_move(self):
		add(self.doc, "d2tvfgone", {"compact.vue": variant("Compact")})
		with mock.patch("sketch.variant_folders.move_out"):
			self.delete()
		heir = utils.make_user("vfheir", "d2tvfgone")
		self.addCleanup(utils.drop_user, heir)
		seat(self.doc, heir)
		latest_before_patch = add(self.doc, "d2tvfgone", {"fresh.vue": variant("Fresh")}, "mine")

		move_deleted_peoples_variants.execute()

		files = tree(self.doc)
		self.assertEqual(files[GONE + "compact.vue"], variant("Compact"))
		self.assertEqual(files["src/variants/@d2tvfgone/fresh.vue"], variant("Fresh"))
		self.assertNotIn("src/variants/@d2tvfgone/compact.vue", files)
		self.assertNotIn("d2tvfgone", sharing.stale(self.doc.name, {"d2tvfgone"}))

		# A version from before the patch held both people's files under the name. Restored, the old one goes where the patch put it.
		versions.restore(self.doc, latest_before_patch.sequence)
		files = tree(self.doc)
		self.assertNotIn("src/variants/@d2tvfgone/compact.vue", files)
		self.assertEqual(files[GONE + "compact.vue"], variant("Compact"))
		self.assertEqual(files["src/variants/@d2tvfgone/fresh.vue"], variant("Fresh"))

	def test_a_file_the_patch_forgot_never_comes_back_under_the_new_holder(self):
		add(self.doc, "d2tvfgone", {"compact.vue": variant("Compact"), "roomy.vue": variant("Roomy")})
		with mock.patch("sketch.variant_folders.move_out"):
			self.delete()
		heir = utils.make_user("vfheir", "d2tvfgone")
		self.addCleanup(utils.drop_user, heir)
		seat(self.doc, heir)
		heirs_era = add(self.doc, "d2tvfgone", {"fresh.vue": variant("Fresh")}, "mine")
		with set_user(self.host):
			editor_variants.delete(self.doc, "d2tvfhost", True, "@d2tvfgone/roomy")
		move_deleted_peoples_variants.execute()

		versions.restore(self.doc, heirs_era.sequence)

		files = tree(self.doc)
		self.assertEqual(
			sorted(p for p in files if p.startswith("src/variants/@d2tvfgone/")),
			["src/variants/@d2tvfgone/fresh.vue"],
		)
		self.assertEqual(files[GONE + "roomy.vue"], variant("Roomy"))

	def test_a_folder_nobody_holds_moves_whole(self):
		add(self.doc, "d2tvfgone", {"compact.vue": variant("Compact")})
		with mock.patch("sketch.variant_folders.move_out"):
			self.delete()

		self.assertTrue(variant_folders.move_left_behind(self.doc.name))
		self.assertIn(GONE + "compact.vue", tree(self.doc))
		self.assertEqual(variant_folders.move_left_behind(self.doc.name), [])
