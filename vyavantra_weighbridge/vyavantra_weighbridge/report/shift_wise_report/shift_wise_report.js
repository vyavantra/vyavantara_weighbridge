frappe.query_reports["Shift Wise Report"] = {
	filters: [
		{ fieldname: "report_date", label: __("Report Date"), fieldtype: "Date", default: frappe.datetime.get_today(), reqd: 1,
			description: __("A shift that runs past midnight counts in the day it started") },
		{ fieldname: "season_start", label: __("Season Start (for To Date)"), fieldtype: "Date",
			description: __("Defaults to 1 October of the season") },
	],
	onload(report) {
		load_heading(report);
		vyavantra.weighbridge.add_report_print_button(report, "Shift Wise Report Print");
	},
};

function load_heading(report) {
	frappe.call("vyavantra_weighbridge.report_utils.get_report_heading").then((r) => {
		report.wb_heading = r.message || {};
	});
}
