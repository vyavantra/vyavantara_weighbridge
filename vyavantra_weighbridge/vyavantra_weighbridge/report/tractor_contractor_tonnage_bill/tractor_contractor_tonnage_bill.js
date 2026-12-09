// Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
// For license information, please see license.txt

frappe.query_reports["Tractor Contractor Tonnage Bill"] = {
	filters: [
		{ fieldname: "from_date", label: "पासून", fieldtype: "Date", default: frappe.datetime.month_start() },
		{ fieldname: "to_date", label: "पर्यंत", fieldtype: "Date", default: frappe.datetime.get_today() },
		{ fieldname: "payment_status", label: "पेमेंट स्थिती", fieldtype: "Select", default: "सर्व",
			options: "सर्व\nबाकी\nअंशतः दिलेले\nदिलेले" },
	],
	onload(report) {
		vyavantra.weighbridge.add_report_print_button(report, "Tractor Contractor Tonnage Bill Print");
		vyavantra.weighbridge.add_report_excel_button(report);
	},
	formatter(value, row, column, data, default_formatter) {
		if (data && data.row_type === "summary_head") return value ? `<b>${frappe.utils.escape_html(value)}</b>` : "";
		value = default_formatter(value, row, column, data);
		if (data && data.row_type !== "tractor" && data.row_type !== "summary_row" && value) {
			value = `<b>${value}</b>`;
		}
		return value;
	},
};
