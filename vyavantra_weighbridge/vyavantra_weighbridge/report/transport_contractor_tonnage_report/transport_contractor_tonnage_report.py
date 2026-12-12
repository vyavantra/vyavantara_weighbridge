# Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import cint, cstr, flt

from vyavantra_weighbridge.duplicates import vehicle_key
from vyavantra_weighbridge.report_utils import check_access, shift_day_between

UNASSIGNED = "Unassigned"


def execute(filters=None):
	check_access()
	filters = frappe._dict(filters or {})
	columns = [
		{"fieldname": "contractor_name", "label": "वाहतूकदाराचे नाव", "fieldtype": "Data", "width": 280},
		{"fieldname": "vehicle_no", "label": "वाहन नं.", "fieldtype": "Data", "width": 240},
		{"fieldname": "tonnage", "label": "एकूण टनेज", "fieldtype": "Float", "precision": 3, "width": 120},
	]
	if not (filters.from_date and filters.to_date):
		return columns, []

	slips = frappe.db.sql(
		f"""select ifnull(ws.transport_contractor, '') contractor, ws.net_cane_weight, ws.vehicle, ws.vehicle_no
		from `tabWeighment Slip` ws where ws.docstatus = 1 and {shift_day_between("ws")}""",
		filters, as_dict=True,
	)
	if not slips:
		return columns, []

	numbers = dict(frappe.db.sql("select name, tractor_number from `tabTractor Number`"))
	per = {}
	for s in slips:
		c = per.setdefault(cstr(s.contractor), {"kg": 0, "vehicles": {}})
		c["kg"] += flt(s.net_cane_weight)
		number = numbers.get(s.vehicle) or s.vehicle_no
		if number:
			# (older records spell one vehicle two ways, MH11 7749 and MH11-7749: it is listed once)
			c["vehicles"].setdefault(vehicle_key(number), number)

	names = {cstr(n): v for n, v in frappe.db.sql(
		"select name, contractor_name from `tabContractor Master` where name in %s", [tuple(k for k in per if k) or ("",)])}
	rows = []
	# by Contractor Master id; the slips without a transport contractor come last
	for key in sorted((k for k in per if k), key=lambda k: cint(k)) + ([""] if "" in per else []):
		c = per[key]
		rows.append({
			"contractor_name": cstr(names.get(key) or key) if key else UNASSIGNED,
			"vehicle_no": ", ".join(sorted(c["vehicles"].values())),
			"tonnage": flt(c["kg"] / 1000, 3),
		})
	for i, r in enumerate(rows, 1):
		r["sr_no"] = i
	rows.append({"row_type": "total", "tonnage": flt(sum(r["tonnage"] for r in rows), 3)})
	return columns, rows
