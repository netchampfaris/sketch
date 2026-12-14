# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Settings > Agents names each agent app, not just the token.

`sketch.agents` keeps one `Sketch Agent` row per (user, MCP client name), from
the `clientInfo` an agent sends in `initialize`. Later requests carry no name,
so they find their client by `User-Agent`, then by the last client that
initialized.

Two layers: `agents.observe` on its own, which never skips, and the live
server, the only place a real token request runs the auth hook and a real
Settings read filters by the signed-in user.
"""

import json
from datetime import timedelta

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import now_datetime

from sketch import agents, api
from sketch.sketch.doctype.sketch_token import sketch_token
from sketch.tests import utils

CLAUDE_UA = "claude-code/2.1.0 (cli)"
CODEX_UA = "codex_cli_rs/0.80.0"

TOKEN_METHOD = "/api/v2/method/sketch.api.get_agent_token"
SESSION_METHOD = "/api/v2/method/sketch.api.get_session"


def initialize(name: str, version: str = "1.0.0") -> bytes:
	params = {
		"protocolVersion": "2025-06-18",
		"capabilities": {},
		"clientInfo": {"name": name, "version": version},
	}
	return json.dumps({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": params}).encode()


def tools_list() -> bytes:
	return json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}).encode()


class TestAgentsObserve(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.user = utils.make_user("agt", "d2tagt")
		cls.addClassCleanup(utils.drop_user, cls.user)

	def setUp(self):
		agents.clear(self.user)

	def row(self, client: str):
		return frappe.db.get_value("Sketch Agent", {"user": self.user, "client": client}, ["*"], as_dict=True)

	def age(self, client: str, minutes: int = 2) -> None:
		"""Move a row's `last_used` into the past, past the throttle."""
		past = now_datetime() - timedelta(minutes=minutes)
		frappe.db.set_value(
			"Sketch Agent", {"user": self.user, "client": client}, "last_used", past, update_modified=False
		)
		return past

	def test_initialize_records_the_client(self):
		agents.observe(self.user, initialize("claude-code", "2.1.0"), CLAUDE_UA)

		row = self.row("claude-code")
		self.assertEqual(row.version, "2.1.0")
		self.assertEqual(row.first_seen, row.last_used)
		self.assertEqual(frappe.db.count("Sketch Agent", {"user": self.user}), 1)

	def test_a_later_request_refreshes_its_own_client(self):
		"""Two apps on one token. Each later request moves only its own row."""
		agents.observe(self.user, initialize("claude-code"), CLAUDE_UA)
		agents.observe(self.user, initialize("codex-mcp-client"), CODEX_UA)
		claude_past = self.age("claude-code")
		codex_past = self.age("codex-mcp-client")

		agents.observe(self.user, tools_list(), CLAUDE_UA)

		self.assertGreater(self.row("claude-code").last_used, claude_past)
		self.assertEqual(self.row("codex-mcp-client").last_used, codex_past)

	def test_an_unknown_user_agent_falls_back_to_the_last_client_that_initialized(self):
		agents.observe(self.user, initialize("cursor-vscode"), None)
		past = self.age("cursor-vscode")

		agents.observe(self.user, tools_list(), "some-other-agent/1.0")

		self.assertGreater(self.row("cursor-vscode").last_used, past)

	def test_refresh_is_throttled_to_once_a_minute(self):
		agents.observe(self.user, initialize("claude-code"), CLAUDE_UA)
		recent = now_datetime() - timedelta(seconds=30)
		frappe.db.set_value(
			"Sketch Agent",
			{"user": self.user, "client": "claude-code"},
			"last_used",
			recent,
			update_modified=False,
		)

		agents.observe(self.user, tools_list(), CLAUDE_UA)
		agents.observe(self.user, initialize("claude-code"), CLAUDE_UA)

		self.assertEqual(self.row("claude-code").last_used, recent)

	def test_a_new_version_is_written_even_inside_the_minute(self):
		agents.observe(self.user, initialize("claude-code", "2.1.0"), CLAUDE_UA)
		agents.observe(self.user, initialize("claude-code", "2.2.0"), CLAUDE_UA)

		self.assertEqual(self.row("claude-code").version, "2.2.0")
		self.assertEqual(frappe.db.count("Sketch Agent", {"user": self.user}), 1)

	def test_a_modern_request_names_its_client_in_meta(self):
		body = {
			"jsonrpc": "2.0",
			"id": 1,
			"method": "tools/list",
			"params": {"_meta": {agents.META_CLIENT_INFO: {"name": "opencode", "version": "1.0"}}},
		}
		agents.observe(self.user, json.dumps(body).encode(), None)

		self.assertTrue(self.row("opencode"))

	def test_nothing_is_recorded_without_a_name(self):
		agents.observe(self.user, tools_list(), CLAUDE_UA)
		agents.observe(self.user, b"not json", CLAUDE_UA)
		agents.observe(self.user, initialize(""), CLAUDE_UA)

		self.assertEqual(frappe.db.count("Sketch Agent", {"user": self.user}), 0)

	def test_a_client_name_is_cleaned_and_cut(self):
		agents.observe(self.user, initialize("evil\x00\nname" + "x" * 200, "v" * 100), None)

		row = frappe.get_all("Sketch Agent", filters={"user": self.user}, fields=["client", "version"])[0]
		self.assertTrue(row.client.startswith("evilname"))
		self.assertEqual(len(row.client), agents.NAME_MAX)
		self.assertEqual(len(row.version), agents.VERSION_MAX)

	def test_one_person_cannot_grow_the_table_without_end(self):
		for index in range(agents.MAX_PER_USER + 5):
			agents.observe(self.user, initialize(f"client-{index}"), None)

		self.assertEqual(frappe.db.count("Sketch Agent", {"user": self.user}), agents.MAX_PER_USER)

	def test_rows_are_most_recent_first(self):
		agents.observe(self.user, initialize("claude-code"), CLAUDE_UA)
		agents.observe(self.user, initialize("codex-mcp-client"), CODEX_UA)
		self.age("claude-code", minutes=5)

		self.assertEqual(
			[row["client"] for row in agents.rows(self.user)], ["codex-mcp-client", "claude-code"]
		)

	def test_an_old_connection_shows_as_one_unnamed_agent(self):
		"""A token used before names were recorded: one "An agent" row."""
		last_used = now_datetime() - timedelta(minutes=4)

		found = agents.rows(self.user, last_used)

		self.assertEqual(len(found), 1)
		self.assertIsNone(found[0]["client"])
		self.assertEqual(found[0]["last_used_pretty"], "4 minutes ago")

	def test_a_named_client_replaces_the_unnamed_one(self):
		agents.observe(self.user, initialize("claude-code"), CLAUDE_UA)

		found = agents.rows(self.user, now_datetime())

		self.assertEqual([row["client"] for row in found], ["claude-code"])

	def test_first_use_has_no_rows(self):
		self.assertEqual(agents.rows(self.user, None), [])

	def test_regenerate_clears_the_rows_and_the_hints(self):
		sketch_token.get_or_create(self.user)
		agents.observe(self.user, initialize("claude-code"), CLAUDE_UA)

		sketch_token.regenerate(self.user)
		# A later request with the same header must not bring the row back:
		# after a regenerate the client has to initialize again.
		agents.observe(self.user, tools_list(), CLAUDE_UA)

		self.assertEqual(frappe.db.count("Sketch Agent", {"user": self.user}), 0)
		self.assertIsNone(frappe.db.get_value("Sketch Token", self.user, "last_used"))
		self.assertEqual(agents.rows(self.user, None), [])


