# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Blocks: `add_block` copies a working set of files, and every block boots clean.

The boot cases follow `test_recipes_boot.py`: each block goes into a throwaway
Prototype behind a page that renders its usage snippet, then `sketch-checkd`
walks it. They skip, naming the reason, when the daemon or the web server is down.
"""

import unittest

import frappe
from frappe.tests import IntegrationTestCase

from sketch import prototype_files
from sketch.mcp import blocks, tools
from sketch.tests import utils
from sketch.tests.test_recipes_boot import summarise

APP = """<script setup lang="ts">
import { RouterView } from 'vue-router'
</script>
<template>
  <div class="flex h-screen w-full flex-col bg-surface-base text-ink-gray-9"><RouterView /></div>
</template>
"""
ROUTER = "import Page from './pages/Page.vue'\n\nexport default [{ path: '/', component: Page }]\n"


class TestBlocks(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		utils.require_runtime()
		cls.owner = utils.make_user("blocks", "d2tblocks")
		cls.addClassCleanup(utils.drop_user, cls.owner)

	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		self.doc = utils.make_prototype(
			self.owner, "d2t-blocks", files={"src/App.vue": APP, "src/router.ts": ROUTER}
		)
		self.addCleanup(utils.drop_prototype, self.doc.name)
		self.addCleanup(frappe.set_user, "Administrator")
		frappe.set_user(self.owner)

	def add(self, name):
		return tools.call_tool("add_block", {"prototype": self.doc.slug, "name": name})

	def test_every_block_has_a_manifest_and_files(self):
		self.assertTrue(blocks.names())
		for name in blocks.names():
			with self.subTest(block=name):
				manifest = blocks.manifest(name)
				for key in ("title", "description", "usage"):
					self.assertTrue(manifest.get(key), f"{name}/block.json has no {key}")
				self.assertTrue(blocks.files_of(name))
				self.assertIn(f"components/blocks/{name}/", manifest["usage"])

	def test_add_block_copies_the_files_and_returns_the_usage(self):
		reply = self.add("checklist")
		self.assertFalse(reply["isError"], reply)
		out = reply["structuredContent"]
		self.assertEqual(out["folder"], "src/components/blocks/checklist")
		on_disk = {f["path"]: f["content"] for f in prototype_files.read_files(self.doc.name, out["files"])}
		for path, content in blocks.files_of("checklist").items():
			self.assertEqual(on_disk[f"src/components/blocks/checklist/{path}"], content)
		self.assertIn("Checklist", out["usage"])

	def test_a_second_add_refuses_and_keeps_the_edits(self):
		self.assertFalse(self.add("home")["isError"])
		path = "src/components/blocks/home/data.ts"
		prototype_files.write_files(
			self.doc.name, [{"path": path, "content": "export const greeting = 'Hi'\n"}]
		)
		reply = self.add("home")
		self.assertTrue(reply["isError"])
		self.assertIn("already installed", reply["content"][0]["text"])
		self.assertEqual(
			prototype_files.read_files(self.doc.name, [path])[0]["content"], "export const greeting = 'Hi'\n"
		)

	def test_an_unknown_block_is_refused_by_the_schema(self):
		self.assertTrue(self.add("calendar")["isError"])

	def boot(self, name: str) -> dict:
		utils.require_webserver()
		utils.require_checkd()
		self.assertFalse(self.add(name)["isError"])
		usage = blocks.manifest(name)["usage"]
		prototype_files.write_files(
			self.doc.name, [{"path": "src/pages/Page.vue", "content": sample_page(usage)}]
		)
		return utils.run_check(utils.signed_viewer_url(self.doc, ttl_seconds=600))


def sample_page(usage: str) -> str:
	"""The usage snippet with its placeholders dropped: every block renders its sample with no props."""
	import re

	script = re.search(r"<script setup[^>]*>.*?</script>", usage, re.S).group(0)
	tag = re.search(r"<template>\s*(?:<!--.*?-->\s*)*<(\w+)", usage, re.S).group(1)
	extra = ' :columns="columns"' if tag == "Board" else ""
	return f"{script}\n<template>\n  <{tag}{extra} />\n</template>\n"


def add_case(name: str) -> None:
	def case(self, name=name):
		answer = self.boot(name)
		report = summarise(answer)
		self.assertEqual(answer["errors"], [], report)
		self.assertEqual(answer["consoleErrors"], [], report)
		self.assertEqual(answer["status"], "ok", report)

	case.__name__ = f"test_block_{name.replace('-', '_')}_boots_clean"
	setattr(TestBlocks, case.__name__, case)


for _name in blocks.names():
	add_case(_name)


if __name__ == "__main__":
	unittest.main()
