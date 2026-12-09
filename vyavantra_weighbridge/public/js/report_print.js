// Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
// For license information, please see license.txt

/* A Print button for a weighbridge report.

   Printing a report meant the menu, Print, and a settings dialog. This puts a Print button on the
   toolbar that prints in the report's own print format, landscape, in one click - and makes the
   same format the one the menu's Print and PDF dialogs start with. The menu's Print is still there
   for anyone who wants other settings.

   Used from each report's onload:  vyavantra.weighbridge.add_report_print_button(report, "<Print Format>")
   The format has to be a JS print format of that report. */

frappe.provide("vyavantra.weighbridge");

vyavantra.weighbridge.add_report_print_button = function (report, print_format) {
	// a Report has no field for a default format; the menu dialogs read it from the report doc
	if (report.report_doc) report.report_doc.default_print_format = print_format;
	if (!frappe.model.can_print((report.report_doc || {}).ref_doctype || "Weighment Slip")) return;

	report.page.add_inner_button(
		__("Print"),
		() => {
			if (!report.data || !report.data.length) {
				return frappe.msgprint(__("Nothing to print yet. Wait for the report to load."));
			}
			report.print_report(
				Object.assign({}, locals[":Print Settings"]["Print Settings"], {
					print_format,
					orientation: "Landscape",
					with_letter_head: 0,
					letter_head: null,
					letter_head_name: null,
					include_filters: 0,
					pick_columns: 0,
					columns: null,
				})
			);
		},
		null,
		"primary"
	);
};


/* "Export Excel": an .xlsx laid out like the report's print format (vyavantra_weighbridge.excel_export).
   Used from each report's onload:  vyavantra.weighbridge.add_report_excel_button(report) */
vyavantra.weighbridge.add_report_excel_button = function (report) {
	report.page.add_inner_button(__("Export Excel"), () => {
		if (!report.data || !report.data.length) {
			return frappe.msgprint(__("Nothing to export yet. Wait for the report to load."));
		}
		open_url_post("/api/method/vyavantra_weighbridge.excel_export.download", {
			report_name: report.report_name,
			filters: JSON.stringify(report.get_filter_values()),
		});
	});
};
