# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Branches: which option of a set each option is a take on, and how the server keeps those links tidy.

The rules this file holds:

- The owner's slots record lineage on the tag (`branches="child: parent, …"`), a variant on its own tag (`from="…"`).
- Deleting an option moves its branches up a level, in the same version, wherever the link is written: the owner's
  tag or another variant's `from`. Its own entry goes; the last entry takes the prop with it. Undo puts it all back.
- Adopting a variant changes its value, and every link naming it follows. Its own `from` moves with its file.
- Keep only this removes the prop with the rest. Make default on a slot never touches it.
- A `from` that cannot name an option is refused when the editor's agent writes it.
"""

import unittest
from unittest.mock import patch

import frappe
from frappe.tests import set_user

from sketch import api, sharing, variant_branches, variant_default, versions
from sketch.tests.test_share import ShareCase
from sketch.variant_default import find_sets

PAGE = "src/pages/Home.vue"


def home(branches: str | None) -> str:
	prop = f' branches="{branches}"' if branches is not None else ""
	return f"""<script setup>
import {{ Variants }} from 'sketch:variants'
</script>

<template>
  <Variants name="KPI strip"{prop}>
    <template #wide><p>Wide</p></template>
    <template #tall><p>Tall</p></template>
    <template #deep><p>Deep</p></template>
  </Variants>
</template>
"""


def variant(name: str, parent: str | None = None, target='set="KPI strip"') -> str:
	attr = f' from="{parent}"' if parent else ""
	return f'<variant {target} name="{name}"{attr} />\n<template><p>{name}</p></template>\n'


class TestTheText(unittest.TestCase):
	"""The prop and the attribute as text: no site needed."""

	def test_entries_parse_in_order_and_a_half_entry_is_left_out(self):
		self.assertEqual(
			variant_branches.parse(" a: b ,c:@arohi/d, broken, :x, y:, e: f"),
			[("a", "b"), ("c", "@arohi/d"), ("e", "f")],
		)

	def test_the_prop_is_rewritten_in_place_and_goes_with_its_last_entry(self):
		source = home("tall: wide, deep: tall")
		entry = find_sets(source, "KPI strip")[0]
		self.assertEqual(variant_default.recorded_branches(source, entry), [("tall", "wide"), ("deep", "tall")])
		self.assertEqual(
			variant_default.with_branches(source, entry, [("deep", "wide")]), home("deep: wide")
		)
		self.assertEqual(variant_default.with_branches(source, entry, []), home(None))

	def test_a_new_prop_goes_after_default_or_name(self):
		source = home(None).replace('name="KPI strip"', 'name="KPI strip" default="tall"')
		entry = find_sets(source, "KPI strip")[0]
		self.assertIn(
			'name="KPI strip" default="tall" branches="deep: tall">',
			variant_default.with_branches(source, entry, [("deep", "tall")]),
		)

	def test_deleting_a_parent_moves_its_branches_up_a_level(self):
		fix = variant_branches.moved_up("tall", "wide")
		self.assertEqual(
			variant_branches.relink_tags(home("tall: wide, deep: tall"), "KPI strip", fix), home("deep: wide")
		)
		# A top-level option's branches stand at the top: their entries go, and the prop with the last.
		fix = variant_branches.moved_up("wide", None)
		self.assertEqual(
			variant_branches.relink_tags(home("tall: wide, deep: tall"), "KPI strip", fix), home("deep: tall")
		)
		self.assertEqual(variant_branches.relink_tags(home("tall: wide"), "KPI strip", fix), home(None))

	def test_a_variants_from_is_read_and_rewritten_alone(self):
		source = variant("Dense", "tall")
		self.assertEqual(variant_branches.from_of(source), "tall")
		self.assertEqual(variant_branches.with_from(source, "wide"), variant("Dense", "wide"))
		self.assertEqual(variant_branches.with_from(source, None), variant("Dense"))
		self.assertEqual(variant_branches.from_of(variant("Dense")), "")

	def test_variant_meta_reads_from_and_refuses_one_that_names_no_option(self):
		self.assertEqual(sharing.variant_meta(variant("Dense", "@arohi/compact"))["from"], "@arohi/compact")
		self.assertEqual(sharing.variant_meta(variant("Dense"))["from"], "")
		for bad in ("", "a b", "../x", "@Arohi/x"):
			with self.subTest(bad=bad), self.assertRaises(frappe.ValidationError):
				sharing.variant_meta(f'<variant set="KPI strip" name="Dense" from="{bad}" />')


class BranchCase(ShareCase):
	def setUp(self):
		super().setUp()
		self.page(home("tall: wide, deep: tall"))
		refresh = patch("sketch.thumbnails.request_refresh")
		refresh.start()
		self.addCleanup(refresh.stop)

	def page(self, content: str) -> None:
		with set_user(self.owner):
			self.ok(self.agent(self.owner, "write_files", files=[{"path": PAGE, "content": content}]))
			self.ok(self.agent(self.owner, "commit", prompt="The agent wrote the page"))

	def add_variant(self, content, name, commit=True):
		"""The editor's agent writes one variant. The editor is invited once."""
		if not getattr(self, "invited", False):
			self.invite()
			self.invited = True
		self.ok(self.agent(self.ed, "write_files", files=[{"path": self.folder + name, "content": content}]))
		self.ok(self.agent(self.ed, "commit", prompt="Add a variant"))

	def delete_slot(self, option):
		with set_user(self.owner):
			return api.delete_variant_option(self.doc.slug, PAGE, "KPI strip", option)

	def undo_slot(self, done):
		with set_user(self.owner):
			return api.undo_delete_variant_option(
				self.doc.slug, PAGE, done["sequence"], "KPI strip", done["option"]
			)


