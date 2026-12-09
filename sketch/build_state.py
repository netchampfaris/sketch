# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Is an agent building this Prototype right now?

A Prototype that does not open looks the same mid-build and broken, so the
Viewer asks the server which it is. `building()` is true when the agent touched
this Prototype in the last `QUIET_SECONDS` and the owner's agent has not committed
or restored a version since.

A touch is any MCP tool call that names the Prototype, read or write
(`sketch.mcp.tools.reachable` is the one seat every such call resolves
through). Every agent file write is one of those calls. The owner's agent
committing or restoring a version clears the touch (`sketch.mcp.tools`), so a
finished request settles at once. The App's own commits (Make default and the rest)
and an invited editor's commit leave it alone.

The time lives in the cache, keyed by the Prototype's name, never in a row:
it is written on every tool call, and a lost cache only means one quiet
period reads as settled.
"""

import time

import frappe

#: How long after the agent's last touch the Viewer stops calling it building.
QUIET_SECONDS = 90


def _key(name: str) -> str:
	return f"sketch:touched:{name}"


def touch(name: str, at: float | None = None) -> None:
	"""Record that the agent touched `name` now (or at `at`, a Unix time, for tests)."""
	when = time.time() if at is None else at
	ttl = max(1, int(when + QUIET_SECONDS - time.time()) + 1)
	frappe.cache.set_value(_key(name), when, expires_in_sec=ttl)


def settle(name: str) -> None:
	"""The agent committed: whatever it touched before is done."""
	frappe.cache.delete_value(_key(name))


def building(name: str) -> bool:
	"""True while the last touch is younger than QUIET_SECONDS."""
	at = frappe.cache.get_value(_key(name))
	try:
		return time.time() - float(at) < QUIET_SECONDS
	except (TypeError, ValueError):
		return False
