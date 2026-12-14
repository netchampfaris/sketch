# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Which agent apps use a person's Sketch, and when each last did.

One token serves every agent a person connects, so the token alone cannot say
which one called. MCP can: a client names itself in `initialize`, as
`params.clientInfo.name` and `.version`. A `Sketch Agent` row keeps that, one
per (user, client name), with `first_seen` and `last_used`. Settings > Agents
lists the rows.

**Keeping `last_used` current.** Only `initialize` carries the name, and the
requests after it do not. `/mcp` is stateless and issues no `Mcp-Session-Id`
(`sketch.mcp.rpc`), so there is no session to hang the name on, and adding one
would change the protocol contract every client relies on. So `initialize`
also remembers the name under the request's `User-Agent`, per user, and a later
request finds its client by that header. A request whose header was never seen
on an `initialize` falls back to the last client that initialized with this
user's token. A modern-era request that names its client in `_meta` is read
directly.

What is stored is the client's name, its version and two times. Never an IP,
never the `User-Agent` itself: the cache key carries a hash of it.

Like `sketch.auth._stamp_last_used`, a row write happens at most once a minute
per row, and nothing here may fail the agent's request.
"""

import hashlib
import json
import re

import frappe
from frappe.utils import now_datetime, pretty_date, time_diff_in_seconds

DOCTYPE = "Sketch Agent"

#: Refresh a row's `last_used` only when the stored value is older than this.
REFRESH_INTERVAL_SECONDS = 60

#: A token can send any name it likes, so one person's rows are capped. A real
#: person connects a handful of apps; past this a new name is not recorded.
MAX_PER_USER = 50

#: Longer names and versions are cut. Both come from the client, unchecked.
NAME_MAX = 64
VERSION_MAX = 32

#: How long the `User-Agent` and last-client hints live in the cache. A client
#: initializes at the start of every session, so a hint is renewed long before.
HINT_TTL_SECONDS = 30 * 24 * 3600

#: Where a modern-era (`2026-07-28`) request may name its client, beside the
#: version and capabilities keys `sketch.mcp.rpc` already reads.
META_CLIENT_INFO = "io.modelcontextprotocol/clientInfo"

CONTROL_CHARACTERS = re.compile(r"[\x00-\x1f\x7f]")


def observe_request(user: str, request) -> None:
	"""`observe` for the live request. Never raises, even on a request without a body."""
	try:
		body, user_agent = request.get_data(), request.headers.get("User-Agent")
	except Exception:
		return
	observe(user, body, user_agent)


def observe(user: str, body: bytes | str | None, user_agent: str | None) -> None:
	"""Note that `user`'s token just made this `/mcp` request. Never raises."""
	try:
		name, version = _named_client(body)
		if name:
			_remember(user, user_agent, name)
		else:
			name = _recall(user, user_agent)
		if name:
			_stamp(user, name, version)
	except Exception:
		frappe.logger("sketch.agents").warning("could not record the agent client", exc_info=True)


def rows(user: str, token_last_used=None) -> list[dict]:
	"""The person's agents, most recent first, for Settings.

	A token used before this table existed has `last_used` but no rows. That
	connection is real, so it shows as one unnamed row (`client` None) until a
	named client arrives.
	"""
	found = frappe.get_all(
		DOCTYPE,
		filters={"user": user},
		fields=["client", "last_used"],
		order_by="last_used desc",
		ignore_permissions=True,
	)
	if not found and token_last_used:
		found = [frappe._dict(client=None, last_used=token_last_used)]

	return [
		{
			"client": row.client,
			"last_used": str(row.last_used),
			"last_used_pretty": pretty_date(row.last_used),
		}
		for row in found
	]


def clear(user: str) -> None:
	"""Forget every agent of this user. Regenerate calls it: the old token is dead."""
	frappe.db.delete(DOCTYPE, {"user": user})
	frappe.cache.delete_keys(_hint_prefix(user))


def move(old: str, new: str) -> None:
	"""Give `old`'s agents to `new`, on a user rename. A client `new` already has keeps its own row."""
	held = set(frappe.get_all(DOCTYPE, filters={"user": new}, pluck="client"))
	clash = [
		row.name
		for row in frappe.get_all(DOCTYPE, filters={"user": old}, fields=["name", "client"])
		if row.client in held
	]
	if clash:
		frappe.db.delete(DOCTYPE, {"name": ["in", clash]})
	frappe.db.set_value(DOCTYPE, {"user": old}, "user", new, update_modified=False)
	frappe.cache.delete_keys(_hint_prefix(old))


def on_user_trash(doc, method=None) -> None:
	"""A deleted user's agents go with them, so an account made later on the same email starts empty."""
	clear(doc.name)


def _named_client(body) -> tuple[str | None, str | None]:
	"""The client name and version this message states, or (None, None)."""
	try:
		message = json.loads(body or "null")
	except ValueError:
		return None, None
	if not isinstance(message, dict) or not isinstance(message.get("params"), dict):
		return None, None

	params = message["params"]
	info = params.get("clientInfo") if message.get("method") == "initialize" else None
	if info is None and isinstance(params.get("_meta"), dict):
		info = params["_meta"].get(META_CLIENT_INFO)
	if not isinstance(info, dict):
		return None, None

	return _clean(info.get("name"), NAME_MAX), _clean(info.get("version"), VERSION_MAX)


def _stamp(user: str, client: str, version: str | None) -> None:
	"""Create the row, or move its `last_used`, at most once a minute."""
	now = now_datetime()
	row = frappe.db.get_value(
		DOCTYPE, {"user": user, "client": client}, ["name", "last_used", "version"], as_dict=True
	)
	if row:
		fresh = time_diff_in_seconds(now, row.last_used) < REFRESH_INTERVAL_SECONDS
		if fresh and version in (None, row.version):
			return
		values = {"last_used": now}
		if version:
			values["version"] = version
		frappe.db.set_value(DOCTYPE, row.name, values, update_modified=False)
	else:
		if frappe.db.count(DOCTYPE, {"user": user}) >= MAX_PER_USER:
			return
		frappe.get_doc(
			doctype=DOCTYPE, user=user, client=client, version=version, first_seen=now, last_used=now
		).insert(ignore_permissions=True)

	# Safe for the same reason as `sketch.auth._stamp_last_used`: this runs in
	# the auth hook, before any Sketch work opens the transaction.
	frappe.db.commit()


def _remember(user: str, user_agent: str | None, client: str) -> None:
	if user_agent:
		frappe.cache.set_value(_ua_key(user, user_agent), client, expires_in_sec=HINT_TTL_SECONDS)
	frappe.cache.set_value(_last_key(user), client, expires_in_sec=HINT_TTL_SECONDS)


def _recall(user: str, user_agent: str | None) -> str | None:
	if user_agent:
		client = frappe.cache.get_value(_ua_key(user, user_agent))
		if client:
			return client
	return frappe.cache.get_value(_last_key(user))


def _hint_prefix(user: str) -> str:
	return f"sketch-agent|{user}|"


def _ua_key(user: str, user_agent: str) -> str:
	return _hint_prefix(user) + "ua|" + hashlib.sha256(user_agent.encode()).hexdigest()[:32]


def _last_key(user: str) -> str:
	return _hint_prefix(user) + "last"


def _clean(value, limit: int) -> str | None:
	"""A client-sent string, without control characters, cut to `limit`. None when empty."""
	if not isinstance(value, str):
		return None
	value = CONTROL_CHARACTERS.sub("", value).strip()[:limit].strip()
	return value or None
