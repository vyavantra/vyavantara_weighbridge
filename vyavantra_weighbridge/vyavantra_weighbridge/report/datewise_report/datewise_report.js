frappe.query_reports["Datewise Report"] = {
	filters: [
		{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date", default: frappe.datetime.add_days(frappe.datetime.get_today(), -30), reqd: 1 },
		{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date", default: frappe.datetime.get_today(), reqd: 1 },
	],
	onload(report) {
		load_heading(report);
		// the Print and PDF dialogs start with this format chosen; a Report has no field for it
		if (report.report_doc) report.report_doc.default_print_format = "Datewise Report Print";
	},
};

function load_heading(report) {
	frappe.call("vyavantra_weighbridge.report_utils.get_report_heading").then((r) => {
		report.wb_heading = r.message || {};
	});
}
