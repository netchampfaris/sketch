# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""/u/<username>: a Prototype link trimmed back to its owner.

Someone who cuts /u/<username>/<slug> back to /u/<username>/ is asking "what
else did this person make". There is no profile page, so the address sends
them to the place that already answers that:

    the reader is <username>                       -> /, their own prototypes
    <username> has at least one public Prototype   -> /feed?owner=<username>
    otherwise (none public, or no such user)       -> False, so Frappe answers 404

The last two cases answer alike on purpose: a stranger must not learn whether
a GitHub user is on Sketch from a 404 that differs from a 404. The reader's own
address is the one exception, and it only tells them about themselves.

The username matches the way the Viewer's does (`prototype.resolve_public`):
the database's collation decides, so case does not matter. The feed filters on
the exact stored username, so the redirect carries that one, not the typed one.
"""

from urllib.parse import quote

import frappe
from frappe.website.page_renderers.base_renderer import BaseRenderer


class ProfileLinkRenderer(BaseRenderer):
	"""Redirects /u/<username> and /u/<username>/ (the trailing slash is stripped before this runs)."""

	def __init__(self, path=None, http_status_code=None):
		super().__init__(path=path, http_status_code=http_status_code)
		self.location = ""

	def can_render(self) -> bool:
		parts = self.path.split("/")
		if len(parts) != 2 or parts[0] != "u" or not parts[1]:
			return False

		# The answer depends on who is asking, so neither the redirect nor a Guest's 404 may be cached.
		frappe.local.no_cache = True
		self.location = destination(parts[1], frappe.session.user)
		return bool(self.location)

	def render(self):
		from sketch import visits

		visits.track("profile")
		return self.build_response("", 302, {"Location": self.location, "Cache-Control": "no-store"})


def destination(username: str, reader: str) -> str:
	"""Where /u/<username> sends this reader, or "" for a 404."""
	user, stored = frappe.db.get_value("User", {"username": username}, ["name", "username"]) or (None, None)
	if not user:
		return ""

	if reader != "Guest" and reader == user:
		return "/"

	if not frappe.db.exists("Sketch Prototype", {"owner": user, "is_public": 1}):
		return ""

	return f"/feed?owner={quote(stored)}"
