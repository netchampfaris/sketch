# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Desk report: who comes, from where, who comes back, and what gets viewed.

One flat table in groups, every number from `sketch.analytics`, the same ones
`bench sketch-funnel` prints. Each row is a name and up to three numbers; the
column labels say what the numbers are in the general case, and `Detail` says
it per row where a group reads differently.

Visits, sources and unique guests count from the day `sketch.visits` landed.
Prototype counts per person read Prototype rows, so they answer for every
account. Accounts from before sources were recorded are `unknown`.
"""

import frappe
from frappe import _

from sketch import analytics


def execute(filters=None):
	frappe.only_for("System Manager")
	filters = filters or {}
	days = window(filters)
	source = (filters.get("source") or "").strip().lower() or None
	since = analytics.since_days(days)
	return columns(), rows(since, source)


def rows(since: str, source: str | None) -> list:
	data = []

	def add(group, item, value=None, second=None, third=None, detail=""):
		data.append(
			{
				"group": _(group),
				"item": item,
				"value": value,
				"second": second,
				"third": third,
				"detail": detail,
			}
		)

	visits = analytics.traffic(since)
	add(
		"Visitors",
		_("Unique visitors"),
		visits["guests"] + visits["signed_in"],
		detail=_("guests + signed in"),
	)
	add("Visitors", _("Guests"), visits["guests"])
	add("Visitors", _("Signed in"), visits["signed_in"])
	for page, loads, people in visits["pages"]:
		add("Pages", page, people, loads, detail=_("visitors, loads"))
	for name, loads, people in visits["devices"]:
		add("Devices", name or "-", people, loads, detail=_("visitors, loads"))

	for row in analytics.sources(since):
		add(
			"Sources",
			row["source"],
			row["visitors"],
			row["signed_up"],
			row["prototype"],
			_("visitors, signed up, made a prototype"),
		)

	use = analytics.repeat_use(since, source)
	for label, key in (
		("Signed up", "users"),
		("1 prototype", "prototypes_1"),
		("2 prototypes", "prototypes_2"),
		("3+ prototypes", "prototypes_3"),
		("Active on 2+ days", "active_days_2"),
		("Back within 7 days of signup", "back_in_7d"),
	):
		add("Repeat use", _(label), use[key], detail=_("people who signed up in the window"))

	seen = analytics.viewing(since)
	add("Viewing", _("Opens by the owner"), seen["owner"])
	add("Viewing", _("Opens by others signed in"), seen["others"])
	add("Viewing", _("Opens by guests"), seen["guests"])
	add("Viewing", _("Unique viewers, not the owner"), seen["viewers"])
	for row in analytics.top_viewed(since):
		add("Most viewed", row.title, row.opens, row.viewers, detail=row.url)
	for referrer, opens in analytics.outside_views(since):
		add("Viewed from other sites", referrer, opens)

	found = analytics.setup(since)
	middle = analytics.median(found["minutes"])
	add("Agent setup", _("Token minted, never connected"), found["stalled"])
	add(
		"Agent setup",
		_("Minutes from token to first agent (median)"),
		middle,
		detail=_("{0} people").format(len(found["minutes"])),
	)
	for client, people in found["clients"]:
		add("Agent apps", client, people, detail=_("people"))
	return data


def columns() -> list:
	return [
		{"fieldname": "group", "label": _("Group"), "fieldtype": "Data", "width": 160},
		{"fieldname": "item", "label": _("Item"), "fieldtype": "Data", "width": 260},
		{"fieldname": "value", "label": _("Count"), "fieldtype": "Float", "precision": 0, "width": 90},
		{"fieldname": "second", "label": _("Count 2"), "fieldtype": "Int", "width": 90},
		{"fieldname": "third", "label": _("Count 3"), "fieldtype": "Int", "width": 90},
		{"fieldname": "detail", "label": _("Detail"), "fieldtype": "Data", "width": 260},
	]


def window(filters) -> int:
	"""The `days` filter, 30 when Desk sent none. 0 is a real window: since now."""
	days = (filters or {}).get("days")
	return 30 if days is None else int(days)
