# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Add `User.sketch_source`, the first-touch source a signup came from."""

from sketch.install import setup_source_field


def execute():
	setup_source_field()
