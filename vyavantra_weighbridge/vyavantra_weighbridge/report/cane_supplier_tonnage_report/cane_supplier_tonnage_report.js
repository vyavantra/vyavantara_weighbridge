// Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
// For license information, please see license.txt

frappe.query_reports["Cane Supplier Tonnage Report"] = {
	filters: [
		{ fieldname: "from_date", label: "पासून", fieldtype: "Date", default: frappe.datetime.month_start(), reqd: 1 },
		{ fieldname: "to_date", label: "पर्यंत", fieldtype: "Date", default: frappe.datetime.get_today(), reqd: 1 },
		{ fieldname: "village", label: "गाव", fieldtype: "Link", options: "Village Master" },
		{ fieldname: "payment_status", label: "पेमेंट स्थिती", fieldtype: "Select", default: "सर्व", options: "सर्व\nबाकी\nदिलेले" },
	],
	onload(report) {
		vyavantra.weighbridge.add_report_print_button(report, "Cane Supplier Tonnage Report Print");
		vyavantra.weighbridge.add_report_excel_button(report);
	},
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		return data && data.row_type === "total" && value ? `<b>${value}</b>` : value;
	},
};
