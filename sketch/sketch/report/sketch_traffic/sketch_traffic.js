// Copyright (c) 2026, Faris Ansari and contributors
// For license information, please see license.txt

frappe.query_reports["Sketch Traffic"] = {
	filters: [
		{
			fieldname: "days",
			label: __("Window (days)"),
			fieldtype: "Int",
			default: 30,
			reqd: 1,
		},
		{
			fieldname: "source",
			label: __("First came from"),
			fieldtype: "Data",
			description: __("Repeat use only. linkedin, direct, unknown, ... Empty for everyone."),
		},
	],
	formatter: function (value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (column.fieldname === "group") {
			value = `<span style="font-weight:500">${value}</span>`;
		}
		return value;
	},
};
