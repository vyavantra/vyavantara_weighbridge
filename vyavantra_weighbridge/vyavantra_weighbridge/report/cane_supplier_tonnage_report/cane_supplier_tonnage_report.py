# Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import cstr, flt, getdate

from vyavantra_weighbridge.report_utils import check_access, shift_day, shift_day_between, slip_day
from vyavantra_weighbridge.vyavantra_weighbridge.doctype.weighment_slip.weighment_slip import get_rate_master_rates

# Marathi option text of the payment filter
PAID = "दिलेले"
UNPAID = "बाकी"


def execute(filters=None):
	check_access()
	filters = frappe._dict(filters or {})
	columns = [
		{"fieldname": "code", "label": "कोड", "fieldtype": "Data", "width": 80},
		{"fieldname": "farmer_name", "label": "शेतकरी नाव", "fieldtype": "Data", "width": 260},
		{"fieldname": "bill_no", "label": "बिल न", "fieldtype": "Data", "width": 100},
		{"fieldname": "village", "label": "गाव", "fieldtype": "Data", "width": 160},
		{"fieldname": "today", "label": "आज Today", "fieldtype": "Float", "precision": 3, "width": 100},
		{"fieldname": "tonnage", "label": "आज अखेर Todate", "fieldtype": "Float", "precision": 3, "width": 120},
		{"fieldname": "amount", "label": "एकूण रक्कम", "fieldtype": "Float", "precision": 2, "width": 130},
	]
	if not (filters.from_date and filters.to_date):
		return columns, []

	village_cond = " and f.village = %(village)s" if filters.get("village") else ""
	slips = frappe.db.sql(
		f"""select ws.farmer, ws.net_cane_weight, ws.slip_date, ws.slip_time, ws.shift, ws.delivery_type
		from `tabWeighment Slip` ws
		inner join `tabCane Supplier` f on f.name = ws.farmer
		where ws.docstatus = 1 and {shift_day_between("ws")} {village_cond}""",
		filters, as_dict=True,
	)
	if not slips:
		return columns, []

	# the rate of the slip's day and delivery type, as the Farmer Bill takes it
	rates, missing = {}, set()
	to_day = getdate(filters.to_date)
	per_farmer = {}
	for s in slips:
		day = slip_day(s.slip_date, s.slip_time, s.shift)
		key = (day, s.delivery_type)
		if key not in rates:
			rates[key] = flt((get_rate_master_rates(day, s.delivery_type) or {}).get("cane_rate"))
			if not rates[key]:
				missing.add((str(day), cstr(s.delivery_type)))
		tons = flt(flt(s.net_cane_weight) / 1000, 3)
		total = per_farmer.setdefault(s.farmer, [0, 0, 0])
		total[0] += tons
		if day == to_day:  # "Today": the slips of the To Date itself
			total[2] += tons
		total[1] += flt(tons * rates[key], 2)
	if missing:
		frappe.msgprint(
			"No Cane Rate Master for: " + ", ".join(f"{d} ({t})" for d, t in sorted(missing)) + ". Those slips are counted at rate 0.",
			indicator="orange",
		)

	farmers = {
		str(f.name): f for f in frappe.db.sql(
			"""select f.name, f.farmer_name, v.village_name from `tabCane Supplier` f
			left join `tabVillage Master` v on v.name = f.village where f.name in %(names)s""",
			{"names": [cstr(n) for n in per_farmer]}, as_dict=True)
	}
	# a bill whose dates lie inside the period, paid or not (a draft one too)
	bills = {}
	for b in frappe.db.sql(
		"""select farmer, name, payment_status from `tabFarmer Bill`
		where docstatus < 2 and from_date >= %(from_date)s and to_date <= %(to_date)s and farmer in %(names)s order by name+0""",
		{"from_date": filters.from_date, "to_date": filters.to_date, "names": [cstr(n) for n in per_farmer]}, as_dict=True):
		bills.setdefault(cstr(b.farmer), []).append(b)

	rows = []
	for farmer in sorted(per_farmer, key=lambda n: int(n) if cstr(n).isdigit() else 0):
		mine = bills.get(cstr(farmer), [])
		paid = any(b.payment_status == "Paid" for b in mine)
		if filters.get("payment_status") == PAID and not paid:
			continue
		if filters.get("payment_status") == UNPAID and paid:
			continue
		f = farmers.get(cstr(farmer)) or frappe._dict()
		rows.append({
			"code": cstr(farmer), "farmer_name": cstr(f.get("farmer_name")), "bill_no": ", ".join(cstr(b.name) for b in mine),
			"village": cstr(f.get("village_name")), "today": flt(per_farmer[farmer][2], 3) or None,
			"tonnage": flt(per_farmer[farmer][0], 3), "amount": flt(per_farmer[farmer][1], 2),
		})
	for i, r in enumerate(rows, 1):
		r["sr_no"] = i
	if rows:
		rows.append({"row_type": "total", "today": flt(sum(flt(r["today"]) for r in rows), 3) or None, "tonnage": flt(sum(r["tonnage"] for r in rows), 3), "amount": flt(sum(r["amount"] for r in rows), 2)})
	return columns, rows
