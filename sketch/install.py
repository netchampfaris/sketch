"""Site setup for Sketch.

`after_install` runs once when the app is installed. `setup_site_settings` is
also safe to call by hand on a live site:

    bench --site sketch.localhost execute sketch.install.setup_site_settings
"""

import frappe

SKETCH_ROLE = "Sketch User"
GITHUB_LOGIN_KEY = "github"

APP_NAME = "Sketch"
APP_LOGO = "/assets/sketch/images/sketch-logo.svg"
FAVICON = "/assets/sketch/images/sketch-favicon.svg"
#: The tab icon tag for every page Sketch writes its own <head> for. Pages Frappe renders read `FAVICON` from
#: Website Settings instead; the SPA's frontend/index.html carries the same tag as static HTML.
ICON_LINK = f'<link rel="icon" type="image/svg+xml" href="{FAVICON}" />'


def after_install() -> None:
	setup_site_settings()
	setup_github_login()
	setup_profile_fields()
	setup_source_field()


def setup_source_field() -> None:
	"""Add `User.sketch_source`: where a person first came from, set once at signup (`sketch.visits`).

	Empty for every account made before it existed; the funnel reads that as `unknown`.
	"""
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	from sketch import profile, visits

	create_custom_fields(
		{
			"User": [
				{
					"fieldname": visits.SOURCE_FIELD,
					"label": "Sketch Source",
					"fieldtype": "Data",
					"insert_after": profile.PHOTO_SOURCE_FIELD,
					"read_only": 1,
				}
			]
		}
	)


def setup_profile_fields() -> None:
	"""Add `User.sketch_photo_source`: which photo a person shows (`sketch.profile`).

	Empty reads as GitHub, so every existing user keeps the picture they have.
	Safe to run again: `create_custom_fields` updates the field in place.
	"""
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	from sketch import profile

	create_custom_fields(
		{
			"User": [
				{
					"fieldname": profile.PHOTO_SOURCE_FIELD,
					"label": "Sketch Photo Source",
					"fieldtype": "Select",
					"options": f"{profile.GITHUB}\n{profile.UPLOAD}",
					"default": profile.GITHUB,
					"insert_after": "user_image",
					"read_only": 1,
				}
			]
		}
	)


def setup_site_settings() -> None:
	"""Brand the site, point Portal Settings at the Sketch User role, and shut
	the email login.

	`frappe/utils/oauth.py:347` reads `Portal Settings.default_role` and gives
	the new GitHub user that one role. The field has no default, so a sign-up
	gets no role until this runs.

	Website Settings `disable_signup` is left alone on purpose. It stays 1.
	"""
	set_branding()

	if not frappe.db.exists("Role", SKETCH_ROLE):
		frappe.log_error(
			title="Sketch setup",
			message=f"Role {SKETCH_ROLE} is missing. Portal Settings default_role not set.",
		)
		return

	settings = frappe.get_single("Portal Settings")
	if settings.default_role != SKETCH_ROLE:
		settings.default_role = SKETCH_ROLE
		settings.flags.ignore_permissions = True
		settings.save()
		frappe.db.commit()

	disable_email_login()


def set_branding() -> None:
	"""Put the Sketch marks on every page that comes before the app.

	Each field feeds one surface:

	* `app_name` is the brand name in outgoing mail
	  (`frappe/email/email_body.py:710`).
	* `app_logo` is the logo on `/login` (`frappe/www/login.html:82`), on
	  `/update-password` (`frappe/www/update-password.html:18`), and in mail
	  (`frappe/email/email_body.py:706`). `get_app_logo` reads this field
	  first (`frappe/core/doctype/navbar_settings/navbar_settings.py:30`).
	* `favicon` is the tab icon on every web page
	  (`frappe/templates/base.html:15`).
	* `title_prefix` is the tab title. `set_title_with_prefix` turns `Login`
	  into `Sketch - Login`
	  (`frappe/website/page_renderers/base_template_page.py:43`). `app_name`
	  does not touch the tab title.
	* `splash_image` is the mark the login page shows after a sign-in
	  (`frappe/templates/includes/login/login.js:324`).

	The save is skipped when every field already holds the value, so a second
	run writes nothing. `WebsiteSettings.on_update` clears the cache
	(`frappe/website/doctype/website_settings/website_settings.py:145`).

	`disable_signup` stays 1. Sketch signs people in with GitHub only.
	"""
	values = {
		"app_name": APP_NAME,
		"app_logo": APP_LOGO,
		"favicon": FAVICON,
		"title_prefix": APP_NAME,
		"splash_image": APP_LOGO,
	}

	settings = frappe.get_single("Website Settings")
	if all(settings.get(field) == value for field, value in values.items()):
		return

	settings.update(values)
	settings.flags.ignore_permissions = True
	settings.save()
	frappe.db.commit()


def disable_email_login() -> None:
	"""Hide the email and password form on `/login`, once GitHub can sign people in.

	Sketch signs people in with GitHub only. System Settings
	`disable_user_pass_login` hides the form (`frappe/www/login.html:9`) and
	also refuses `/api/method/login` (`frappe/auth.py:151`).
	`login_with_email_link` goes off with it, because that button carries its
	own email field.

	It waits for an enabled GitHub key. `SystemSettings.validate_user_pass_login`
	refuses every save of System Settings while password login is off and no
	Social Login Key is enabled, and the GitHub key is created disabled
	(`setup_github_login`). Until the credentials are in, Administrator signs in
	with a password, and Sketch's own `/login` still shows no password form.
	`github_key_changed` calls this again the moment the key is enabled.

	The writes go through `frappe.db.set_single_value`, not `Document.save`, so
	nothing else in System Settings is validated or touched.
	"""
	if not github_login_enabled():
		return

	turn_off_password_login()
	frappe.db.commit()


def turn_off_password_login() -> None:
	frappe.db.set_single_value("System Settings", "disable_user_pass_login", 1)
	frappe.db.set_single_value("System Settings", "login_with_email_link", 0)


def github_login_enabled() -> bool:
	return bool(
		frappe.db.exists("Social Login Key", {"social_login_provider": "GitHub", "enable_social_login": 1})
	)


def github_key_changed(doc, method=None) -> None:
	"""The `Social Login Key.on_update` hook: password login goes off the moment GitHub is enabled.

	Only that moment. A later save of the enabled key (a new client secret) leaves the
	login settings as the admin set them. Turning the key off later leaves password
	login off too: opening it again is the admin's call, never a side effect.
	"""
	if (
		doc.social_login_provider == "GitHub"
		and doc.enable_social_login
		and doc.has_value_changed("enable_social_login")
	):
		# The key's own save commits this with it.
		turn_off_password_login()


def setup_github_login() -> None:
	"""Create the GitHub `Social Login Key` if the site has none.

	The record holds the preset GitHub URLs and `sign_ups = "Allow"`. That one
	field opens sign-up for GitHub only, because `provider_allows_signup` reads
	the key before it reads Website Settings. Website Settings `disable_signup`
	stays 1.

	The record is created disabled. A person sets `client_id` and
	`client_secret` by hand, one time, from the GitHub OAuth App. This code
	never writes a credential. `validate` refuses to save an enabled key with a
	blank client id, so the login stays off until the credentials are in place.
	"""
	if frappe.db.exists("Social Login Key", GITHUB_LOGIN_KEY):
		return

	key = frappe.new_doc("Social Login Key")
	key.get_social_login_provider("GitHub", initialize=True)
	key.social_login_provider = "GitHub"
	key.enable_social_login = 0
	key.sign_ups = "Allow"
	key.flags.ignore_permissions = True
	key.insert()
	frappe.db.commit()
