# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""JSON-RPC layer: parse one MCP message, dispatch, shape the reply.

Stateless by design: no handshake state, no session ids, no SSE. Every request
is served on its own, and every reply is one JSON document.

**Dual-era.** One endpoint serves the legacy revision `2025-06-18` and the
modern revision `2026-07-28`. `2025-11-25` is not served: its nine changes are
OAuth discovery, icons, elicitation, sampling and tasks, and none of them touch
Sketch's prototype tools.

The era switch is one test: the presence of
`params._meta["io.modelcontextprotocol/protocolVersion"]`. Sketch keeps no
session, so nothing else forks.

| | Legacy `2025-06-18` | Modern `2026-07-28` |
|---|---|---|
| Opens with | `initialize` | per-request `_meta` |
| `initialize`, `ping` | yes | no, both removed |
| `server/discover` | no | yes, and required |
| Required headers | none | `MCP-Protocol-Version`, `Mcp-Method`, `Mcp-Name` |
| `resultType` on results | no | yes, always |
| `ttlMs`, `cacheScope` | no | yes, on `tools/list`, `server/discover` and the skill methods |

Version negotiation follows each era's own rule:

- A legacy `initialize` naming a version Sketch does not serve, such as
  `2025-11-25`, is answered with `2025-06-18`: the spec says the server MUST
  answer with a version it supports, and the client disconnects if it cannot
  use it. `2025-06-18` is the latest version that opens with `initialize`;
  `2026-07-28` has none, so offering it there offers nothing the client can use.
- After `initialize`, a legacy `MCP-Protocol-Version` header naming an unknown
  version is a 400.
- A modern request naming an unknown version is `-32022` with HTTP 400 and the
  supported list, which the client retries with.

**Skills.** Both eras serve the Skills extension (`io.modelcontextprotocol/skills`,
SEP-2640): `skills/list`, `skills/get`, and `resources/read` on `skill://` URIs,
plus `resources/list` because the extension requires the base Resources
capability. SEP-2640 runs on any revision and adds only the caching fields from
`2026-07-28` on, so a legacy client that knows the extension gets it too. A
client that does not know it ignores the declaration and reads `get_skill`.
"""

import json

import frappe

import sketch
from sketch.mcp import skills
from sketch.mcp import tools as surface

MODERN_VERSION = "2026-07-28"
LEGACY_VERSION = "2025-06-18"
SUPPORTED_VERSIONS = (MODERN_VERSION, LEGACY_VERSION)

META_PROTOCOL_VERSION = "io.modelcontextprotocol/protocolVersion"
META_CLIENT_CAPABILITIES = "io.modelcontextprotocol/clientCapabilities"
META_SERVER_INFO = "io.modelcontextprotocol/serverInfo"

HEADER_PROTOCOL_VERSION = "MCP-Protocol-Version"
HEADER_METHOD = "Mcp-Method"
HEADER_NAME = "Mcp-Name"

# Modern error codes. Both answer HTTP 400.
HEADER_MISMATCH = -32020
UNSUPPORTED_PROTOCOL_VERSION = -32022

# The tool set is the same for every account, so it caches publicly.
# One hour, the value in the revision's own example.
CACHE_TTL_MS = 3600000
CACHE_SCOPE = "public"

# Methods that take a name in `Mcp-Name`, and the param it must equal.
NAME_TAKING = {"tools/call": "name", "resources/read": "uri"}

#: Every era declares the same capabilities. The extension needs `resources`.
CAPABILITIES = {"tools": {}, "resources": {}, "extensions": {skills.EXTENSION: {}}}

#: The body a broken request body gets. Shared with `sketch.mcp.http`, which
#: serves it over HTTP: core rejects the body before `handle` is ever called.
PARSE_ERROR = "Parse error: body must be a JSON object"

INSTRUCTIONS = """Sketch MCP server: write high-fidelity frappe-ui prototypes that render in the browser.