class TestDeleteMovesBranchesUp(BranchCase):
	def test_an_owners_slot_with_branches_and_undo(self):
		before = self.tree()
		done = self.delete_slot("tall")
		self.assertEqual(
			self.tree()[PAGE], home("deep: wide").replace("    <template #tall><p>Tall</p></template>\n", "")
		)
		self.assertEqual([c["path"] for c in versions.changes_of(self.doc.name, done["sequence"])], [PAGE])

		self.undo_slot(done)
		self.assertEqual(self.tree(), before)

	def test_a_top_level_slot_takes_the_prop_with_its_last_entry(self):
		self.page(home("tall: wide"))
		self.delete_slot("wide")
		self.assertNotIn("branches", self.tree()[PAGE])

	def test_a_teammates_variant_that_names_the_slot_moves_up_too_and_undo_puts_it_back(self):
		self.add_variant(variant("Dense", "tall"), "dense.vue")
		before = self.tree()
		done = self.delete_slot("tall")
		tree = self.tree()
		self.assertEqual(tree[self.folder + "dense.vue"], variant("Dense", "wide"))
		self.assertEqual(
			sorted(c["path"] for c in versions.changes_of(self.doc.name, done["sequence"])),
			[PAGE, self.folder + "dense.vue"],
		)

		self.undo_slot(done)
		self.assertEqual(self.tree(), before)

		# A top-level parent: the variant stands at the top, its `from` gone.
		self.delete_slot("wide")
		self.delete_slot("tall")
		self.assertEqual(self.tree()[self.folder + "dense.vue"], variant("Dense"))

	def test_an_editor_deleting_their_variant_moves_the_owners_branch_up_and_undo_puts_it_back(self):
		self.add_variant(variant("Compact", "wide"), "compact.vue")
		self.page(home("tall: wide, deep: @d2tshed/compact"))
		before = self.tree()
		done = self.delete_as(self.ed, "@d2tshed/compact")
		self.assertIn('branches="tall: wide, deep: wide"', self.tree()[PAGE])
		self.assertNotIn(self.folder + "compact.vue", self.tree())

		self.undo_delete_as(self.ed, "@d2tshed/compact", done["sequence"])
		self.assertEqual(self.tree(), before)

	def test_a_wrapped_components_variants_move_up_without_any_tag(self):
		self.add_variant(variant("Dense", "original", 'component="src/components/KpiStrip.vue"'), "dense.vue")
		self.add_variant(
			variant("Denser", "@d2tshed/dense", 'component="src/components/KpiStrip.vue"'), "denser.vue"
		)
		self.delete_as(self.owner, "@d2tshed/dense")
		self.assertEqual(
			self.tree()[self.folder + "denser.vue"],
			variant("Denser", "original", 'component="src/components/KpiStrip.vue"'),
		)


class TestOtherWrites(BranchCase):
	def test_adopting_a_variant_relinks_everything_that_names_it(self):
		self.add_variant(variant("Compact", "wide"), "compact.vue")
		self.add_variant(variant("Dense", "@d2tshed/compact"), "dense.vue")
		self.page(home("tall: @d2tshed/compact"))
		before = self.tree()
		with set_user(self.owner):
			done = api.set_variant_default(self.doc.slug, PAGE, "KPI strip", "@d2tshed/compact")

		tree = self.tree()
		self.assertIn('branches="tall: adopted/compact"', tree[PAGE])
		self.assertEqual(tree[self.folder + "dense.vue"], variant("Dense", "adopted/compact"))
		self.assertEqual(
			tree["src/variants/adopted/compact.vue"], variant("Compact", "wide"), "its own link moves with it"
		)

		with set_user(self.owner):
			api.undo_variant_default(self.doc.slug, PAGE, done["sequence"], "KPI strip", "wide")
		self.assertEqual(self.tree(), before)

	def test_keep_only_this_removes_the_prop(self):
		with set_user(self.owner):
			api.keep_variant(self.doc.slug, PAGE, "KPI strip", "deep")
		self.assertNotIn("branches", self.tree()[PAGE])

	def test_make_default_on_a_slot_leaves_the_branches_alone(self):
		with set_user(self.owner):
			api.set_variant_default(self.doc.slug, PAGE, "KPI strip", "deep")
		self.assertIn('default="deep" branches="tall: wide, deep: tall"', self.tree()[PAGE])

	def test_an_editors_agent_cannot_write_a_from_that_names_no_option(self):
		self.add_variant(variant("Fine", "wide"), "fine.vue")
		text = self.refused(
			self.agent(
				self.ed,
				"write_files",
				files=[{"path": self.folder + "bad.vue", "content": variant("Bad", "a b")}],
			)
		)
		self.assertIn("names the option this one is a take on", text)
