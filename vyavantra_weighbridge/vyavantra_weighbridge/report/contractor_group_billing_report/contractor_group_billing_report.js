// Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
// For license information, please see license.txt

frappe.query_reports["Contractor Group Billing Report"] = {
	filters: [
		{ fieldname: "contractor_group", label: __("Contractor Group"), fieldtype: "Link", options: "Contractor Group", reqd: 1 },
		{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date", default: frappe.datetime.month_start() },
		{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date", default: frappe.datetime.get_today() },
		{ fieldname: "payment_status", label: __("Payment Status"), fieldtype: "Select", default: "All",
			options: "All\nUnpaid\nPartly Paid\nPaid" },
		{ fieldname: "bill_status", label: __("Bill Status"), fieldtype: "Select", default: "All",
			options: "All\nBilled\nNot Billed" },
	],
};
