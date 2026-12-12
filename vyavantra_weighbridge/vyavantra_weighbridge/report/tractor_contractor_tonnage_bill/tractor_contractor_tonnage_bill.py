# Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import cstr, flt, formatdate

from vyavantra_weighbridge.duplicates import vehicle_key

STATUS = {"सर्व": None, "बाकी": "Unpaid", "अंशतः दिलेले": "Partly Paid", "दिलेले": "Paid"}

COLUMNS = [
	("name", "वाहतूकदाराचे नाव", "Data", 220),
	("vehicle_no", "वाहन नं.", "Data", 120),
	("tonnage", "एकूण टनेज", "Float", 110),
	("diesel_ltr", "डिझेल लिटर", "Float", 100),
	("total_amount", "एकूण वाहतूक रक्कम", "Currency", 120),
	("deposit", "वजा होणारी 10% डिपॉझिट रक्कम", "Currency", 110),
	("after_deposit", "डिपॉझिट वजा जाता शिल्लक रक्कम", "Currency", 150),
	("diesel_amount", "दिलेले डिझेल होणारी रक्कम प्रती ली 100 रु", "Currency", 140),
	("deposit_diesel", "डिपॉझिट आणि डिझेल यांची होणारी एकूण वजावट रक्कम", "Currency", 150),
	("after_all", "दिलेले डिझेल होणारी रक्कम कपात वजा शिल्लक", "Currency", 160),
	("final", "निव्वळ देय रक्कम", "Currency", 120),
]
NUM = [c[0] for c in COLUMNS[2:]]


def execute(filters=None):
	filters = frappe._dict(filters or {})
	columns = [{"fieldname": f, "label": l, "fieldtype": t, "width": w} for f, l, t, w in COLUMNS]
	rows = contractor_rows(filters)
	total = {"row_type": "total", "name": "एकूण"}
	for f in NUM:
		total[f] = sum(flt(r.get(f)) for r in rows if r["row_type"] == "contractor")
	if rows:
		rows.append(total)
	rows += summary_rows()
	return columns, rows


def derived(r, deposit, diesel_amount, total_amount):
	r["after_deposit"] = flt(total_amount) - flt(deposit)
	r["deposit_diesel"] = flt(deposit) + flt(diesel_amount)
	r["after_all"] = flt(total_amount) - flt(deposit) - flt(diesel_amount)


def contractor_rows(filters):
	cond, val = "", {"from": filters.get("from_date"), "to": filters.get("to_date")}
	status = STATUS.get(filters.get("payment_status") or "सर्व", filters.get("payment_status"))
	if filters.get("from_date"):
		cond += " and b.from_date >= %(from)s"
	if filters.get("to_date"):
		cond += " and b.to_date <= %(to)s"
	if status:
		cond += " and b.payment_status = %(status)s"
		val["status"] = status
	bills = frappe.db.sql(
		f"""select b.name, b.contractor, b.contractor_name, b.total_quantity, b.total_diesel_qty, b.total_amount,
			b.deposit_deduction, b.other_deduction, b.net_payable
		from `tabTractor Contractor Bill` b where b.docstatus < 2 {cond}
		order by b.contractor_name, b.from_date""", val, as_dict=True)
	if not bills:
		return []
	groups = {}
	for b in bills:
		g = groups.setdefault(b.contractor, {"name": b.contractor_name or b.contractor, "bills": []})
		g["bills"].append(b)
	slips = frappe.db.sql(
		"""select s.parent, s.vehicle from `tabTractor Bill Slip` s
		where s.parent in %(p)s and s.parenttype = 'Tractor Contractor Bill' and ifnull(s.vehicle, '') != ''
		group by s.parent, s.vehicle order by s.vehicle""", {"p": [cstr(b.name) for b in bills]}, as_dict=True)
	rows = []
	for c, g in groups.items():
		names = {cstr(b.name) for b in g["bills"]}  # bill names are integers, the child rows keep them as text
		sums = lambda k: sum(flt(b[k]) for b in g["bills"])
		# every tractor the contractor was billed for, in the one row: "MH11AB1, MH11AB2"
		# (older records spell one vehicle two ways, MH11 7749 and MH11-7749: it is listed once)
		vehicles = list({vehicle_key(s.vehicle): s.vehicle for s in slips if cstr(s.parent) in names}.values())
		r = {"row_type": "contractor", "name": g["name"], "vehicle_no": ", ".join(vehicles),
			"tonnage": sums("total_quantity"), "diesel_ltr": sums("total_diesel_qty"), "total_amount": sums("total_amount"),
			"deposit": sums("deposit_deduction"), "diesel_amount": sums("other_deduction"), "final": sums("net_payable")}
		derived(r, r["deposit"], r["diesel_amount"], r["total_amount"])
		rows.append(r)
	return rows


def summary_rows():
	"""One row per billing period: first the periods billed in the earlier software (Weighbridge Settings),
	then every (from, to) pair found on the bills here, whatever their payment status."""
	settings = frappe.get_single("Weighbridge Settings")
	periods = []
	for p in settings.get("tractor_earlier_periods") or []:
		r = {"d": (p.from_date, p.to_date), "tonnage": p.total_tonnage, "diesel_ltr": p.diesel_qty,
			"total_amount": p.total_amount, "deposit": p.deposit_deduction, "diesel_amount": p.diesel_amount,
			"final": p.net_payable}
		periods.append(r)
	for b in frappe.db.sql(
		"""select from_date, to_date, sum(total_quantity) tonnage, sum(total_diesel_qty) diesel_ltr,
			sum(total_amount) total_amount, sum(deposit_deduction) deposit, sum(other_deduction) diesel_amount,
			sum(net_payable) final
		from `tabTractor Contractor Bill` where docstatus < 2 group by from_date, to_date""", as_dict=True):
		periods.append({"d": (b.from_date, b.to_date), **{k: b[k] for k in NUM if k in b}})
	if not periods:
		return []
	periods.sort(key=lambda r: (r["d"][0], r["d"][1]))
	out = [{"row_type": "summary", "name": "एकूण सारांश (कारखाना सुरू झाल्यापासून)"}]
	# the column headings again, above the periods (the table's own heading is far up by now)
	out.append({"row_type": "summary_head", "name": "कालावधी", **{f: l for f, l, _t, _w in COLUMNS[2:]}})
	total = {"row_type": "total", "name": "एकूण"}
	for p in periods:
		r = {"row_type": "summary_row", "name": f"{formatdate(p['d'][0], 'dd/mm/yyyy')} ते {formatdate(p['d'][1], 'dd/mm/yyyy')}"}
		for f in ("tonnage", "diesel_ltr", "total_amount", "deposit", "diesel_amount", "final"):
			r[f] = flt(p.get(f))
		derived(r, r["deposit"], r["diesel_amount"], r["total_amount"])
		out.append(r)
	for f in NUM:
		total[f] = sum(flt(r.get(f)) for r in out if r.get("row_type") == "summary_row")
	out.append(total)
	return out
