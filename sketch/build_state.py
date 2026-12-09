# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Is an agent building this Prototype right now?

A Prototype that does not open looks the same mid-build and broken, so the
Viewer asks the server which it is. "building" means the agent touched this
Prototype in the last `QUIET_SECONDS` and has not committed since; anything
else is "settled".

A touch is any MCP tool call that names the Prototype, read or write
(`sketch.mcp.tools.reachable` is the one seat every such call resolves
through). Every agent file write is one of those calls. A commit clears the
touch (`sketch.versions.commit`), so a finished request settles at once.

The time lives in the cache, keyed by the Prototype's name, never in a row:
it is written on every tool call, and a lost cache only means one quiet
period reads as settled.
"""

import time

import frappe

#: How long after the agent's last touch the Viewer stops calling it building.
QUIET_SECONDS = 90

BUILDING = "building"
SETTLED = "settled"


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


def state(name: str) -> str:
	"""BUILDING while the last touch is younger than QUIET_SECONDS, else SETTLED."""
	at = frappe.cache.get_value(_key(name))
	try:
		recent = time.time() - float(at) < QUIET_SECONDS
	except (TypeError, ValueError):
		recent = False
	return BUILDING if recent else SETTLED


def building(name: str) -> bool:
	return state(name) == BUILDING
