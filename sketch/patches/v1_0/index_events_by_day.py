# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""Index `Sketch Event` on (event, creation), the shape every report query reads."""

from sketch.sketch.doctype.sketch_event.sketch_event import on_doctype_update


def execute():
	on_doctype_update()
