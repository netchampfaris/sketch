# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""The read side of product analytics. Every number Sketch reports comes from
here.

`sketch.events` writes. This module counts. They are split because several
callers ask the same questions and none of them should hold its own copy of a
query: the `sketch-funnel` bench command, the Reports page (`/reports`, `sketch.api.reports`), and the three Desk reports under
`sketch/sketch/report/` (Funnel, Agent Activity, Traffic).

**The funnel needs no event history.** Five of its six steps are states Sketch
already stored: a role, a token row, a `last_used` stamp, a Prototype row, a
version row. So the funnel answers for every user who ever signed up, including
all of them from before `Sketch Event` existed. Only "a check that passed"
reads the event table, and that row counts from the day analytics landed.

**Visits, sources and Viewer splits** read `visit` and `viewer_open` rows
(`sketch.visits`), so they start on the day visits landed. Accounts from before
then have the source `unknown`.

**Sources are cleaned as they are read**, so rows stored before the rules in
`sketch.visits` still count right without rewriting them: a source that is one
of Sketch's own addresses (`visits.is_own`) reads as `unknown`, and test
traffic (`visits.TEST_SOURCES`) is left out of every count.

**Activity is the opposite.** Auth failures, tool calls, check outcomes and
Viewer opens are moments, not states, so they fill up from the day
`sketch.events` landed and never answer for a day before it.

