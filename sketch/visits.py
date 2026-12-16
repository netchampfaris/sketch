# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Visits: who comes to Sketch, signed in or not, and from where.

A page load of a public surface (`/`, `/feed`, `/features`, `/changelog`,
`/login`, `/u/<name>`, a Viewer) records one `visit` event through
`sketch.events.record`, which writes the `Sketch Event` row and, where the site
has Pulse on, sends the same event to Frappe's telemetry.

## What is collected

- **page**: which kind of page (`home`, `feed`, `viewer`, ...), never the URL.
- **visitor**: a random id in a first-party cookie (`sketch_vid`, one year).
  Not derived from anything: no IP, no email, no fingerprint. Clearing cookies
  makes a new visitor.
- **source**: where this visitor first came from (first touch), kept in a
  second cookie (`sketch_src`, one year) and copied onto the account at signup
  (`User.sketch_source`). `utm_source` wins over the referrer. A referrer that
  is one of Sketch's own addresses (`OWN_HOSTS`, the site's own names, any
  `*.frappe.cloud` host) is a move inside Sketch, not a source.
- **referrer**: the host this load came from, normalised (`lnkd.in` and
  `linkedin.com` are both `linkedin`), never the path or query.
- **medium**, **campaign**: `utm_medium` and `utm_campaign`, when the first
  link carried them.
- **device**: `phone` or `desktop`, read from the User-Agent, which is not
  stored.

Crawlers and link-preview fetchers (LinkedInBot, Slackbot, headless browsers,
...) are skipped, and so is test traffic: a visitor who came with
`utm_source=test` (`TEST_SOURCES`). One visitor counts once per page kind per 30 minutes, so a
reload does not inflate the count.