Workflow: load the Sketch skills first (skills/list, or call get_skill): brief before a new prototype, prototype and ui-basics and design before you write, variants for options and demo states, review to review one, contribute for someone else's prototype. Then list_prototypes or create_prototype, write the files, verify the result, and finish with commit. Prefer the user's authenticated browser to inspect rendering and test interactions. Use check when that browser is unavailable. If the user mentions notes or tweaks they left on the page, call get_annotations first, apply them, commit, then call clear_annotations. After reviewing a prototype, pin the findings on the page with add_notes instead of listing them in chat. Asked for variants, use `<Variants>` from `sketch:variants`. For personas, roles and workflow phases use `useDemoState` from the same specifier, never a hand-built switcher. Gallery previews refresh independently in the background. Call commit once at the end of each user request, with `prompt` set to the user's message word for word. To undo or go back to an earlier state, call list_versions, then restore_version; do not call commit for the restore. Every tool except get_skill, list_prototypes, list_runtimes and create_prototype takes a `prototype` argument: the slug returned by create_prototype.

A Prototype is an app-like source tree that lives on this server, not on your disk. Pages go in src/pages/, shared components in src/components/, with src/App.vue and src/router.ts at the top. Every path you pass is a full relative path such as src/pages/Home.vue. Use write_files for new or rewritten files, edit_file for one replacement, and edit_files for related replacements across files. Use upload_asset for images that must render without external requests.

There is no server and no backend. Data lives in plain refs inside the prototype files. Never import useList, useDoc, useCall, useDoctype, useNewDoc, createResource, createListResource, createDocumentResource, frappeRequest or call. They will throw.

Use list_runtimes to find installed frappe-ui versions and set_runtime to change a prototype's pin. A prototype record has upgrade_to when a newer runtime is installed, and list_files and read_files add a note. Then suggest the upgrade to the user once per conversation, and name both versions. Call set_runtime only after the user agrees. Then verify in the user's browser, or use check if browser access is unavailable. Fix breakages, and commit.

TypeScript is stripped, not type-checked. Tailwind classes, frappe-ui components and frappe-ui tokens all work; get_skill documents them.

