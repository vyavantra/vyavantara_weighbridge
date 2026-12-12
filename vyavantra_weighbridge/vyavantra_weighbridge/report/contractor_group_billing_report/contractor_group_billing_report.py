# Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import cstr, flt

from vyavantra_weighbridge.billing import contractor_group_on, group_rate_on
from vyavantra_weighbridge.report_utils import shift_day

# the two bill doctypes a group is billed through, and the doctype of their rows
BILLS = (
	("Tractor", "Tractor Contractor Bill", "Tractor Bill Slip", "c.diesel_qty", "c.diesel_amount"),
	("Todani", "Todani Contractor Bill", "Weighbridge Bill Slip", "0", "0"),
)


# slips of a group's contractors that no bill holds yet: (bill type, bill doctype, its row doctype, the
# contractor field of the slip, the flag the slip gets once billed)
UNBILLED = (
	("Tractor", "Tractor Contractor Bill", "Tractor Bill Slip", "transport_contractor", "tractor_bill"),
	("Todani", "Todani Contractor Bill", "Weighbridge Bill Slip", "cutting_contractor", "todani_bill"),
)
NOT_CREATED = "Bill not created"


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
	billed = filters.bill_status != "Not Billed"
	for bill_type, bill_doctype, child, diesel_qty, diesel_amount in BILLS if billed else ():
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
	if filters.bill_status != "Billed" and (not filters.payment_status or filters.payment_status == "All"):
		rows += unbilled_rows(filters)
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


def unbilled_rows(filters):
	"""What the contractors of the group have brought so far, before any bill exists: the submitted slips that
	no saved bill holds. The group and its rate are those of the slip's day, as a bill would take them; a day
	the group has no rate for shows the tonnage and no amount."""
	rows, groups, rates = [], {}, {}
	for bill_type, bill_doctype, child, party_field, flag in UNBILLED:
		conditions, values = "", {"bill_doctype": bill_doctype}
		if filters.from_date:
			conditions += " and ws.slip_date >= %(from_date)s"
			values["from_date"] = filters.from_date
		if filters.to_date:
			conditions += " and ws.slip_date <= %(to_date)s"
			values["to_date"] = filters.to_date
		slips = frappe.db.sql(
			f"""
			select ws.name as slip, ws.slip_date, ws.vehicle_no as vehicle, ws.net_cane_weight,
				ws.`{party_field}` as contractor, m.contractor_name, {shift_day("ws")} as day
			from `tabWeighment Slip` ws left join `tabContractor Master` m on m.name = ws.`{party_field}`
			where ws.docstatus = 1 and ifnull(ws.`{party_field}`, '') != '' and ifnull(ws.`{flag}`, '') = ''
				and not exists (
					select 1 from `tab{child}` c join `tab{bill_doctype}` b on b.name = c.parent
					where c.parenttype = %(bill_doctype)s and c.slip = ws.name and b.docstatus < 2
				) {conditions}
			""",
			values,
			as_dict=True,
		)
		for s in slips:
			key = (cstr(s.contractor), s.day)
			if key not in groups:
				groups[key] = contractor_group_on(s.contractor, s.day)
			if groups[key] != filters.contractor_group:
				continue
			if s.day not in rates:
				rates[s.day] = group_rate_on(filters.contractor_group, s.day)
			rate = rates[s.day]
			quantity = flt(flt(s.net_cane_weight) / 1000, 3)
			rows.append(frappe._dict(
				bill_type=bill_type, bill=NOT_CREATED, bill_doctype="", bill_status="Not Billed", payment_status="",
				contractor_name=s.contractor_name, slip=s.slip, slip_date=s.slip_date, vehicle=s.vehicle,
				quantity=quantity, rate=rate, amount=flt(quantity * rate, 2) if rate is not None else None,
				diesel_qty=None, diesel_amount=None, net_payable=None,
			))
	return rows
