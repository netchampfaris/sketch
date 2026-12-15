# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Fixtures and probes the Sketch tests share.

The suite runs on `sketch-test.localhost`, never on the beta site
`sketch.localhost`. See CONTEXT.md. Two agents can still share the test site,
so every fixture here carries the `d2t` prefix, is created by the test that
needs it, and is removed again in tearDownClass. No test reads a row another
agent left behind.

Several tests drive the live web server, because a `page_renderer` and an
`auth_hooks` entry only run inside a real request. The port comes from the site
config, so a run reaches its own site only. Those tests skip with a readable
reason when the server is not up.
"""

import functools
import json
import os
import shutil
import subprocess
import unittest

import frappe
import requests

#: Every fixture name starts with this. It makes a leaked row easy to find.
PREFIX = "d2t"

TEST_ROLE = "Sketch User"

CHECKD_URL = os.environ.get("SKETCH_CHECKD_URL", "http://127.0.0.1:8010/check")


# --------------------------------------------------------------- the server


def site_host() -> str:
	"""The Host header the web server answers for.

	It is the site the run is on, never the public hostname (trap 14). The name
	is read at call time, so the suite always talks to the same site it writes
	to. A hard-coded name here would send a run on one site to another site.
	"""
	return frappe.local.site


def webserver_port() -> int:
	"""The web server port for the site under test.

	site_config wins over common_site_config, so each site can have its own
	port. That keeps a test run on one site off another site's server.

	`SKETCH_TEST_PORT` points a run at a server of its own, for a worktree whose
	code the site's usual server does not run.
	"""
	return int(os.environ.get("SKETCH_TEST_PORT") or frappe.get_conf().get("webserver_port") or 8000)


def base_url() -> str:
	"""The loopback base URL of the live site."""
	return f"http://127.0.0.1:{webserver_port()}"


def request(method: str, path: str, **kwargs) -> requests.Response:
	"""One HTTP request to the live site. Never follows a redirect.

	A redirect hides the status the test is about, so the caller sees the first
	answer and nothing else.
	"""
	headers = {"Host": site_host()}
	headers.update(kwargs.pop("headers", None) or {})
	kwargs.setdefault("timeout", 60)
	kwargs.setdefault("allow_redirects", False)
	return requests.request(method, base_url() + path, headers=headers, **kwargs)


def webserver_reason() -> str | None:
	"""Why the live site cannot be used, or None when it is up."""
	try:
		response = request("GET", "/api/method/frappe.ping", timeout=5)
	except requests.RequestException as e:
		return f"no web server on {base_url()}: {e}"

	if response.status_code != 200:
		return f"{base_url()}/api/method/frappe.ping answered {response.status_code}"

	return None


def require_webserver() -> None:
	"""Skip the test when the live site is not answering."""
	reason = webserver_reason()
	if reason:
		raise unittest.SkipTest(reason)


def checkd_reason() -> str | None:
	"""Why `sketch-checkd` cannot be used, or None when it is up.

	The daemon answers 404 on any route but POST /check, so a 404 on GET is
	proof that it is listening.
	"""
	try:
		requests.get(CHECKD_URL, timeout=5)
	except requests.RequestException as e:
		return (
			f"sketch-checkd is not listening on {CHECKD_URL}: {e}. "
			"Start it with: systemctl --user start sketch-checkd"
		)

	return None


def require_checkd() -> None:
	"""Skip the test when `sketch-checkd` is not running."""
	reason = checkd_reason()
	if reason:
		raise unittest.SkipTest(reason)


def run_check(url: str, screenshot: bool = False) -> dict:
	"""One POST to sketch-checkd. Returns the parsed answer (contract 5)."""
	response = requests.post(
		CHECKD_URL,
		json={"url": url, "host": site_host(), "screenshot": screenshot},
		timeout=180,
	)
	response.raise_for_status()
	return response.json()


# ---------------------------------------------------------------- the node side


def node_reason() -> str | None:
	"""Why the node cases cannot run, or None when they can."""
	reason = _playwright_reason(
		playwright_root(),
		"playwright is not installed: run `npm ci` in checkd, or point SKETCH_PLAYWRIGHT_ROOT "
		"at a node_modules folder that holds it",
	)
	if reason:
		return reason

	if newest_runtime() is None:
		return "no Runtime is built under sketch/public/runtimes; run runtime/build-all.sh"

	return None


def playwright_root() -> str | None:
	"""A node_modules folder with a whole playwright install in it, or None.

	A folder named playwright is not enough: a half-removed install keeps one with no
	entry file, and every browser case then fails on import instead of skipping.
	"""
	candidates = (
		os.environ.get("SKETCH_PLAYWRIGHT_ROOT") or "",
		checkd_modules(),
		"/tmp/pw-runner/node_modules",
	)
	for root in candidates:
		if root and _has_playwright(root):
			return os.path.abspath(root)

	return None


def checkd_modules() -> str:
	"""checkd's own node_modules. `checkd.mjs` imports playwright from here and nowhere else."""
	return os.path.join(frappe.get_app_path("sketch"), "..", "checkd", "node_modules")