class TestAgentsOutliveNoUser(IntegrationTestCase):
	def test_deleting_a_user_deletes_their_agents(self):
		user = utils.make_user("agtd", "d2tagtd")
		self.addCleanup(utils.drop_user, user)
		agents.observe(user, initialize("claude-code"), CLAUDE_UA)

		frappe.delete_doc("User", user, force=True, ignore_permissions=True)

		self.assertEqual(frappe.db.count("Sketch Agent", {"user": user}), 0)
		self.assertIsNone(frappe.cache.get_value(agents._last_key(user)))


class TestAgentsLive(IntegrationTestCase):
	"""The auth hook records a real token request, and Settings shows only your own rows."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		utils.require_webserver()
		cls.owner = utils.make_user("agto", "d2tagto")
		cls.other = utils.make_user("agtx", "d2tagtx")
		cls.addClassCleanup(utils.drop_user, cls.owner)
		cls.addClassCleanup(utils.drop_user, cls.other)
		cls.token = sketch_token.get_or_create(cls.owner)
		cls.owner_auth = utils.api_auth_header(cls.owner)
		cls.other_auth = utils.api_auth_header(cls.other)
		frappe.db.commit()

	def mcp(self, body: bytes, user_agent: str) -> None:
		response = utils.request(
			"POST",
			"/mcp",
			headers={
				"Content-Type": "application/json",
				"Authorization": f"Bearer {self.token}",
				"User-Agent": user_agent,
			},
			data=body,
		)
		self.assertIn(response.status_code, (200, 202), response.text[:400])

	def settings(self, auth: dict, path: str = TOKEN_METHOD) -> list[dict]:
		method = "POST" if path == TOKEN_METHOD else "GET"
		response = utils.request(method, path, headers=auth)
		self.assertEqual(response.status_code, 200, response.text[:400])
		return response.json()["data"]["agents"]

	def test_a_token_request_names_the_agent_in_settings(self):
		self.mcp(initialize("claude-code", "2.1.0"), CLAUDE_UA)
		self.mcp(tools_list(), CLAUDE_UA)

		for path in (TOKEN_METHOD, SESSION_METHOD):
			with self.subTest(path=path):
				rows = self.settings(self.owner_auth, path)
				self.assertEqual([row["client"] for row in rows], ["claude-code"])
				self.assertNotIn("version", rows[0], "Settings never shows the version")

	def test_one_person_never_sees_another_persons_agents(self):
		self.mcp(initialize("claude-code"), CLAUDE_UA)

		self.assertEqual(self.settings(self.other_auth), [])
		self.assertEqual(self.settings(self.other_auth, SESSION_METHOD), [])
		response = utils.request("GET", "/api/resource/Sketch Agent", headers=self.other_auth)
		self.assertEqual(response.status_code, 403, response.text[:400])

	def test_the_api_reads_the_signed_in_user_only(self):
		"""In-process too: `get_agent_token` takes no user argument to swap."""
		agents.observe(self.owner, initialize("claude-code"), CLAUDE_UA)
		frappe.set_user(self.other)
		try:
			self.assertEqual(api.get_agent_token()["agents"], [])
		finally:
			frappe.set_user("Administrator")