The cohort is fetched into Python and the steps are counted against it in
memory. That is the readable shape and it holds while Sketch has hundreds of
users, not millions. A beta with tens of accounts is the case this is written
for.
"""

import frappe

from sketch import events, visits

#: The role every Sketch account holds. It is what makes a User a Sketch user
#: rather than an Administrator or a system account.
ROLE = "Sketch User"

#: The `since` value that means "no lower bound". Older than any Frappe row.
DAWN = "1900-01-01 00:00:00"

#: The source of an account made before `User.sketch_source` existed, or of a
#: visitor whose first touch was lost.
UNKNOWN = "unknown"

#: The account column that holds its first-touch source.
ACCOUNT_SOURCE = "u.sketch_source"


def source_sql(column: str = "source") -> str:
	"""A source column as the reports read it: `unknown` when it is empty (the
	visitor's first touch was lost, or the account predates the field) or one of
	Sketch's own addresses, which older rows stored as if they were a source; and
	one name for each spelling in `visits.ALIASES`."""
	own = ", ".join(frappe.db.escape(host) for host in sorted(visits.own_hosts()))
	suffixes = " ".join(
		f"OR {column} = {frappe.db.escape(suffix)} OR {column} LIKE {frappe.db.escape('%.' + suffix)}"
		for suffix in visits.OWN_SUFFIXES
	)
	aliases = " ".join(
		f"WHEN {column} = {frappe.db.escape(alias)} THEN {frappe.db.escape(name)}"
		for alias, name in sorted(visits.ALIASES.items())
	)
	return (
		f"CASE WHEN COALESCE({column}, '') = '' OR {column} IN ({own}) {suffixes} "
		f"THEN '{UNKNOWN}' {aliases} ELSE {column} END"
	)


def not_test_sql(column: str = "source") -> str:
	"""Leaves out test traffic. A NULL source is not a test."""
	tests = ", ".join(frappe.db.escape(name) for name in visits.TEST_SOURCES)
	return f"AND COALESCE({column}, '') NOT IN ({tests})"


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
	(events.SIGN_IN_CLICKED, "Sign in pressed"),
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


def signups(since: str, source: str | None = None, until: str | None = None) -> dict:
	"""{user: (signup time, source)} for the cohort `cohort` describes, signed
	up in [since, until)."""
	rows = frappe.db.sql(
		f"""
		SELECT u.name, u.creation, {source_sql(ACCOUNT_SOURCE)} AS source
		FROM `tabUser` u
		JOIN `tabHas Role` r ON r.parent = u.name AND r.parenttype = 'User'
		WHERE r.role = %(role)s AND u.enabled = 1 {_people_clause(source, until)}
		""",
		{"role": ROLE, "since": since, "until": until, "source": source},
	)
	return {name: (created, found) for name, created, found in rows}


def visitors(since: str, source: str | None = None, until: str | None = None) -> int:
	"""Unique visitors, signed in or not, in [since, until). Counts from the day
	`sketch.visits` landed."""
	return unique_visitors(events.VISIT, since, source, until)


def unique_visitors(event: str, since: str, source: str | None = None, until: str | None = None) -> int:
	"""Unique visitor ids on `event` rows in [since, until), of one first source."""
	return frappe.db.sql(
		f"""
		SELECT COUNT(DISTINCT visitor) FROM `tabSketch Event`
		WHERE event = %(event)s {_window_clause(until)} {_source_clause(source)}
		""",
		{"event": event, "since": since, "until": until, "source": source},
	)[0][0]


def sources(since: str, until: str | None = None) -> list:
	"""Per first-touch source: unique visitors, visitors who pressed Sign in,
	signups, and people who wrote a prototype. Busiest first. Signups count by
	signup date, visitors and presses by their own date."""

	def per_source(event: str) -> dict:
		return dict(
			frappe.db.sql(
				f"""
				SELECT {source_sql()}, COUNT(DISTINCT visitor) FROM `tabSketch Event`
				WHERE event = %(event)s {_window_clause(until)} {not_test_sql()} GROUP BY 1
				""",
				{"event": event, "since": since, "until": until},
			)
		)

	seen = per_source(events.VISIT)
	pressed = per_source(events.SIGN_IN_CLICKED)
	people = signups(since, until=until)
	makers = set(
		frappe.get_all(
			"Sketch Prototype", filters={"owner": ("in", list(people) or [""])}, pluck="owner", distinct=True
		)
	)
	rows = {}
	for name in set(seen) | set(pressed) | {found for _, found in people.values()}:
		rows[name] = {
			"source": name,
			"visitors": int(seen.get(name, 0)),
			"clicked": int(pressed.get(name, 0)),
			"signed_up": 0,
			"prototype": 0,
		}
	for user, (_, found) in people.items():
		rows[found]["signed_up"] += 1
		rows[found]["prototype"] += user in makers
	return sorted(
		rows.values(),
		key=lambda row: (_last(row["source"]), -row["visitors"], -row["signed_up"], row["source"]),
	)


def _last(name: str) -> int:
	"""Where a source sorts among the rest: named ones first, then `direct`,
	then `unknown`, which says least about where a person came from."""
	return {visits.DIRECT: 1, UNKNOWN: 2}.get(name, 0)


def repeat_use(since: str, source: str | None = None, until: str | None = None) -> dict:
	"""Who used Sketch more than once, for the cohort that signed up since `since`.

	- `prototypes_1`, `prototypes_2`, `prototypes_3`: people with 1, 2, 3+
	  Prototypes. Reads Prototype rows, so it answers for every account.
	- `active_days_2`: people active on 2+ different days. Active is a version
	  row (every commit, restore and creation, for every account), a tool call,
	  or opening their own Prototype (both from the day analytics landed).
	- `back_in_7d`: people active on a day after their signup day, within 7 days.
	"""
	people = signups(since, source, until)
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


def viewing(since: str, source: str | None = None) -> dict:
	"""Viewer opens since `since`, by who opened: the owner, someone else signed
	in, or a guest; and unique non-owner viewers. Link-preview bots and checks
	are not counted. Unique guests need the visitor id, so they count from the
	day `sketch.visits` landed."""
	row = frappe.db.sql(
		f"""
		SELECT
			SUM(detail = 'owner'),
			SUM(detail = 'public' AND user IS NOT NULL),
			SUM(detail = 'public' AND user IS NULL),
			COUNT(DISTINCT CASE WHEN detail = 'public' THEN user END),
			COUNT(DISTINCT CASE WHEN detail = 'public' AND user IS NULL THEN visitor END)
		FROM `tabSketch Event`
		WHERE event = %(event)s AND creation >= %(since)s {_source_clause(source)}
		""",
		{"event": events.VIEWER_OPEN, "since": since, "source": source},
	)[0]
	owner, others, guests, signed_in_viewers, guest_viewers = (int(value or 0) for value in row)
	return {
		"owner": owner,
		"others": others,
		"guests": guests,
		"viewers": signed_in_viewers + guest_viewers,
	}


def top_viewed(since: str, limit: int = 10, source: str | None = None) -> list:
	"""The public Prototypes most opened by people other than their owner.
	`source` keeps the opens by viewers who first came from it."""
	source_clause = _source_clause(source, "e.source")
	return frappe.db.sql(
		f"""
		SELECT p.title, CONCAT('/u/', u.username, '/', p.slug) AS url,
			COALESCE(NULLIF(u.full_name, ''), u.username) AS owner,
			COUNT(*) AS opens, COUNT(DISTINCT COALESCE(e.user, e.visitor)) AS viewers
		FROM `tabSketch Event` e
		JOIN `tabSketch Prototype` p ON p.name = e.prototype
		JOIN `tabUser` u ON u.name = p.owner
		WHERE e.event = %(event)s AND e.detail = 'public' AND p.is_public = 1 AND e.creation >= %(since)s
			{source_clause}
		GROUP BY p.name, p.title, u.username, u.full_name, p.slug
		ORDER BY opens DESC, p.title
		LIMIT %(limit)s
		""",
		{"event": events.VIEWER_OPEN, "since": since, "limit": int(limit), "source": source},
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
			WHERE event = %(event)s AND creation >= %(since)s {not_test_sql()}
			GROUP BY 1 ORDER BY 3 DESC, 1
			""",
			{"event": events.VISIT, "since": since},
		)

	guests, signed_in = frappe.db.sql(
		f"""
		SELECT COUNT(DISTINCT CASE WHEN user IS NULL THEN visitor END),
			COUNT(DISTINCT CASE WHEN user IS NOT NULL THEN visitor END)
		FROM `tabSketch Event` WHERE event = %(event)s AND creation >= %(since)s {not_test_sql()}
		""",
		{"event": events.VISIT, "since": since},
	)[0]
	return {
		"pages": grouped("detail"),
		"devices": grouped("device"),
		"guests": int(guests or 0),
		"signed_in": int(signed_in or 0),
	}


