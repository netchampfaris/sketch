# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""`bench --site <site> sketch-funnel`: how far a Sketch user gets, as text.

One command, because one question matters during the beta: of the people who
signed in, how many ever got an agent to write something.

Every number comes from `sketch.analytics`, which the two Desk reports read
too. This module owns the terminal rendering and nothing else. Reach for it
over Desk when you want the answer in a shell, a log or a paste.
"""

import click
import frappe
from frappe.commands import get_site, pass_context

from sketch import analytics, events


@click.command("sketch-funnel")
@click.option("--days", default=7, help="The window for the recent cohort and the diagnostics.")
@click.option(
	"--source",
	default=None,
	help="Only people who first came from this source: linkedin, direct, unknown, ...",
)
@pass_context
def sketch_funnel(context, days, source):
	"""Print the Sketch signup funnel and what is failing under it."""
	site = get_site(context)
	frappe.init(site=site)
	frappe.connect()
	try:
		click.echo(report(days, source))
	finally:
		frappe.destroy()


def report(days: int, source: str | None = None) -> str:
	"""The whole report as one string. Pure read, no write."""
	since = analytics.since_days(days)
	window = f"last {days}d"
	lines = [
		"",
		f"Sketch funnel on {frappe.local.site}"
		+ (f", people who first came from {source}" if source else ""),
		"",
		f"{'':<24}{'all time':>10}{window:>10}",
	]
	all_time = analytics.funnel(analytics.DAWN, source)
	recent = analytics.funnel(since, source)
	for label, key in analytics.STEPS:
		lines.append(f"  {label:<22}{all_time[key]:>10}{recent[key]:>10}")

	lines += [
		"",
		"  Each row is counted on its own, so a lower one can be the larger number:",
		'  the SPA creates a Prototype without an agent. "visited" and the last row',
		"  read the event table and count from the day each landed; every other row",
		"  reads a state, so it answers for every account that ever signed up.",
		'  Accounts from before sources were recorded have the source "unknown".',
	]
	lines += table(
		f"Where people first came from, {window}",
		("visitors", "signed up", "prototype"),
		[
			(row["source"], row["visitors"], row["signed_up"], row["prototype"])
			for row in analytics.sources(since)
		],
	)
	lines += repeat_section(days, source)
	lines += viewing_section(since, window)
	visits = analytics.traffic(since)
	lines += table(f"Pages, {window}", ("loads", "visitors"), visits["pages"])
	lines += table(
		f"Devices, {window}",
		("loads", "visitors"),
		[(name or "-", *rest) for name, *rest in visits["devices"]],
	)
	lines.append(f"  {visits['signed_in']} visitors were signed in, {visits['guests']} were guests")
	lines += setup_section(since, window)
	lines += section(f"Why /mcp said no, {window}", analytics.breakdown(events.AUTH_FAILED, since))
	lines += section(f"Check outcomes, {window}", analytics.breakdown(events.CHECK, since))
	lines += section(f"Tool calls, {window}", analytics.tool_calls(since))
	lines.append("")
	return "\n".join(lines)


def repeat_section(days: int, source: str | None) -> list:
	"""People who used Sketch more than once, all time and for the recent cohort."""
	all_time = analytics.repeat_use(analytics.DAWN, source)
	recent = analytics.repeat_use(analytics.since_days(days), source)
	labels = (
		("1 prototype", "prototypes_1"),
		("2 prototypes", "prototypes_2"),
		("3+ prototypes", "prototypes_3"),
		("active on 2+ days", "active_days_2"),
		("back within 7 days", "back_in_7d"),
	)
	return [
		"",
		f"Repeat use, by signup{'':<6}{'all time':>10}{f'last {days}d':>10}",
		*[f"  {label:<22}{all_time[key]:>10}{recent[key]:>10}" for label, key in labels],
		"  Prototype counts read every account; active days add tool calls and",
		"  own-Viewer opens only from the day analytics landed.",
	]


def viewing_section(since: str, window: str) -> list:
	found = analytics.viewing(since)
	lines = section(
		f"Viewer opens, {window}",
		[
			("by the owner", found["owner"]),
			("by others signed in", found["others"]),
			("by guests", found["guests"]),
			("unique viewers", found["viewers"]),
		],
	)
	lines += table(
		f"Most viewed public prototypes, {window}",
		("opens", "viewers"),
		[(row.url[:58], row.opens, row.viewers) for row in analytics.top_viewed(since)],
		width=58,
	)
	lines += section(f"Viewer opens from other sites, {window}", analytics.outside_views(since))
	return lines


def setup_section(since: str, window: str) -> list:
	found = analytics.setup(since)
	minutes = found["minutes"]
	middle = analytics.median(minutes)
	rows = [
		("token, never connected", found["stalled"]),
		("token to first agent", "-" if middle is None else f"{middle:g} min median"),
	]
	return section(f"Agent setup, signed up {window}", rows) + table(
		"  Agent apps", ("people",), found["clients"]
	)


def table(title: str, headers: tuple, rows: list, width: int = 22) -> list:
	"""A titled block with several number columns."""
	if not rows:
		return ["", title, "  nothing recorded"]

	head = f"{'':<{width + 2}}" + "".join(f"{name:>11}" for name in headers)
	return ["", title, head] + [
		f"  {row[0]!s:<{width}}" + "".join(f"{value:>11}" for value in row[1:]) for row in rows
	]


def section(title: str, rows: list) -> list:
	"""One titled block. An empty block says so rather than printing a header
	over nothing."""
	if not rows:
		return ["", title, "  nothing recorded"]

	return ["", title] + [f"  {label!s:<22}{value:>10}" for label, value in rows]


commands = [sketch_funnel]