Nothing here may break a page: every entry point swallows and logs.
"""

import re
import secrets
from urllib.parse import unquote, urlsplit

import frappe

from sketch import events

#: The anonymous visitor id. Random, first-party, one year.
VISITOR_COOKIE = "sketch_vid"

#: The visitor's first source, `source|medium|campaign`. Set once, never moved.
SOURCE_COOKIE = "sketch_src"

COOKIE_MAX_AGE = 365 * 24 * 3600

#: One visit per visitor per page kind inside this window.
DEDUPE_SECONDS = 30 * 60

#: The account field the first-touch source is copied to at signup.
SOURCE_FIELD = "sketch_source"

DIRECT = "direct"
UNKNOWN = "unknown"

#: Set on `frappe.local` once a visitor id is read or minted for this request.
LOCAL_VISITOR = "sketch_visitor"

#: Crawlers, link-preview fetchers, uptime checks, scripts and headless
#: browsers. A missing User-Agent counts as one too: every real browser sends it.
BOT = re.compile(
	r"bot|crawl|spider|slurp|preview|facebookexternalhit|facebot|headless|phantom|"
	r"puppeteer|playwright|lighthouse|pingdom|uptime|monitor|python|curl|wget|"
	r"httpclient|okhttp|go-http|java/|node-fetch|axios|undici|embedly|quora link|"
	r"whatsapp|telegram|discord|skype|vkshare|w3c_validator|outbrain|pinterest|"
	r"bitlybot|tumblr|nuzzel|flipboard|redditbot|applebot|yandex|baidu|ahrefs|semrush",
	re.IGNORECASE,
)

PHONE = re.compile(r"mobi|iphone|ipod|android.+mobile|windows phone", re.IGNORECASE)

#: Referrer hosts that are one source under a common name. Matched on the
#: host's last labels, so `www.linkedin.com` and `in.linkedin.com` both match.
SOURCES = {
	"linkedin.com": "linkedin",
	"lnkd.in": "linkedin",
	"com.linkedin.android": "linkedin",
	"t.co": "x",
	"x.com": "x",
	"twitter.com": "x",
	"facebook.com": "facebook",
	"fb.me": "facebook",
	"instagram.com": "instagram",
	"reddit.com": "reddit",
	"news.ycombinator.com": "hackernews",
	"github.com": "github",
	"youtube.com": "youtube",
	"youtu.be": "youtube",
	"slack.com": "slack",
	"discord.com": "discord",
	"bing.com": "bing",
	"duckduckgo.com": "duckduckgo",
	"frappe.io": "frappe.io",
	"producthunt.com": "producthunt",
}

#: Other spellings of a source name, as a `utm_source` or a stored row carries
#: them. Read at report time too (`analytics.source_sql`), so old rows merge.
ALIASES = {
	"product-hunt": "producthunt",
	"product_hunt": "producthunt",
	"ph": "producthunt",
	"hacker-news": "hackernews",
	"hacker_news": "hackernews",
	"hn": "hackernews",
	"ycombinator": "hackernews",
}

SEARCH = re.compile(r"(^|\.)google\.[a-z.]+$")

#: Sketch's own public addresses. With the site's own names (`own_hosts`) and
#: any host under `OWN_SUFFIXES`, a referrer from one is a move inside Sketch.
OWN_HOSTS = ("sketch.frappe.io",)

#: The hosting's raw addresses (a VM's or a site's own name on Frappe Cloud).
OWN_SUFFIXES = ("frappe.cloud",)

#: `utm_source` values that mark a person testing a link. Never counted.
TEST_SOURCES = ("test", "testing")


def track(page: str, prototype: str | None = None) -> None:
	"""Record one visit to `page`, unless it is a bot or a repeat inside the window."""
	try:
		request = getattr(frappe.local, "request", None)
		if request is None or request.method != "GET" or is_bot(request.headers.get("User-Agent")):
			return

		found = context()
		if is_test(request, found):
			return
		# SET NX: the first load inside the window wins, and two loads at once
		# cannot both count.
		cache = frappe.cache()
		if not cache.set(
			cache.make_key(f"sketch-visit|{found['visitor']}|{page}"), 1, ex=DEDUPE_SECONDS, nx=True
		):
			return

		events.record(events.VISIT, prototype=prototype, detail=page, **found)
	except Exception:
		frappe.logger("sketch.events").error("could not record a visit", exc_info=True)


#: The buttons a `sign_in_clicked` row names. Anything else is filed as `other`.
SIGN_IN_PLACES = ("feed_hero", "top_bar", "signed_out", "private_page", "comment", "login")


def sign_in_clicked(place: str | None) -> None:
	"""Record one press of a Sign in button, with this visitor's source.

	Called on the server step every Sign in takes before the browser leaves for
	GitHub, so a person who gives up on GitHub's page is still counted. A bot
	following the /login link is not a person pressing a button.
	"""
	try:
		request = getattr(frappe.local, "request", None)
		if request is None or is_bot(request.headers.get("User-Agent")):
			return
		place = place if place in SIGN_IN_PLACES else "other"
		found = context()
		if is_test(request, found):
			return
		events.record(events.SIGN_IN_CLICKED, user="", detail=place, **found)
	except Exception:
		frappe.logger("sketch.events").error("could not record a sign-in click", exc_info=True)


def context() -> dict:
	"""This request's visitor, first source, referrer and device, minting the
	visitor id and first source on a first visit. Empty outside a request."""
	request = getattr(frappe.local, "request", None)
	if request is None:
		return {}

	visitor = visitor_id(request)
	here = arrival(request)
	first = first_touch(request, here)
	return {
		"visitor": visitor,
		"source": first[0],
		"medium": first[1],
		"campaign": first[2],
		"referrer": here[0] if here and here[0] != DIRECT and not here[3] else None,
		"device": device(request.headers.get("User-Agent")),
	}


def visitor_id(request) -> str:
	"""The visitor's cookie id, minted and set on the first visit."""
	found = getattr(frappe.local, LOCAL_VISITOR, None) or request.cookies.get(VISITOR_COOKIE) or ""
	if not re.fullmatch(r"[a-f0-9]{16,32}", found):
		found = secrets.token_hex(8)
		_set_cookie(VISITOR_COOKIE, found)

	setattr(frappe.local, LOCAL_VISITOR, found)
	return found


def arrival(request) -> tuple | None:
	"""(source, medium, campaign, internal) for this load. `internal` is true
	when the visitor moved from one Sketch page to another."""
	args = request.args
	utm = (args.get("utm_source") or "").strip()
	medium = _clean(args.get("utm_medium"))
	campaign = _clean(args.get("utm_campaign"))
	host = referrer_host(request.referrer)
	internal = bool(host) and is_own(host, (request.host or "").split(":")[0].lower())
	if utm:
		return normalise(utm), medium, campaign, False
	if internal:
		return None, None, None, True
	return (normalise(host) if host else DIRECT), medium, campaign, False