The optional hosted check verifies rendering, not interactions. It returns errors, visited and skipped routes, and labeled screenshots. Set routes to concrete paths, viewport to width and height, and full_page to true for mobile or long-page checks. Fix every error before you report done. delete_file, set_public and restore_version are annotated destructive, so your client asks before running them."""


class RpcError(Exception):
	"""A JSON-RPC error, with the HTTP status it must be served under."""

	def __init__(self, code: int, message: str, data: dict | None = None, http_status: int = 200):
		self.code = code
		self.message = message
		self.data = data
		self.http_status = http_status


def handle(raw: bytes, headers=None) -> tuple[int, dict | None]:
	"""Serve one MCP message. Returns (http_status, json payload or None).

	`headers` is the request header mapping. The modern era compares three of
	them against the body, so the comparison lives here and not in the
	transport.

	Unlike Builder, this returns HTTP 400 for a protocol error the revision
	says must carry one.
	"""
	headers = headers if headers is not None else {}
	try:
		message = json.loads(raw or b"null")
	except Exception:
		# This branch never runs over HTTP. Core parses the body in
		# `make_form_dict` (`frappe/app.py:302-308`), called from `init_request`
		# at `frappe/app.py:178`, and throws `frappe.DataError` there. That is
		# before every app hook and every renderer, so a broken body never
		# reaches `handle`. The branch stays for the in-process callers, which
		# pass raw bytes straight in.
		#
		# HTTP gets the same status and the same body all the same:
		# `sketch.mcp.http.after_request` rewrites core's 417 page with
		# `PARSE_ERROR`. One mistake, one answer, either way in.
		return 400, error(None, -32700, PARSE_ERROR)
	if isinstance(message, list):
		return 200, error(None, -32600, "Batching is not supported: send one message per request")
	if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
		return 200, error(None, -32600, "Invalid JSON-RPC message")
	if "id" not in message:
		# Notification (initialized, cancelled, ...) or a stray client response:
		# nothing is tracked between requests, accept and drop.
		return 202, None

	request_id = message["id"]
	method = message.get("method")
	params = message.get("params") or {}
	if not isinstance(params, dict):
		return 200, error(request_id, -32602, "params must be an object")

	try:
		modern = is_modern(params)
		if modern:
			validate_modern(method, params, headers)
		elif method != "initialize":
			# `initialize` is where the version is negotiated, so a header
			# naming another version must not refuse it.
			validate_legacy(headers)

		methods = MODERN_METHODS if modern else LEGACY_METHODS
		handler = methods.get(method)
		if handler is None:
			return 200, error(request_id, -32601, unknown_method_message(method, modern))

		return 200, result(request_id, handler(params, modern), modern)
	except RpcError as e:
		return e.http_status, error(request_id, e.code, e.message, e.data)
	except Exception:
		frappe.logger("sketch.mcp").error("mcp rpc crashed", exc_info=True)
		return 200, error(request_id, -32603, "Internal error")


def is_modern(params: dict) -> bool:
	"""The era switch. A modern client states its version on every request."""
	meta = params.get("_meta")
	return isinstance(meta, dict) and bool(meta.get(META_PROTOCOL_VERSION))


def validate_modern(method, params: dict, headers) -> None:
	"""Check the two required `_meta` keys and the three required headers."""
	meta = params.get("_meta") or {}
	requested = meta.get(META_PROTOCOL_VERSION)

	if requested != MODERN_VERSION:
		raise unsupported_version(requested)

	if META_CLIENT_CAPABILITIES not in meta:
		raise RpcError(
			-32602,
			f"Invalid params: _meta.{META_CLIENT_CAPABILITIES} is required on every request",
			http_status=400,
		)

	header_version = header(headers, HEADER_PROTOCOL_VERSION)
	if not header_version:
		raise header_mismatch(f"{HEADER_PROTOCOL_VERSION} header is required")
	if header_version != requested:
		raise header_mismatch(
			f"{HEADER_PROTOCOL_VERSION} is {header_version} but _meta says {requested}"
		)

	header_method = header(headers, HEADER_METHOD)
	if not header_method:
		raise header_mismatch(f"{HEADER_METHOD} header is required")
	if header_method != method:
		raise header_mismatch(f"{HEADER_METHOD} is {header_method} but the message calls {method}")

	if method in NAME_TAKING:
		# Sketch never Base64-encodes this header, because every value it can
		# carry is a tool name, a slug or a skill:// URI, all plain ASCII. A
		# non-ASCII name would need the sentinel decode the revision defines.
		field = NAME_TAKING[method]
		header_name = header(headers, HEADER_NAME)
		if not header_name:
			raise header_mismatch(f"{HEADER_NAME} header is required for {method}")
		if header_name != params.get(field):
			raise header_mismatch(
				f"{HEADER_NAME} is {header_name} but params.{field} is {params.get(field)}"
			)


def validate_legacy(headers) -> None:
	"""Reject a legacy request that names a version Sketch does not serve.

	`2025-06-18` lets the server assume `2025-03-26` when the header is absent,
	so a missing header is fine here. A header naming an unknown version is a
	400, which is the one MUST the legacy revision puts on the server.
	"""
	header_version = header(headers, HEADER_PROTOCOL_VERSION)
	if header_version and header_version not in SUPPORTED_VERSIONS:
		raise unsupported_version(header_version)


def header(headers, key: str) -> str | None:
	"""One request header, or None. Header lookup is case-insensitive."""
	try:
		value = headers.get(key)
	except AttributeError:
		return None

	return value.strip() if isinstance(value, str) and value.strip() else None


def header_mismatch(message: str) -> RpcError:
	return RpcError(HEADER_MISMATCH, f"HeaderMismatch: {message}", http_status=400)


def unsupported_version(requested) -> RpcError:
	return RpcError(
		UNSUPPORTED_PROTOCOL_VERSION,
		"Unsupported protocol version",
		data={"supported": list(SUPPORTED_VERSIONS), "requested": requested},
		http_status=400,
	)


def unknown_method_message(method, modern: bool) -> str:
	"""Say why, when the method exists in the other era."""
	if modern and method in LEGACY_METHODS:
		return f"Method not found: {method} was removed in {MODERN_VERSION}"
	if not modern and method in MODERN_METHODS:
		return f"Method not found: {method} needs the {MODERN_VERSION} per-request _meta"

	return f"Method not found: {method}"


def result(request_id, payload: dict, modern: bool = False) -> dict:
	"""Wrap one handler result. Modern results carry resultType and serverInfo."""
	if modern:
		meta = dict(payload.get("_meta") or {})
		meta[META_SERVER_INFO] = server_info()
		payload = {**payload, "resultType": "complete", "_meta": meta}

	return {"jsonrpc": "2.0", "id": request_id, "result": payload}


def error(request_id, code: int, message: str, data: dict | None = None) -> dict:
	body = {"code": code, "message": message}
	if data is not None:
		body["data"] = data

	return {"jsonrpc": "2.0", "id": request_id, "error": body}


def server_info() -> dict:
	return {"name": "sketch", "version": sketch.__version__}


def handle_initialize(params: dict, modern: bool) -> dict:
	"""Legacy only. Always answers `LEGACY_VERSION`, whatever was requested.

	See "Version negotiation" in the module docstring for why.
	"""
	return {
		"protocolVersion": LEGACY_VERSION,
		"capabilities": CAPABILITIES,
		"serverInfo": server_info(),
		"instructions": INSTRUCTIONS,
	}


def handle_discover(params: dict, modern: bool) -> dict:
	"""Modern only, and required there. A full DiscoverResult.

	`resultType` and `_meta.serverInfo` are added by `result()`.
	"""
	return {
		"supportedVersions": list(SUPPORTED_VERSIONS),
		"capabilities": CAPABILITIES,
		"instructions": INSTRUCTIONS,
		"ttlMs": CACHE_TTL_MS,
		"cacheScope": CACHE_SCOPE,
	}


def cached(payload: dict, modern: bool) -> dict:
	"""Add the modern caching fields. Every list here is the same for everyone."""
	if modern:
		payload["ttlMs"] = CACHE_TTL_MS
		payload["cacheScope"] = CACHE_SCOPE

	return payload


def handle_tools_list(params: dict, modern: bool) -> dict:
	return cached(
		{
			"tools": [
				{
					"name": tool.name,
					"description": tool.description,
					"inputSchema": tool.parameters,
					"annotations": surface.annotations(tool.name),
					**({"outputSchema": tool.output_schema} if tool.output_schema else {}),
				}
				for tool in surface.TOOLS.values()
			]
		},
		modern,
	)


def skill_call(fn, *args):
	"""Run a skills lookup. An unknown skill or file is -32602, as SEP-2640 says."""
	try:
		return fn(*args)
	except skills.UnknownSkill as e:
		raise RpcError(-32602, str(e)) from e


def handle_skills_list(params: dict, modern: bool) -> dict:
	"""Every skill in one page: seven entries need no cursor."""
	return cached({"skills": skills.catalog()}, modern)


def handle_skills_get(params: dict, modern: bool) -> dict:
	return cached({"skill": skill_call(skills.get, params.get("uri"))}, modern)


def handle_resources_list(params: dict, modern: bool) -> dict:
	return cached({"resources": skills.resource_list()}, modern)


def handle_resources_read(params: dict, modern: bool) -> dict:
	return cached({"contents": [skill_call(skills.read, params.get("uri"))]}, modern)


def handle_tools_call(params: dict, modern: bool) -> dict:
	name = params.get("name")
	if not isinstance(name, str) or name not in surface.TOOLS:
		raise RpcError(-32602, f"Unknown tool: {name}")
	arguments = params.get("arguments", {})
	if not isinstance(arguments, dict):
		raise RpcError(-32602, "arguments must be an object")

	return surface.call_tool(name, arguments)


#: The methods both eras share.
SHARED_METHODS = {
	"tools/list": handle_tools_list,
	"tools/call": handle_tools_call,
	"skills/list": handle_skills_list,
	"skills/get": handle_skills_get,
	"resources/list": handle_resources_list,
	"resources/read": handle_resources_read,
}

LEGACY_METHODS = {
	"initialize": handle_initialize,
	"ping": lambda params, modern: {},
	**SHARED_METHODS,
}

MODERN_METHODS = {
	"server/discover": handle_discover,
	**SHARED_METHODS,
}