def checkd_install_reason() -> str | None:
	"""Why checkd itself cannot be started from this checkout, or None when it can."""
	return _playwright_reason(checkd_modules(), "checkd's packages are not installed: run `npm ci` in checkd")


def require_checkd_install() -> None:
	"""Skip the test when checkd cannot be started from this checkout."""
	reason = checkd_install_reason()
	if reason:
		raise unittest.SkipTest(reason)


def playwright_entry(root: str) -> str:
	"""The file a node case imports playwright from, under one node_modules folder."""
	return os.path.join(root, "playwright", "index.mjs")


def _has_playwright(root: str) -> bool:
	return os.path.isfile(os.path.join(root, "playwright", "package.json")) and os.path.isfile(playwright_entry(root))


def _playwright_reason(root: str | None, missing: str) -> str | None:
	"""Why playwright under `root` cannot open a browser, or None when it can. `missing` is the reason when it is absent."""
	if not shutil.which("node"):
		return "node is not on PATH"
	if not root or not _has_playwright(root):
		return missing
	return browser_reason(root)


#: The probe's exit code when playwright loads but Chromium does not launch.
_NO_LAUNCH = 3

#: Launches Chromium the way every case does (headless, so playwright's headless shell build), then closes it. Each
#: failure leaves one line saying why as the last line of stderr; a launch failure exits _NO_LAUNCH, passed in as
#: argv[2].
_BROWSER_PROBE = r"""
const first = (e) => String(e?.message ?? e).trim().split('\n')[0]
let chromium
try {
	({ chromium } = await import(process.argv[1]))
} catch (e) {
	console.error(`cannot import playwright: ${first(e)}`)
	process.exit(1)
}
try {
	const browser = await chromium.launch()
	await browser.close()
} catch (e) {
	console.error(first(e))
	process.exit(Number(process.argv[2]))
}
"""


@functools.cache
def browser_reason(root: str) -> str | None:
	"""Why playwright under `root` cannot launch Chromium, or None when it can. Launched once per root per run."""
	try:
		run = subprocess.run(
			["node", "--input-type=module", "-e", _BROWSER_PROBE, playwright_entry(root), str(_NO_LAUNCH)],
			capture_output=True,
			text=True,
			timeout=60,
		)
	except subprocess.TimeoutExpired:
		return f"playwright under {root} did not launch Chromium within 60 s"

	if run.returncode == 0:
		return None

	# An error the probe cannot catch (a node too old to parse it) ends with a `Node.js v…` footer that says nothing.
	lines = [line.strip() for line in run.stderr.splitlines() if line.strip() and not line.startswith("Node.js v")]
	last = lines[-1] if lines else f"exit code {run.returncode}"
	if run.returncode == _NO_LAUNCH:
		return f"playwright under {root} cannot launch Chromium ({last}): run `npx playwright install chromium` there"

	return f"the Chromium probe under {root} failed: {last}"


def run_node(script: str, *args, timeout: int = 600) -> subprocess.CompletedProcess:
	"""Run one node script from the sketch/tests folder."""
	path = os.path.join(os.path.dirname(os.path.abspath(__file__)), script)
	return subprocess.run(
		["node", path, *args],
		capture_output=True,
		text=True,
		timeout=timeout,
	)


