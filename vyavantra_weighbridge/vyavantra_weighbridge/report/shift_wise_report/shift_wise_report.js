// var, not const: report scripts run as global scripts, where a second const of one name is an error
var SWR_PRINT_FORMAT = "Shift Wise Report Print";

frappe.query_reports["Shift Wise Report"] = {
	filters: [
		{ fieldname: "report_date", label: __("Report Date"), fieldtype: "Date", default: frappe.datetime.get_today(), reqd: 1,
			description: __("A shift that runs past midnight counts in the day it started") },
		{ fieldname: "season_start", label: __("Season Start (for To Date)"), fieldtype: "Date",
			description: __("Defaults to 1 October of the season") },
	],
	onload(report) {
		load_heading(report);
		// the Print and PDF dialogs start with this format chosen; a Report has no field for it
		if (report.report_doc) report.report_doc.default_print_format = SWR_PRINT_FORMAT;
		add_print_button(report);
	},
};

// One click instead of menu -> Print -> settings: prints in the Shift Wise format, landscape. The menu's own
// Print is still there for anyone who wants to change those.
function add_print_button(report) {
	if (!frappe.model.can_print((report.report_doc || {}).ref_doctype || "Weighment Slip")) return;
	report.page.add_inner_button(__("Print"), () => {
		if (!report.data || !report.data.length) {
			return frappe.msgprint(__("Nothing to print yet. Wait for the report to load."));
		}
		report.print_report(
			Object.assign({}, locals[":Print Settings"]["Print Settings"], {
				print_format: SWR_PRINT_FORMAT,
				orientation: "Landscape",
				with_letter_head: 0,
				letter_head: null,
				letter_head_name: null,
				include_filters: 0,
				pick_columns: 0,
				columns: null,
			})
		);
	}, null, "primary");
}

function load_heading(report) {
	frappe.call("vyavantra_weighbridge.report_utils.get_report_heading").then((r) => {
		report.wb_heading = r.message || {};
	});
}