def setup(since: str, source: str | None = None) -> dict:
	"""Where agent setup stalls, for the cohort that signed up since `since`.

	- `stalled`: a token minted, no agent ever connected.
	- `clients`: (agent app, people) from `Sketch Agent`, which names the app a
	  client gave in MCP `initialize`.
	- `minutes`: per person, minutes from minting the token to the first agent
	  call `Sketch Agent` saw. Sorted. A token regenerated after the first
	  connection gives no number.
	"""
	users = cohort(since, source)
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


# The Reports page (`/reports`, `sketch.api.reports`) reads the functions
# below. They are the questions a launch post asks: how many came, from where,
# how many signed in, how many made something, how many came back.

#: The day `sketch.visits` started recording. Visits, sources and Sign in
#: presses count from here; people from before it have the source `unknown`.
VISITS_SINCE = "2026-12-16"

#: The periods the page offers, in days. 0 is all time.
PERIODS = (7, 30, 90, 0)

#: A first Prototype inside this many minutes of signing up counts as "made one".
FIRST_PROTOTYPE_MINUTES = 24 * 60

#: How many named sources the daily visitors chart shows before it folds the
#: rest into Other. `direct` is always its own series, last.
CHART_SOURCES = 4

#: The series the chart folds every named source past `CHART_SOURCES`, and
#: `unknown`, into. The Sources table still lists `unknown` on its own row.
OTHER = "Other"

#: A span longer than this many days is charted by week, not by day.
DAILY_LIMIT = 120


def first_prototype_minutes(since: str, source: str | None = None, until: str | None = None) -> list:
	"""Per person who signed up in [since, until) and has a Prototype: minutes
	from account creation to their first Prototype row. Sorted.

	Reads Prototype rows, so it answers for every account, including those from
	before analytics. A person who deleted every Prototype gives no number, and
	one who deleted their first gives the time to the oldest one left.
	"""
	rows = frappe.db.sql(
		f"""
		SELECT GREATEST(TIMESTAMPDIFF(MINUTE, u.creation, MIN(p.creation)), 0)
		FROM `tabUser` u
		JOIN `tabHas Role` r ON r.parent = u.name AND r.parenttype = 'User'
		JOIN `tabSketch Prototype` p ON p.owner = u.name
		WHERE r.role = %(role)s AND u.enabled = 1 {_people_clause(source, until)}
		GROUP BY u.name, u.creation
		""",
		{"role": ROLE, "since": since, "until": until, "source": source},
	)
	return sorted(int(minutes) for (minutes,) in rows)


