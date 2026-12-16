"""The one page that boots the Sketch SPA, and where a Guest goes instead.

`home_page = "sketch"` in hooks.py points the site root here, and
`website_route_rules` sends `/settings`, `/feed`, `/about` and `/changelog` here as well.
"""

import frappe

no_cache = 1

#: Where a signed-out visitor at the site root is sent. It is a route of the
#: SPA (`frontend/src/router.ts`), served through this same page.
FEED_PATH = "/feed"

#: The SPA routes a Guest is served, rather than redirected away from.
#:
#: /feed is the front door, /about is an old link that the router sends there,
#: and /changelog lists what changed. None needs a session:
#: `sketch.api.public_prototypes` carries `allow_guest`, and /changelog is static
#: text. All are routes of the SPA, so a Guest on one of them does
#: download the bundle. That is the trade this page used to refuse (problem
#: B4): the feed was a server-rendered template, and it is a frappe-ui screen
#: now, with the same card, the same Files browser and the same Export the
#: gallery has.
#:
#: `website_route_rules` in hooks.py has to name each one as well, or a direct
#: load of it is a 404.
PUBLIC_PATHS = ("/feed", "/about", "/changelog", "/features")

#: The request paths that count as the site root. `/` resolves through
#: `home_page`, and `/index` reaches the same renderer, so both are the root as
#: far as a visitor is concerned. `/settings` and `/sketch/...` are not: they
#: are deep links into the app and send a Guest to sign in.
ROOT_PATHS = ("", "/index")

#: Where a Guest on a private path is sent when the provider cannot be: the site
#: has no provider or several, the provider's URL could not be built, or the
#: last trip there came back signed out. No query string.
LOGIN_PATH = "/login"

#: Set when a Guest is sent to the provider, so a second bounce inside the
#: window goes to /login instead. A provider that sends the visitor back still
#: signed out (a session cookie the browser refused, say) would otherwise loop:
#: GitHub approves an app it already knows without a click. `frontend/src/store.ts`
#: reads and writes the same cookie.
SIGN_IN_TRIED_COOKIE = "sketch_sign_in_tried"

#: Long enough to cover a round trip GitHub approves without a click, short
#: enough that a visitor who backs out and tries again soon goes to GitHub.
SIGN_IN_TRIED_MAX_AGE = 60

#: The cookie that carries the path the visitor asked for, across sign-in.
#:
#: `/login?redirect-to=<path>` cannot do this job here. Core's
#: `sanitize_redirect` (`frappe/www/login.py`) makes the value absolute with
#: the Host header, not `conf.host_name`. The Cloudflare tunnel rewrites that
#: Host to `sketch.localhost`, so the path becomes
#: `http://sketch.localhost/<path>`. Core then puts that URL in the OAuth
#: state (`frappe/utils/oauth.py`), and `redirect_post_login` prefers it over
#: `frappe.utils.get_url()`. The visitor lands on a name a browser cannot
#: reach. The value never leaves Sketch this way, so no core code rewrites it.
#:
#: `frontend/src/store.ts` writes the same cookie, and `App.vue` reads it once
#: at boot.
AFTER_LOGIN_COOKIE = "sketch_after_login"

#: How long the cookie lives, in seconds. Long enough for one trip through
#: GitHub, short enough that an abandoned sign-in moves no later visit.
AFTER_LOGIN_MAX_AGE = 600


#: The page kind a visit to each SPA path is filed under (`sketch.visits`).
#: Anything else here (`/settings`, `/sketch/...`) is the app itself.
PAGE_KINDS = {
	"": "home",
	"/index": "home",
	"/feed": "feed",
	"/about": "feed",
	"/features": "features",
	"/changelog": "changelog",
}


#: The operator's Reports page. Only a System Manager is served it; anybody
#: else, a Guest included, gets the site's ordinary not-found page, so the page
#: does not admit it exists.
REPORTS_PATH = "/reports"


def get_context():
	_refuse_reports()
	# Before the Guest redirect below: `/?utm_source=...` loses its query on the
	# way to /feed, and the first touch must be read here or never.
	_track_visit()
	if frappe.session.user == "Guest":
		# Returns only for a path in PUBLIC_PATHS. Every other Guest leaves
		# this page, so no Guest is handed the bundle for a screen that needs
		# a session.
		_redirect_guest()
	else:
		# Only a signed-in visitor proves the last trip to the provider worked.
		# A Guest reading /feed has not, and the guard must outlive that visit.
		_forget_sign_in_try()

	csrf_token = frappe.sessions.get_csrf_token()
	frappe.db.commit()
	# The page serves Guests too, so the boot holds the CSRF token and nothing about the server.
	return frappe._dict(boot=frappe._dict(csrf_token=csrf_token), link_preview=_link_preview())


def _link_preview() -> str:
	"""The <meta> tags a crawler reads. `frontend/vite.config.ts` puts the slot in <head>."""
	from sketch import link_preview

	path = _path()
	return link_preview.head_html("/" if path in ROOT_PATHS else path)


def _refuse_reports() -> None:
	"""/reports is a 404 for everyone but a System Manager."""
	if _path() == REPORTS_PATH and "System Manager" not in frappe.get_roles():
		raise frappe.PageDoesNotExistError


def _path() -> str:
	request = getattr(frappe.local, "request", None)
	return (getattr(request, "path", "/") or "/").rstrip("/")


def _track_visit() -> None:
	from sketch import visits

	path = _path()
	# The operator reading the numbers is not a visitor to count in them.
	if path == REPORTS_PATH:
		return
	visits.track(PAGE_KINDS.get(path, "app"))


