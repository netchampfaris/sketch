# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""The read side of product analytics. Every number Sketch reports comes from
here.

`sketch.events` writes. This module counts. They are split because several
callers ask the same questions and none of them should hold its own copy of a
query: the `sketch-funnel` bench command, and the three Desk reports under
`sketch/sketch/report/` (Funnel, Agent Activity, Traffic).

**The funnel needs no event history.** Five of its six steps are states Sketch
already stored: a role, a token row, a `last_used` stamp, a Prototype row, a
version row. So the funnel answers for every user who ever signed up, including
all of them from before `Sketch Event` existed. Only "a check that passed"
reads the event table, and that row counts from the day analytics landed.

**Visits, sources and Viewer splits** read `visit` and `viewer_open` rows
(`sketch.visits`), so they start on the day visits landed. Accounts from before
then have the source `unknown`.

**Activity is the opposite.** Auth failures, tool calls, check outcomes and
Viewer opens are moments, not states, so they fill up from the day
`sketch.events` landed and never answer for a day before it.

The cohort is fetched into Python and the steps are counted against it in
memory. That is the readable shape and it holds while Sketch has hundreds of
users, not millions. A beta with tens of accounts is the case this is written
for.
"""

import frappe

from sketch import events

#: The role every Sketch account holds. It is what makes a User a Sketch user
#: rather than an Administrator or a system account.
ROLE = "Sketch User"

#: The `since` value that means "no lower bound". Older than any Frappe row.
DAWN = "1900-01-01 00:00:00"

#: The source of an account made before `User.sketch_source` existed, or of a
#: visitor whose first touch was lost.
UNKNOWN = "unknown"

#: An account's source, `unknown` when it signed up before the field existed.
SOURCE_SQL = f"COALESCE(NULLIF(u.sketch_source, ''), '{UNKNOWN}')"

#: A visit row's first-touch source, `unknown` when the visitor's was lost.
VISIT_SOURCE_SQL = f"COALESCE(NULLIF(source, ''), '{UNKNOWN}')"

#: The funnel, top to bottom. Each row is counted on its own, against the same
#: cohort, so a lower number can be larger than the one above it. Two real cases
#: do that, and neither is a bug: the SPA creates a Prototype without any agent,
#: so "wrote a prototype" can beat "agent connected"; and "visited" and "a check
#: that passed" read the event table, which started later than every other row
#: here. "visited" counts unique visitors, signed in or not, from the day
#: `sketch.visits` landed, so on an all-time window it is below "signed in".
STEPS = (
	("visited", "visitors"),
	("signed in", "users"),
	("token minted", "token"),
	("agent connected", "connected"),
	("wrote a prototype", "prototype"),
	("committed a version", "committed"),
	("a check that passed", "checked"),
)

#: How each recorded event is named in the activity report, and the order the
#: groups are printed in. An event missing from here still shows, under its own
#: raw name, so a new event is visible before this line is updated.
GROUPS = (
	(events.TOOL_CALL, "Tool call"),
	(events.CHECK, "Check"),
	(events.AUTH_FAILED, "Auth failure"),
	(events.VIEWER_OPEN, "Viewer open"),
	(events.AGENT_CONNECTED, "Agent connected"),
	(events.VISIT, "Visit"),
	(events.SIGNED_UP, "Signed up"),
	(events.PROTOTYPE_CREATED, "Prototype created"),
	(events.VERSION_COMMITTED, "Version committed"),
)


def since_days(days: int) -> str:
	"""The timestamp `days` ago, as the queries below want it."""
	from frappe.utils import add_days, now_datetime

	return add_days(now_datetime(), -int(days or 0))


def funnel(since: str, source: str | None = None) -> dict:
	"""Count one cohort through every step. `since` filters on signup date, and
	on visit date for "visited". `source` keeps the people who first came from
	it (`unknown` for accounts older than the source field)."""
	users = cohort(since, source)
	if not users:
		return dict.fromkeys([key for _, key in STEPS], 0) | {"visitors": visitors(since, source)}

	tokens = {
		row.user: row.last_used
		for row in frappe.get_all(
			"Sketch Token", filters={"user": ("in", users)}, fields=["user", "last_used"]
		)
	}
	prototypes = frappe.get_all(
		"Sketch Prototype", filters={"owner": ("in", users)}, fields=["name", "owner"]
	)
	owner_of = {row.name: row.owner for row in prototypes}
	versioned = frappe.get_all(
		"Sketch Prototype Version",
		filters={"prototype": ("in", list(owner_of))} if owner_of else {"prototype": ("in", [""])},
		pluck="prototype",
		distinct=True,
	)
	passed = frappe.get_all(
		"Sketch Event",
		filters={"event": events.CHECK, "ok": 1, "user": ("in", users)},
		pluck="user",
		distinct=True,
	)
	return {
		"visitors": visitors(since, source),
		"users": len(users),
		"token": len(tokens),
		"connected": len([1 for stamp in tokens.values() if stamp]),
		"prototype": len({row.owner for row in prototypes}),
		"committed": len({owner_of[name] for name in versioned}),
		"checked": len(set(passed)),
	}


def cohort(since: str, source: str | None = None) -> list:
	"""Every enabled account that holds the Sketch role, created since `since`.

	The role and not the presence of a token: a user who never opened Settings
	has no token row, and they are the top of the funnel, not outside it.

	`Has Role` is a child table of User, so this is one join and not two reads.
	"""
	return list(signups(since, source))


def signups(since: str, source: str | None = None) -> dict:
	"""{user: (signup time, source)} for the cohort `cohort` describes."""
	rows = frappe.db.sql(
		f"""
		SELECT u.name, u.creation, {SOURCE_SQL} AS source
		FROM `tabUser` u
		JOIN `tabHas Role` r ON r.parent = u.name AND r.parenttype = 'User'
		WHERE r.role = %(role)s AND u.enabled = 1 AND u.creation >= %(since)s
		""",
		{"role": ROLE, "since": since},
	)
	return {name: (created, found) for name, created, found in rows if not source or found == source}


def visitors(since: str, source: str | None = None) -> int:
	"""Unique visitors, signed in or not, since `since`. Counts from the day
	`sketch.visits` landed."""
	return frappe.db.sql(
		f"""
		SELECT COUNT(DISTINCT visitor) FROM `tabSketch Event`
		WHERE event = %(event)s AND creation >= %(since)s {_source_clause(source)}
		""",
		{"event": events.VISIT, "since": since, "source": source},
	)[0][0]


def sources(since: str) -> list:
	"""Per first-touch source: unique visitors, signups, and people who wrote a
	prototype. Busiest first. Signups count by signup date, visitors by visit date."""
	seen = dict(
		frappe.db.sql(
			f"""
			SELECT {VISIT_SOURCE_SQL}, COUNT(DISTINCT visitor) FROM `tabSketch Event`
			WHERE event = %(event)s AND creation >= %(since)s GROUP BY 1
			""",
			{"event": events.VISIT, "since": since},
		)
	)
	people = signups(since)
	makers = set(
		frappe.get_all(
			"Sketch Prototype", filters={"owner": ("in", list(people) or [""])}, pluck="owner", distinct=True
		)
	)
	rows = {}
	for name in set(seen) | {found for _, found in people.values()}:
		rows[name] = {"source": name, "visitors": int(seen.get(name, 0)), "signed_up": 0, "prototype": 0}
	for user, (_, found) in people.items():
		rows[found]["signed_up"] += 1
		rows[found]["prototype"] += user in makers
	return sorted(rows.values(), key=lambda row: (-row["visitors"], -row["signed_up"], row["source"]))


def repeat_use(since: str, source: str | None = None) -> dict:
	"""Who used Sketch more than once, for the cohort that signed up since `since`.

	- `prototypes_1`, `prototypes_2`, `prototypes_3`: people with 1, 2, 3+
	  Prototypes. Reads Prototype rows, so it answers for every account.
	- `active_days_2`: people active on 2+ different days. Active is a version
	  row (every commit, restore and creation, for every account), a tool call,
	  or opening their own Prototype (both from the day analytics landed).
	- `back_in_7d`: people active on a day after their signup day, within 7 days.
	"""
	people = signups(since, source)
	result = {
		"users": len(people),
		"prototypes_1": 0,
		"prototypes_2": 0,
		"prototypes_3": 0,
		"active_days_2": 0,
		"back_in_7d": 0,
	}
	if not people:
		return result

	users = tuple(people)
	for (count,) in frappe.db.sql(
		"SELECT COUNT(*) FROM `tabSketch Prototype` WHERE owner IN %(users)s GROUP BY owner", {"users": users}
	):
		result[f"prototypes_{min(int(count), 3)}"] += 1

	days = active_days(users)
	for user, (created, _) in people.items():
		found = days.get(user, set())
		start = created.date()
		result["active_days_2"] += len(found) >= 2
		result["back_in_7d"] += any(0 < (day - start).days <= 7 for day in found)
	return result


def active_days(users: tuple) -> dict:
	"""{user: {date, ...}} of the days each user did something with Sketch."""
	rows = frappe.db.sql(
		"""
		SELECT p.owner, DATE(v.creation)
		FROM `tabSketch Prototype Version` v
		JOIN `tabSketch Prototype` p ON p.name = v.prototype
		WHERE p.owner IN %(users)s
		GROUP BY 1, 2
		UNION
		SELECT user, DATE(creation)
		FROM `tabSketch Event`
		WHERE user IN %(users)s
			AND (event IN %(work)s OR (event = %(viewer)s AND detail = 'owner'))
		GROUP BY 1, 2
		""",
		{
			"users": users,
			"work": (events.TOOL_CALL, events.VERSION_COMMITTED),
			"viewer": events.VIEWER_OPEN,
		},
	)
	days = {}
	for user, day in rows:
		days.setdefault(user, set()).add(day)
	return days


def viewing(since: str) -> dict:
	"""Viewer opens since `since`, by who opened: the owner, someone else signed
	in, or a guest; and unique non-owner viewers. Link-preview bots and checks
	are not counted. Unique guests need the visitor id, so they count from the
	day `sketch.visits` landed."""
	row = frappe.db.sql(
		"""
		SELECT
			SUM(detail = 'owner'),
			SUM(detail = 'public' AND user IS NOT NULL),
			SUM(detail = 'public' AND user IS NULL),
			COUNT(DISTINCT CASE WHEN detail = 'public' THEN user END),
			COUNT(DISTINCT CASE WHEN detail = 'public' AND user IS NULL THEN visitor END)
		FROM `tabSketch Event`
		WHERE event = %(event)s AND creation >= %(since)s
		""",
		{"event": events.VIEWER_OPEN, "since": since},
	)[0]
	owner, others, guests, signed_in_viewers, guest_viewers = (int(value or 0) for value in row)
	return {
		"owner": owner,
		"others": others,
		"guests": guests,
		"viewers": signed_in_viewers + guest_viewers,
	}


def top_viewed(since: str, limit: int = 10) -> list:
	"""The public Prototypes most opened by people other than their owner."""
	return frappe.db.sql(
		"""
		SELECT p.title, CONCAT('/u/', u.username, '/', p.slug) AS url,
			COUNT(*) AS opens, COUNT(DISTINCT COALESCE(e.user, e.visitor)) AS viewers
		FROM `tabSketch Event` e
		JOIN `tabSketch Prototype` p ON p.name = e.prototype
		JOIN `tabUser` u ON u.name = p.owner
		WHERE e.event = %(event)s AND e.detail = 'public' AND p.is_public = 1 AND e.creation >= %(since)s
		GROUP BY p.name, p.title, u.username, p.slug
		ORDER BY opens DESC, p.title
		LIMIT %(limit)s
		""",
		{"event": events.VIEWER_OPEN, "since": since, "limit": int(limit)},
		as_dict=True,
	)


def outside_views(since: str) -> list:
	"""(referrer, opens) for non-owner Viewer opens that came from another site."""
	return frappe.db.sql(
		"""
		SELECT referrer, COUNT(*) FROM `tabSketch Event`
		WHERE event = %(event)s AND detail = 'public' AND referrer IS NOT NULL AND creation >= %(since)s
		GROUP BY referrer ORDER BY 2 DESC, referrer
		""",
		{"event": events.VIEWER_OPEN, "since": since},
	)


def traffic(since: str) -> dict:
	"""Visits since `since`: by page kind and by device, each as (name, loads,
	unique visitors), plus signed-in against guest visitors."""

	def grouped(column: str) -> list:
		return frappe.db.sql(
			f"""
			SELECT {column}, COUNT(*), COUNT(DISTINCT visitor) FROM `tabSketch Event`
			WHERE event = %(event)s AND creation >= %(since)s
			GROUP BY 1 ORDER BY 3 DESC, 1
			""",
			{"event": events.VISIT, "since": since},
		)

	guests, signed_in = frappe.db.sql(
		"""
		SELECT COUNT(DISTINCT CASE WHEN user IS NULL THEN visitor END),
			COUNT(DISTINCT CASE WHEN user IS NOT NULL THEN visitor END)
		FROM `tabSketch Event` WHERE event = %(event)s AND creation >= %(since)s
		""",
		{"event": events.VISIT, "since": since},
	)[0]
	return {
		"pages": grouped("detail"),
		"devices": grouped("device"),
		"guests": int(guests or 0),
		"signed_in": int(signed_in or 0),
	}


def setup(since: str) -> dict:
	"""Where agent setup stalls, for the cohort that signed up since `since`.

	- `stalled`: a token minted, no agent ever connected.
	- `clients`: (agent app, people) from `Sketch Agent`, which names the app a
	  client gave in MCP `initialize`.
	- `minutes`: per person, minutes from minting the token to the first agent
	  call `Sketch Agent` saw. Sorted. A token regenerated after the first
	  connection gives no number.
	"""
	users = cohort(since)
	if not users:
		return {"stalled": 0, "clients": [], "minutes": []}

	tokens = frappe.get_all(
		"Sketch Token", filters={"user": ("in", users)}, fields=["user", "creation", "last_used"]
	)
	agents = frappe.get_all(
		"Sketch Agent", filters={"user": ("in", users)}, fields=["user", "client", "first_seen"]
	)
	first = {}
	for row in agents:
		if row.first_seen and (row.user not in first or row.first_seen < first[row.user]):
			first[row.user] = row.first_seen
	clients = {}
	for row in agents:
		clients.setdefault(row.client or "unnamed", set()).add(row.user)

	minutes = sorted(
		int((first[row.user] - row.creation).total_seconds() // 60)
		for row in tokens
		if row.user in first and first[row.user] >= row.creation
	)
	return {
		"stalled": len([1 for row in tokens if not row.last_used]),
		"clients": sorted(
			((name, len(people)) for name, people in clients.items()), key=lambda item: (-item[1], item[0])
		),
		"minutes": minutes,
	}


def median(values: list):
	"""The middle value of a sorted list, or None for an empty one."""
	if not values:
		return None
	middle = len(values) // 2
	return values[middle] if len(values) % 2 else (values[middle - 1] + values[middle]) / 2


def _source_clause(source: str | None) -> str:
	if not source:
		return ""
	return f"AND {VISIT_SOURCE_SQL} = %(source)s"


def activity(since: str) -> list:
	"""Every recorded event since `since`, grouped by name and discriminator.

	One query for the whole activity report. `not_ok` is meaningful for every
	group, not only for tool calls: a `compile-failed` check and an
	`invalid_token` request are both recorded with `ok = 0`, so the column reads
	the same way everywhere.

	Groups come out in `GROUPS` order, and each group's rows come out busiest
	first. An event `GROUPS` does not name sorts last, under its own raw name,
	so a newly recorded event is visible without touching this module.
	"""
	rows = frappe.db.sql(
		"""
		SELECT event, detail, COUNT(*) AS n, SUM(1 - ok) AS not_ok
		FROM `tabSketch Event`
		WHERE creation >= %(since)s
		GROUP BY event, detail
		""",
		{"since": since},
		as_dict=True,
	)
	label_of = dict(GROUPS)
	order = {name: index for index, (name, _) in enumerate(GROUPS)}
	rows.sort(key=lambda row: (order.get(row.event, len(order)), -row.n))
	return [
		{
			"group": label_of.get(row.event, row.event),
			"item": row.detail or "-",
			"count": int(row.n),
			"not_ok": int(row.not_ok or 0),
		}
		for row in rows
	]


def breakdown(event: str, since: str) -> list:
	"""(detail, count) for one event, biggest first. The text report uses it."""
	return [(row["item"], str(row["count"])) for row in activity(since) if row["group"] == _label(event)]


def tool_calls(since: str) -> list:
	"""(tool, "N, M failed") per tool, busiest first. The text report uses it."""
	return [
		(row["item"], f"{row['count']}, {row['not_ok']} failed")
		for row in activity(since)
		if row["group"] == _label(events.TOOL_CALL)
	]


def _label(event: str) -> str:
	return dict(GROUPS).get(event, event)