def first_touch(request, here: tuple | None) -> tuple:
	"""The visitor's first (source, medium, campaign), set from this load when
	there is none yet. An internal move with no cookie is `unknown`: the cookie
	was cleared or refused, and the real first source is lost."""
	stored = getattr(frappe.local, "sketch_first_touch", None) or request.cookies.get(SOURCE_COOKIE)
	if stored:
		# Werkzeug writes the `|` as %7C and does not decode it on the way back.
		parts = ([*unquote(stored).split("|"), "", ""])[:3]
		found = (_clean(parts[0]) or UNKNOWN, _clean(parts[1]), _clean(parts[2]))
	elif here and not here[3]:
		found = here[:3]
		_set_cookie(SOURCE_COOKIE, "|".join(part or "" for part in found))
	else:
		found = (UNKNOWN, None, None)

	frappe.local.sketch_first_touch = "|".join(part or "" for part in found)
	return found


def first_source() -> str:
	"""The first-touch source of the visitor behind this request, or `unknown`."""
	try:
		request = getattr(frappe.local, "request", None)
		stored = request.cookies.get(SOURCE_COOKIE) if request is not None else None
		return _clean(unquote(stored or "").split("|")[0]) or UNKNOWN
	except Exception:
		return UNKNOWN


def referrer_host(referrer: str | None) -> str:
	"""The bare host of a Referer, lower case, without `www.`. Android apps send
	`android-app://<package>/`, whose package is the host."""
	if not referrer:
		return ""
	try:
		host = (urlsplit(referrer).hostname or "").lower()
	except ValueError:
		return ""
	return host.removeprefix("www.")


def own_hosts() -> set:
	"""This site's own names: `OWN_HOSTS`, the site name and `host_name`'s host."""
	conf = getattr(frappe.local, "conf", None) or {}
	found = {*OWN_HOSTS, getattr(frappe.local, "site", None) or ""}
	for url in (conf.get("host_name"), conf.get("hostname")):
		found.add(referrer_host(url if url and "//" in url else f"//{url or ''}"))
	return {host.removeprefix("www.") for host in found if host}


def is_own(host: str, request_host: str = "") -> bool:
	"""True when `host` is Sketch itself: this request's host, one of the site's
	own names, or a hosting address under `OWN_SUFFIXES`."""
	host = (host or "").strip().lower().removeprefix("www.")
	if not host:
		return False
	if host == request_host.removeprefix("www.") or host in own_hosts():
		return True
	return any(host == suffix or host.endswith("." + suffix) for suffix in OWN_SUFFIXES)


def is_test(request, found: dict) -> bool:
	"""Test traffic: this load or the visitor's first touch carried `utm_source=test`."""
	utm = normalise(request.args.get("utm_source") or "")
	return utm in TEST_SOURCES or found.get("source") in TEST_SOURCES


def normalise(value: str) -> str:
	"""A referrer host or `utm_source` as one short source name."""
	value = (value or "").strip().lower().removeprefix("www.")
	if not value:
		return DIRECT
	if SEARCH.search(value) or value == "google":
		return "google"
	if value in ALIASES:
		return ALIASES[value]
	for host, name in SOURCES.items():
		if value == host or value.endswith("." + host) or value == name:
			return name
	return _clean(value) or DIRECT


def is_bot(user_agent: str | None) -> bool:
	return not user_agent or bool(BOT.search(user_agent))


def device(user_agent: str | None) -> str:
	return "phone" if user_agent and PHONE.search(user_agent) else "desktop"


def stamp_signup(user, method=None) -> None:
	"""`User.before_insert`: carry the first-touch source onto a self-signup.

	Only a signup a Guest made (the OAuth callback runs as Guest): a System
	Manager creating an account in Desk must not stamp their own cookie on it.
	"""
	try:
		if frappe.session.user == "Guest" and not user.get(SOURCE_FIELD):
			user.set(SOURCE_FIELD, first_source())
	except Exception:
		frappe.logger("sketch.events").error("could not stamp the signup source", exc_info=True)


def record_signup(user, method=None) -> None:
	"""`User.after_insert`: one `signed_up` event, its detail the source."""
	try:
		if user.get(SOURCE_FIELD):
			events.record(events.SIGNED_UP, user=user.name, detail=user.get(SOURCE_FIELD), **context())
	except Exception:
		frappe.logger("sketch.events").error("could not record a signup", exc_info=True)


def _clean(value) -> str | None:
	value = re.sub(r"[^a-z0-9._-]", "", (value or "").strip().lower())[:40]
	return value or None


def _set_cookie(name: str, value: str) -> None:
	cookie_manager = getattr(frappe.local, "cookie_manager", None)
	if cookie_manager is not None:
		cookie_manager.set_cookie(name, value, max_age=COOKIE_MAX_AGE, httponly=True, samesite="Lax")
