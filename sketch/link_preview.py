"""The link preview a chat app or social site draws for the SPA's pages.

A crawler is a Guest that runs no script, so the card it draws for
sketch.frappe.io, /feed or /changelog comes from the served <head> alone. The
site root sends a Guest to /feed, so a shared root link shows /feed's card.

The text and the image can be changed from the desk, without a deploy, through
core's Website Route Meta. The record named "/" applies to every page here, and
a record named after a route ("feed" or "/feed") applies to that page on top of
it. Each row's key is a tag name and its value replaces that tag's default; a
key with no default is added.
"""

import frappe
from frappe.utils import escape_html
from markupsafe import Markup

from sketch import prototype
from sketch.viewer import meta_tag

TITLE = "Frappe Sketch"
DESCRIPTION = (
	"The open-source design tool for the agent era. Design with your agent: compare, comment and collaborate."
)

#: Made from the README hero (`.github/images/hero-light.webp`), padded with its
#: own grey to the 1.91:1 card every site draws.
IMAGE_PATH = "/assets/sketch/images/link-preview.jpg"
IMAGE_SIZE = (1200, 630)
IMAGE_ALT = "Frappe Sketch: design with your agent, then compare, comment and collaborate."

#: The Website Route Meta record that applies to every page served here.
SITE_WIDE_ROUTE = "/"

#: Tags that describe the default image, and are wrong for any other one.
IMAGE_DETAILS = ("og:image:width", "og:image:height", "og:image:alt")


def head_html(path: str) -> str:
	"""The <meta> tags for the page at `path` ("/" for the site root)."""
	return "\n    ".join(
		# A desk key is typed by hand, so it is escaped like the content.
		meta_tag("property" if key.startswith("og:") else "name", escape_html(key), value)
		for key, value in tags(path).items()
	)


def tags(path: str) -> dict[str, str]:
	"""Tag name to content: the defaults, then the desk's rows over them."""
	result = defaults(path)
	overrides = desk_overrides(path)
	if overrides.get("og:image"):
		for key in IMAGE_DETAILS:
			result.pop(key, None)

	for key, value in overrides.items():
		result[key] = absolute(value) if key in ("og:image", "twitter:image") else value

	return result


def defaults(path: str) -> dict[str, str]:
	site = prototype.site_url()
	return {
		"description": DESCRIPTION,
		"twitter:card": "summary_large_image",
		"og:type": "website",
		"og:site_name": TITLE,
		"og:title": TITLE,
		"og:description": DESCRIPTION,
		"og:url": f"{site}{path}",
		"og:image": f"{site}{IMAGE_PATH}",
		"og:image:width": str(IMAGE_SIZE[0]),
		"og:image:height": str(IMAGE_SIZE[1]),
		"og:image:alt": IMAGE_ALT,
	}


def desk_overrides(path: str) -> dict[str, str]:
	"""The rows of the site-wide record, then the route's own, in row order.

	Core's own pages read a record named without the slash ("feed"), but the
	desk saves what was typed, so "/feed" counts too.

	Values are read the way core's `meta_block.html` reads them: tags stripped
	and entities decoded, because saving a Text field sanitises it into HTML
	("Q&A" is stored as "Q&amp;A"). `meta_tag` escapes them again.
	"""
	routes = [SITE_WIDE_ROUTE]
	if path.strip("/"):
		routes += [path.strip("/"), "/" + path.strip("/")]

	rows = frappe.get_all(
		"Website Meta Tag",
		filters={"parenttype": "Website Route Meta", "parent": ("in", routes)},
		fields=["parent", "key", "value"],
		order_by="idx asc",
	)
	rows.sort(key=lambda row: routes.index(row.parent))
	return {row.key: Markup(row.value or "").striptags() for row in rows if row.key}


def absolute(url: str) -> str:
	"""A desk upload is stored as /files/x.jpg; a crawler needs the full URL."""
	return f"{prototype.site_url()}{url}" if url.startswith("/") else url
