# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Add `User.sketch_photo_source`, so an uploaded photo survives a GitHub sign-in."""

from sketch.install import setup_profile_fields


def execute():
	setup_profile_fields()
