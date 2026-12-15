# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Give a username to every Prototype owner who has none.

Every Prototype link is `/u/<username>/<slug>`. An owner without a username got
`/u/None/<slug>` or `/u//<slug>`, which are 404s. New Prototypes now fill the
username in first (`SketchPrototype.before_insert`); this does the same for the
ones made before. A username that is set is never changed.
"""

import frappe

from sketch.user_hooks import ensure_username


def execute():
	owners = frappe.get_all("Sketch Prototype", pluck="owner", distinct=True)
	for owner in owners:
		ensure_username(owner)
