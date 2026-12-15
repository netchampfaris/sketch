# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""The Sketch skills over MCP: the Skills extension (SEP-2640) and get_skill.

A client that speaks the extension lists the skills, fetches one, and reads
its files as `skill://` resources. A client that does not calls `get_skill`,
which must still hand over the whole guide in one call. Both read the same
files under `sketch/skill/`, so both are checked against those bytes.
"""

import hashlib
import json
from pathlib import Path

import yaml
from frappe.tests import IntegrationTestCase

from sketch.mcp import rpc, skills
from sketch.tests.test_mcp_era import legacy_message, modern_headers, modern_message

ROOT = Path(skills.root())


class TestMcpSkills(IntegrationTestCase):
	def call(self, message: dict, headers: dict | None = None):
		return rpc.handle(json.dumps(message).encode(), headers or {})

	def result(self, method: str, params: dict | None = None) -> dict:
		status, payload = self.call(legacy_message(method, params))
		self.assertEqual(status, 200, payload)
		self.assertNotIn("error", payload, payload.get("error"))
		return payload["result"]

	def error(self, method: str, params: dict) -> dict:
		_, payload = self.call(legacy_message(method, params))
		self.assertIn("error", payload, f"{method} {params} should fail")
		return payload["error"]

	def skill_entries(self) -> list:
		return self.result("skills/list")["skills"]

	# -------------------------------------------------------------- advertising

	def test_initialize_advertises_resources_and_the_extension(self):
		result = self.result("initialize", {"protocolVersion": rpc.LEGACY_VERSION, "capabilities": {}})
		self.assertIn("resources", result["capabilities"])
		self.assertIn(skills.EXTENSION, result["capabilities"]["extensions"])

	def test_discover_advertises_resources_and_the_extension(self):
		status, payload = self.call(modern_message("server/discover"), modern_headers("server/discover"))
		self.assertEqual(status, 200, payload)
		capabilities = payload["result"]["capabilities"]
		self.assertIn("resources", capabilities)
		self.assertIn(skills.EXTENSION, capabilities["extensions"])

	def test_the_instructions_point_at_the_skills(self):
		for name in ("brief", "prototype", "ui-basics", "design", "variants", "review", "contribute"):
			with self.subTest(skill=name):
				self.assertIn(name, rpc.INSTRUCTIONS)

	# ---------------------------------------------------------------- the files

	def test_every_skill_is_well_formed(self):
		"""Name equals folder, description says when, body stays short."""
		names = skills.skill_names()
		self.assertEqual(set(names), set(skills.GUIDE_ORDER), "get_skill must serve every skill")
		for name in names:
			with self.subTest(skill=name):
				text = (ROOT / name / "SKILL.md").read_text()
				front = yaml.safe_load(text.split("---")[1])
				self.assertEqual(front["name"], name)
				self.assertRegex(name, r"^[a-z0-9-]{1,64}$")
				self.assertLessEqual(len(front["description"]), 1024)
				self.assertLess(len(text.splitlines()), 500)

	def test_a_long_reference_has_contents(self):
		for path in ROOT.glob("*/references/*.md"):
			lines = path.read_text().splitlines()
			if len(lines) > 100:
				with self.subTest(file=str(path.relative_to(ROOT))):
					self.assertIn("## Contents", lines)

	# -------------------------------------------------------- list, get, read

	def test_list_returns_every_skill_with_its_manifest(self):
		entries = self.skill_entries()
		self.assertEqual({e["frontmatter"]["name"] for e in entries}, set(skills.skill_names()))
		for entry in entries:
			name = entry["frontmatter"]["name"]
			with self.subTest(skill=name):
				self.assertEqual(entry["uri"], f"skill://{name}/SKILL.md")
				on_disk = yaml.safe_load((ROOT / name / "SKILL.md").read_text().split("---")[1])
				self.assertEqual(entry["frontmatter"], on_disk)
				self.assertEqual(entry["resources"][0]["uri"], entry["uri"], "SKILL.md comes first")

	def test_every_digest_and_size_match_the_bytes_read(self):
		for entry in self.skill_entries():
			for resource in entry["resources"]:
				with self.subTest(uri=resource["uri"]):
					contents = self.result("resources/read", {"uri": resource["uri"]})["contents"]
					self.assertEqual(len(contents), 1)
					self.assertEqual(contents[0]["uri"], resource["uri"])
					self.assertEqual(contents[0]["mimeType"], "text/markdown")
					data = contents[0]["text"].encode()
					self.assertEqual(resource["size"], len(data))
					self.assertEqual(resource["digest"], "sha256:" + hashlib.sha256(data).hexdigest())

	def test_get_returns_one_entry(self):
		entry = self.result("skills/get", {"uri": "skill://variants/SKILL.md"})["skill"]
		self.assertEqual(entry["frontmatter"]["name"], "variants")
		self.assertTrue(entry["resources"])

	def test_resources_list_holds_every_file(self):
		listed = {r["uri"] for r in self.result("resources/list")["resources"]}
		for entry in self.skill_entries():
			for resource in entry["resources"]:
				self.assertIn(resource["uri"], listed)

	def test_an_unknown_skill_or_file_is_invalid_params(self):
		cases = [
			("resources/read", {"uri": "skill://nope/SKILL.md"}),
			("resources/read", {"uri": "skill://prototype/nope.md"}),
			("resources/read", {"uri": "skill://prototype/../../hooks.py"}),
			("resources/read", {"uri": "https://example.com/SKILL.md"}),
			("skills/get", {"uri": "skill://nope/SKILL.md"}),
			("skills/get", {"uri": "skill://prototype/references/tokens.md"}),
		]
		for method, params in cases:
			with self.subTest(method=method, params=params):
				self.assertEqual(self.error(method, params)["code"], -32602)

	# ------------------------------------------------------------- modern era

	def test_a_modern_read_carries_the_cache_fields(self):
		uri = "skill://brief/SKILL.md"
		status, payload = self.call(
			modern_message("resources/read", {"uri": uri}), modern_headers("resources/read", name=uri)
		)
		self.assertEqual(status, 200, payload)
		for field in ("resultType", "ttlMs", "cacheScope"):
			self.assertIn(field, payload["result"])

	def test_a_modern_read_needs_the_name_header_to_match(self):
		uri = "skill://brief/SKILL.md"
		status, payload = self.call(
			modern_message("resources/read", {"uri": uri}),
			modern_headers("resources/read", name="skill://design/SKILL.md"),
		)
		self.assertEqual(status, 400)
		self.assertEqual(payload["error"]["code"], -32020)

	# ---------------------------------------------------------------- get_skill

	def get_skill(self, arguments: dict | None = None) -> dict:
		return self.result("tools/call", {"name": "get_skill", "arguments": arguments or {}})

	def test_get_skill_still_returns_the_whole_guide(self):
		result = self.get_skill()
		self.assertFalse(result["isError"])
		text = result["content"][0]["text"]
		for marker in (
			"What does not exist",
			"<Variants>",
			"useDemoState",
			"sketch:variants",
			"frappe-ui/icons",
			"add_notes",
			"src/variants/@",
		):
			with self.subTest(marker=marker):
				self.assertIn(marker, text)
		self.assertNotIn("\nname: prototype\n", text, "frontmatter is stripped")

	def test_get_skill_reads_one_file(self):
		result = self.get_skill({"file": "design/references/lists.md"})
		self.assertFalse(result["isError"])
		self.assertEqual(
			result["content"][0]["text"], (ROOT / "design" / "references" / "lists.md").read_text()
		)

	def test_get_skill_refuses_an_unknown_file(self):
		self.assertTrue(self.get_skill({"file": "design/references/nope.md"})["isError"])