# ---------------------------------------------------------------- the Runtime


def _bundle_inputs() -> tuple[str, str, str] | None:
	"""(esbuild, node_modules, runtime/variants) from the first Runtime version that has installed its tools."""
	runtime = os.path.abspath(os.path.join(frappe.get_app_path("sketch"), "..", "runtime"))
	versions = os.path.join(runtime, "versions")
	for version in sorted(os.listdir(versions)) if os.path.isdir(versions) else []:
		modules = os.path.join(versions, version, "node_modules")
		esbuild = os.path.join(modules, ".bin", "esbuild")
		if os.path.exists(esbuild):
			return esbuild, modules, os.path.join(runtime, "variants")

	return None


def run_bundled(script: str) -> dict:
	"""Run a script that bundles runtime/variants modules into a real browser page, and return the JSON it prints last.

	Skips when node, Playwright or esbuild (from a built Runtime's node_modules) is absent. A skip is not a pass.
	"""
	reason = node_reason()
	inputs = _bundle_inputs()
	if reason is None and inputs is None:
		reason = "esbuild is not installed under runtime/versions/*/node_modules; run runtime/build-all.sh"

	if reason:
		raise unittest.SkipTest(reason)

	entry = playwright_entry(playwright_root())
	run = run_node(script, entry, *inputs)
	if run.returncode:
		raise AssertionError(f"{script} failed: {run.stderr[-1500:]}")

	return json.loads(run.stdout.strip().splitlines()[-1])


def require_runtime() -> None:
	"""Skip the test when no Runtime is built.

	Every Prototype pins a Runtime version, so a fixture cannot be created
	without one. The Runtime is a build artifact and is not in git.
	"""
	if newest_runtime() is None:
		raise unittest.SkipTest(
			"no Runtime is built under sketch/public/runtimes; run runtime/build-all.sh"
		)


def newest_runtime() -> str | None:
	"""The newest built Runtime version, or None when none is built.

	The same choice a new Prototype gets: version order, not string order.
	"""
	from sketch import prototype

	pins = prototype.available_pins()
	return pins[0] if pins else None


# ---------------------------------------------------------------- fixtures


def make_user(suffix: str, username: str) -> str:
	"""Create one Website User with the Sketch User role. Returns the email.

	The row is removed first when it survived an earlier crash, so a rerun is
	always clean.
	"""
	email = f"{PREFIX}-{suffix}@example.com"
	drop_user(email)

	doc = frappe.new_doc("User")
	doc.email = email
	doc.first_name = f"Sketch Test {suffix}"
	doc.username = username
	doc.user_type = "Website User"
	doc.send_welcome_email = 0
	doc.enabled = 1
	doc.append("roles", {"role": TEST_ROLE})
	doc.insert(ignore_permissions=True)
	frappe.db.commit()
	return email


def drop_user(email: str) -> None:
	"""Remove a test user and everything it owns. Safe when it is not there."""
	if not email.startswith(PREFIX):
		raise ValueError(f"refusing to delete {email}: it is not a d2t fixture")

	for name in frappe.get_all("Sketch Prototype", filters={"owner": email}, pluck="name"):
		drop_prototype(name)

	for name in frappe.get_all("Sketch Token", filters={"user": email}, pluck="name"):
		frappe.delete_doc("Sketch Token", name, force=True, ignore_permissions=True)
	frappe.db.delete("Sketch Agent", {"user": email})

	if frappe.db.exists("User", email):
		frappe.delete_doc("User", email, force=True, ignore_permissions=True, delete_permanently=True)

	frappe.db.commit()