def summary(since: str, source: str | None = None, until: str | None = None) -> dict:
	"""The four numbers at the top of the Reports page, for [since, until).

	- `visitors`: unique visitors.
	- `signed_in`: accounts created (a first sign-in makes the account).
	- `first_prototype`: of those, people whose first Prototype came within
	  `FIRST_PROTOTYPE_MINUTES` of signing up.
	- `came_back`: of those, people active again within 7 days of signing up
	  (`repeat_use`'s `back_in_7d`).
	"""
	minutes = first_prototype_minutes(since, source, until)
	return {
		"visitors": int(visitors(since, source, until) or 0),
		"signed_in": len(signups(since, source, until)),
		"first_prototype": len([1 for value in minutes if value <= FIRST_PROTOTYPE_MINUTES]),
		"came_back": repeat_use(since, source, until)["back_in_7d"],
	}


def daily(since, source: str | None = None, until=None) -> dict:
	"""The two charts: visitors per day by source, and signups and first
	Prototypes per day. Days with nothing are zero, so a chart never breaks.

	Every count is grouped in SQL by day; Python only places the few hundred
	day rows on the calendar. A span longer than `DAILY_LIMIT` days (all time)
	is grouped by week, on the week's Monday.
	"""
	from datetime import timedelta

	from frappe.utils import getdate, now_datetime

	params = {"since": since, "until": until, "source": source, "role": ROLE}
	seen = frappe.db.sql(
		f"""
		SELECT DATE(creation), {source_sql()}, COUNT(DISTINCT visitor) FROM `tabSketch Event`
		WHERE event = %(event)s {_window_clause(until)} {_source_clause(source)}
		GROUP BY 1, 2
		""",
		{**params, "event": events.VISIT},
	)
	joined = frappe.db.sql(
		f"""
		SELECT DATE(u.creation), COUNT(*) FROM `tabUser` u
		JOIN `tabHas Role` r ON r.parent = u.name AND r.parenttype = 'User'
		WHERE r.role = %(role)s AND u.enabled = 1 {_people_clause(source, until)}
		GROUP BY 1
		""",
		params,
	)
	made = frappe.db.sql(
		f"""
		SELECT DATE(first), COUNT(*) FROM (
			SELECT MIN(p.creation) AS first FROM `tabSketch Prototype` p
			JOIN `tabUser` u ON u.name = p.owner
			JOIN `tabHas Role` r ON r.parent = u.name AND r.parenttype = 'User'
			WHERE r.role = %(role)s AND u.enabled = 1 {_people_clause(source, None, signed_up_in_window=False)}
			GROUP BY p.owner
		) firsts
		WHERE first >= %(since)s {"AND first < %(until)s" if until else ""}
		GROUP BY 1
		""",
		params,
	)

	end = getdate(until) - timedelta(days=1) if until else getdate(now_datetime())
	found = [day for day, *_ in (*seen, *joined, *made)]
	start = getdate(since)
	# All time starts at the first day anything happened, not in 1900.
	if start <= getdate(DAWN):
		start = min(found) if found else end
	start = min(start, end)
	weekly = (end - start).days > DAILY_LIMIT

	def bucket(day):
		day = getdate(day)
		return day - timedelta(days=day.weekday()) if weekly else day

	# A picked source is the only one there is: it keeps its own name.
	series, shown = chart_series(seen, fold=not source)
	# A period with no visits still draws an axis of zeros, not a broken chart.
	series = series or [source or "visitors"]

	days = []
	day = bucket(start)
	while day <= end:
		days.append(day)
		day += timedelta(days=7 if weekly else 1)
	visits_rows = {day: dict.fromkeys(series, 0) for day in days}
	people_rows = {day: {"signups": 0, "first_prototypes": 0} for day in days}
	for day, name, count in seen:
		row = visits_rows.get(bucket(day))
		if row is not None:
			row[name if name in shown else OTHER] += int(count)
	for day, count in joined:
		if bucket(day) in people_rows:
			people_rows[bucket(day)]["signups"] += int(count)
	for day, count in made:
		if bucket(day) in people_rows:
			people_rows[bucket(day)]["first_prototypes"] += int(count)

	return {
		"grain": "week" if weekly else "day",
		"sources": series,
		"visitors": [{"date": str(day), **visits_rows[day]} for day in days],
		"people": [{"date": str(day), **people_rows[day]} for day in days],
	}