def _redirect_guest() -> None:
	"""Decide what a signed-out visitor gets: the bundle, /feed, or sign-in.

	Three answers, decided by the path.

	A path in PUBLIC_PATHS is served. /feed and /about are SPA routes a Guest
	may read, so this returns and the bundle goes out with no session.

	The site root goes to /feed. Every public URL used to redirect to /login,
	so the first thing a visitor met was a login form for a product they had
	never read a sentence about (problem 8.1). The feed answers that: it says
	what Sketch is in one line, it carries the sign-in action, and it shows
	real work.

	The status is 302, not core's default 301. A 301 on the site root is a
	permanent instruction: a browser may keep it, and the same person, now
	signed in, would be sent to /feed forever and never reach the app again.
	`frappe.Redirect` takes the status (`frappe/exceptions.py:77-79`) and
	`handle_exception` hands it to `RedirectPage`
	(`frappe/website/serve.py:29-30`).

	Every other path here is a deep link into the app: `/settings` and
	`/sketch/...`. Those send the Guest to sign in (`_redirect_to_sign_in`),
	and the bounce happens before the bundle is served. Without it a Guest
	downloads the whole SPA, the SPA calls `get_session`, that throws
	`PermissionError`, and only then does the browser move. The visitor pays
	for a bundle they cannot use.
	"""
	request = getattr(frappe.local, "request", None)
	path = (getattr(request, "path", "/") or "/").rstrip("/")
	if path in PUBLIC_PATHS:
		return

	if path not in ROOT_PATHS:
		_redirect_to_sign_in(request)

	frappe.local.flags.redirect_location = FEED_PATH
	raise frappe.Redirect(302)


def _redirect_to_sign_in(request) -> None:
	"""Leave this page for the provider, or for /login, with the wanted path in a cookie.

	The provider's own page when the site has exactly one, the same way the
	feed's "Continue with GitHub" goes (`sketch.api.sign_in_url`), so a Guest
	never meets a page that only holds that one button. /login otherwise
	(`_sign_in_location`).

	The redirect carries no query. See AFTER_LOGIN_COOKIE for why a
	`redirect-to` parameter sends the visitor to the wrong host.

	302, not core's default 301. The provider's URL holds a single-use state
	token, and a browser may keep a 301 and replay a spent token, or send the
	same person, signed in, away from /settings for good.
	"""
	back = getattr(request, "full_path", "/") if request else "/"
	# full_path keeps a bare "?" on a query-less URL. Drop it, so the cookie
	# holds the path the visitor typed.
	back = back.rstrip("?") or "/"

	_remember_path(back)

	frappe.local.flags.redirect_location = _sign_in_location(request)
	raise frappe.Redirect(302)


def _sign_in_location(request) -> str:
	"""The provider's authorize URL, or LOGIN_PATH.

	/login when the last trip to the provider came back signed out inside
	SIGN_IN_TRIED_MAX_AGE, which breaks a loop, or when the site has no single
	provider, or when building the URL fails. /login lists what there is.
	"""
	# Looked up at call time, not bound at import, so a test that patches
	# `sketch.api.sign_in_url` reaches this call too.
	from sketch.api import sign_in_url

	cookies = getattr(request, "cookies", None) or {}
	if cookies.get(SIGN_IN_TRIED_COOKIE):
		return LOGIN_PATH

	try:
		url = sign_in_url()
	except Exception:
		# A broken provider key is the site owner's to fix. The visitor still
		# gets a page: /login, which says what it can.
		return LOGIN_PATH
	if not url:
		return LOGIN_PATH

	_set_cookie(SIGN_IN_TRIED_COOKIE, "1", SIGN_IN_TRIED_MAX_AGE)
	return url


def _forget_sign_in_try() -> None:
	"""Drop the loop guard once a visitor is signed in, so a sign-out and a
	quick sign-in after it go to the provider again."""
	request = getattr(frappe.local, "request", None)
	cookie_manager = getattr(frappe.local, "cookie_manager", None)
	if request and cookie_manager and request.cookies.get(SIGN_IN_TRIED_COOKIE):
		cookie_manager.delete_cookie(SIGN_IN_TRIED_COOKIE)


def _remember_path(path: str) -> None:
	"""Store the path to come back to, or store nothing.

	An unsafe path is dropped without a word. The visitor still signs in, and
	after that core sends them to the home page.
	"""
	if is_safe_path(path):
		_set_cookie(AFTER_LOGIN_COOKIE, path, AFTER_LOGIN_MAX_AGE)


def _set_cookie(name: str, value: str, max_age: int) -> None:
	"""Write a cookie the SPA can read, or nothing outside a request.

	`CookieManager.set_cookie` (`frappe/auth.py`) takes no path argument.
	Werkzeug writes `Path=/`, which is what these cookies need: each is set on
	one page and read on another. `httponly` stays off, because the SPA reads
	them in JavaScript. SameSite=Lax lets them ride the top-level GET back from
	the provider. `secure` follows the request scheme.
	"""
	cookie_manager = getattr(frappe.local, "cookie_manager", None)
	if cookie_manager is None:
		return

	cookie_manager.set_cookie(name, value, max_age=max_age, httponly=False, samesite="Lax")


def is_safe_path(path: str) -> bool:
	"""True for a relative path that stays on this site.

	One leading slash, and no second one. `//evil.example/x` is a
	scheme-relative URL and a browser reads it as another host. Some browsers
	read a backslash as a slash, so `/\\evil.example` is the same trap. A
	control character can cut a header short, so it is refused as well.

	Anything that fails here is dropped, never repaired.
	"""
	if not path or not path.startswith("/") or path.startswith(("//", "/\\")):
		return False

	return all(character >= " " and character != "\x7f" for character in path)