def make_prototype(owner: str, slug: str, files: dict | None = None, is_public: bool = False, title: str | None = None):
	"""Create one Prototype owned by `owner`, with an optional file tree.

	Frappe writes the session user into `owner` on insert, so the session is
	switched first. Without that the row lands on the caller and every
	/u/<username>/<slug> lookup misses.
	"""
	from frappe.tests import set_user

	from sketch import prototype, prototype_files

	with set_user(owner):
		doc = frappe.new_doc("Sketch Prototype")
		doc.title = title or slug
		doc.slug = slug
		doc.pin = prototype.newest_pin()
		doc.is_public = 1 if is_public else 0
		doc.insert(ignore_permissions=True)

	if doc.owner != owner:
		raise AssertionError(f"the prototype landed on {doc.owner}, not {owner}")

	if files:
		prototype_files.write_files(
			doc.name, [{"path": path, "content": content} for path, content in files.items()]
		)

	frappe.db.commit()
	return doc


def drop_prototype(name: str) -> None:
	"""Delete one Prototype and its tree. Safe when it is not there."""
	from sketch import prototype_files

	if frappe.db.exists("Sketch Prototype", name):
		frappe.delete_doc("Sketch Prototype", name, force=True, ignore_permissions=True)
	else:
		prototype_files.delete_tree(name)

	frappe.db.commit()


def username_of(email: str) -> str:
	return frappe.db.get_value("User", email, "username")


def signed_viewer_url(doc, theme: str = "light", ttl_seconds: int = 600) -> str:
	"""A loopback Viewer URL for one Prototype, signed for ttl_seconds."""
	from sketch import signature

	stamp = signature.mint(doc.name, ttl_seconds=ttl_seconds)
	username = username_of(doc.owner)
	return (
		f"{base_url()}/u/{username}/{doc.slug}"
		f"?theme={theme}&exp={stamp['exp']}&sig={stamp['sig']}"
	)


def data_slot(html: str) -> dict:
	"""Parse the `sketch-data` slot out of a served Viewer document.

	The slot is read the way a browser reads it: everything up to the first
	`</script`. When the serialiser forgets to escape `<`, a Prototype file
	that holds `</script>` cuts the block short here and the parse fails. That
	is trap 1, and it is the whole point of reading it this way.
	"""
	opening = '<script id="sketch-data" type="application/json">'
	start = html.find(opening)
	if start < 0:
		raise AssertionError("the served document has no sketch-data slot")

	start += len(opening)
	end = html.find("</script", start)
	if end < 0:
		raise AssertionError("the sketch-data slot is never closed")

	return json.loads(html[start:end])


def shell_slot(html: str) -> dict:
	"""Parse the Viewer shell's boot JSON (`sketch-shell`) out of a served shell page, read the way `data_slot` reads."""
	opening = '<script id="sketch-shell" type="application/json">'
	start = html.find(opening)
	if start < 0:
		raise AssertionError("the served page has no sketch-shell slot")

	start += len(opening)
	end = html.find("</script", start)
	if end < 0:
		raise AssertionError("the sketch-shell slot is never closed")

	return json.loads(html[start:end])


def credential_keys(value, path: str = "") -> list[str]:
	"""Every key, at any depth, that names a credential: a signature or its expiry, a ticket, a CSRF token.

	The frame's payload is read by the Prototype's own code, so it must hold none (sketch/viewer.py frame_payload).
	"""
	found = []
	if isinstance(value, dict):
		for key, item in value.items():
			name = str(key).lower()
			if name in ("exp", "sig") or name.endswith(("_sig", "_exp")) or "ticket" in name or "csrf" in name:
				found.append(f"{path}{key}")
			found += credential_keys(item, f"{path}{key}.")
	elif isinstance(value, list):
		for index, item in enumerate(value):
			found += credential_keys(item, f"{path}{index}.")
	return found


def api_auth_header(user: str) -> dict:
	"""An `Authorization` header that signs an HTTP case in as one test user.

	API keys, not a session id: `frappe.sessions.Session` reads
	`frappe.request.cookies`, and a test has no bound request.

	The keys must be on disk before the web server reads them, because that
	server holds its own database connection.
	"""
	secret = frappe.generate_hash(length=20)
	doc = frappe.get_doc("User", user)
	doc.api_key = frappe.generate_hash(length=20)
	doc.api_secret = secret
	doc.save(ignore_permissions=True)
	frappe.db.commit()
	return {"Authorization": f"token {doc.api_key}:{secret}"}