def chart_series(seen, fold: bool = True) -> tuple:
	"""(series, shown) for the visitors chart from its (day, source, visitors)
	rows: the `CHART_SOURCES` busiest named sources, then Other, then `direct`.
	Other holds every other named source and `unknown`, and is drawn only when
	it has a visitor. `shown` is every source that keeps its own series. With
	`fold` off, every source keeps its own."""
	totals = {}
	for _, name, count in seen:
		totals[name] = totals.get(name, 0) + int(count)
	busiest = [name for name, count in sorted(totals.items(), key=lambda item: (-item[1], item[0])) if count]
	if not fold:
		return busiest, set(busiest)
	named = [name for name in busiest if not _last(name)]
	shown = named[:CHART_SOURCES] + ([visits.DIRECT] if visits.DIRECT in busiest else [])
	folded = any(name not in shown for name in busiest)
	series = named[:CHART_SOURCES] + ([OTHER] if folded else []) + shown[len(named[:CHART_SOURCES]) :]
	return series, set(shown)


def report(days: int = 7, source: str | None = None) -> dict:
	"""Everything the Reports page draws, for the last `days` days (0: all
	time), kept to the people who first came from `source` when one is given.

	`previous` is the same numbers for the period just before, for the change
	each card prints. All time has none.
	"""
	from frappe.utils import add_days, get_datetime, getdate

	days = int(days or 0)
	if days not in PERIODS:
		frappe.throw(frappe._("Pick one of 7, 30 or 90 days, or all time"))
	source = (source or "").strip().lower() or None
	# Whole days: "7 days" is today and the six before it, from midnight.
	since = get_datetime(add_days(getdate(), 1 - days)) if days else DAWN

	current = summary(since, source)
	steps = funnel(since, source)
	minutes = first_prototype_minutes(since, source)
	views = viewing(since, source)
	return {
		"days": days,
		"source": source,
		"visits_since": VISITS_SINCE,
		"summary": current,
		"previous": summary(add_days(since, -days), source, since) if days else None,
		"funnel": [
			{"step": "Visited", "count": current["visitors"]},
			{"step": "Clicked sign in", "count": int(unique_visitors(events.SIGN_IN_CLICKED, since, source))},
			{"step": "Signed in", "count": current["signed_in"]},
			{"step": "Agent connected", "count": steps["connected"]},
			{"step": "First prototype", "count": steps["prototype"]},
			{"step": "Came back", "count": current["came_back"]},
		],
		"sources": sources(since),
		"charts": daily(since, source),
		"median_minutes": median(minutes),
		"made_prototype": len(minutes),
		"stalled": setup(since, source)["stalled"],
		"views": {key: views[key] for key in ("owner", "others", "guests")},
		"top_viewed": [dict(row) for row in top_viewed(since, 10, source)],
	}


def _source_clause(source: str | None, column: str = "source") -> str:
	"""No test traffic, and only the first source `source` when one is given."""
	return not_test_sql(column) + (f" AND {source_sql(column)} = %(source)s" if source else "")


def _window_clause(until: str | None) -> str:
	"""`creation` in [%(since)s, %(until)s), or from %(since)s on with no `until`."""
	return "AND creation >= %(since)s" + (" AND creation < %(until)s" if until else "")


def _people_clause(source: str | None, until: str | None, signed_up_in_window: bool = True) -> str:
	"""The account filters `signups` and `first_prototype_minutes` share, on `u`:
	signed up in [%(since)s, %(until)s), and of one first source."""
	clause = "AND u.creation >= %(since)s" if signed_up_in_window else ""
	if until:
		clause += " AND u.creation < %(until)s"
	return f"{clause} {_source_clause(source, ACCOUNT_SOURCE)}"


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
