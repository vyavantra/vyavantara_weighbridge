# Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
# For license information, please see license.txt

import frappe
from frappe import _

# the two bill doctypes a group is billed through, and the doctype of their rows
BILLS = (
	("Tractor", "Tractor Contractor Bill", "Tractor Bill Slip", "c.diesel_qty", "c.diesel_amount"),
	("Todani", "Todani Contractor Bill", "Weighbridge Bill Slip", "0", "0"),
)


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.contractor_group:
		frappe.throw(_("Select a Contractor Group"))
	return get_columns(), get_data(filters)


def get_columns():
	return [
		{"label": _("Bill Type"), "fieldname": "bill_type", "fieldtype": "Data", "width": 80},
		{"label": _("Bill"), "fieldname": "bill", "fieldtype": "Dynamic Link", "options": "bill_doctype", "width": 90},
		{"label": _("Bill Doctype"), "fieldname": "bill_doctype", "fieldtype": "Data", "hidden": 1},
		{"label": _("Bill Status"), "fieldname": "bill_status", "fieldtype": "Data", "width": 90},
		{"label": _("Payment"), "fieldname": "payment_status", "fieldtype": "Data", "width": 90},
		{"label": _("Contractor"), "fieldname": "contractor_name", "fieldtype": "Data", "width": 160},
		{"label": _("Slip"), "fieldname": "slip", "fieldtype": "Link", "options": "Weighment Slip", "width": 70},
		{"label": _("Date"), "fieldname": "slip_date", "fieldtype": "Date", "width": 95},
		{"label": _("Vehicle"), "fieldname": "vehicle", "fieldtype": "Data", "width": 110},
		{"label": _("Net Weight (Ton)"), "fieldname": "quantity", "fieldtype": "Float", "precision": 3, "width": 110},
		{"label": _("Rate (per Ton)"), "fieldname": "rate", "fieldtype": "Currency", "width": 100},
		{"label": _("Amount"), "fieldname": "amount", "fieldtype": "Currency", "width": 110},
		{"label": _("Diesel (L)"), "fieldname": "diesel_qty", "fieldtype": "Float", "precision": 2, "width": 90},
		{"label": _("Diesel Amount"), "fieldname": "diesel_amount", "fieldtype": "Currency", "width": 110},
		{"label": _("Net Payable"), "fieldname": "net_payable", "fieldtype": "Currency", "width": 120},
	]


def get_data(filters):
	"""Every row of every saved, not cancelled bill that was billed under the group.

	The report reads the bills, not the slips: a slip shows up once it is in a bill, whatever the
	bill's payment status is, and keeps the group and rate it was billed with even if the contractor
	moves to another group later.
	"""
	rows = []
	for bill_type, bill_doctype, child, diesel_qty, diesel_amount in BILLS:
		conditions = ["c.contractor_group = %(group)s", "b.docstatus < 2", "c.parenttype = %(bill_doctype)s"]
		values = {"group": filters.contractor_group, "bill_doctype": bill_doctype}
		if filters.from_date:
			conditions.append("c.slip_date >= %(from_date)s")
			values["from_date"] = filters.from_date
		if filters.to_date:
			conditions.append("c.slip_date <= %(to_date)s")
			values["to_date"] = filters.to_date
		if filters.payment_status and filters.payment_status != "All":
			conditions.append("b.payment_status = %(payment_status)s")
			values["payment_status"] = filters.payment_status
		rows += frappe.db.sql(
			f"""
			select '{bill_type}' as bill_type, b.name as bill, '{bill_doctype}' as bill_doctype,
				if(b.docstatus = 1, 'Submitted', 'Draft') as bill_status, b.payment_status,
				b.contractor_name, c.slip, c.slip_date, c.vehicle, c.quantity, c.rate, c.amount,
				{diesel_qty} as diesel_qty, {diesel_amount} as diesel_amount,
				b.net_payable
			from `tab{child}` c join `tab{bill_doctype}` b on b.name = c.parent
			where {" and ".join(conditions)}
			""",
			values,
			as_dict=True,
		)
	rows.sort(key=lambda r: (r.slip_date, r.bill_type, int(r.bill) if str(r.bill).isdigit() else 0, str(r.slip or "")))
	# Net Payable belongs to the whole bill (after diesel, deposit, advance and the rest), so it sits on the
	# first row of each bill only; the total row then adds every bill once
	shown = set()
	for r in rows:
		key = (r.bill_doctype, r.bill)
		if key in shown:
			r.net_payable = None
		shown.add(key)
	return rows
