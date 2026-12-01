# Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import add_days, getdate, nowdate

from vyavantra_weighbridge.report_utils import check_access, default_season_start, delivery_types, opening_totals, tons

SHIFT_LABELS = ("First Shift", "Second Shift", "Third Shift")


def execute(filters=None):
	check_access()
	filters = frappe._dict(filters or {})
	report_date = getdate(filters.report_date or nowdate())
	start = getdate(filters.season_start) if filters.season_start else default_season_start(report_date)
	shifts = frappe.get_all("Weighbridge Shift", filters={"disabled": 0}, pluck="name", order_by="start_time asc, name asc")[:3]

	# A slip belongs to the day its shift began. A shift that runs past midnight - 8 PM to 4 AM - belongs to the
	# day it started, so the slips of 2 December before 4 AM count in the third shift of 1 December. Whether a
	# shift crosses midnight, and where it ends, is read from the Weighbridge Shift master. The query reaches one
	# day past the report date for exactly those early-morning slips.
	rows = frappe.db.sql(
		"""select date_sub(w.slip_date, interval
				if(s.start_time > s.end_time and w.slip_time < s.end_time, 1, 0) day) as shift_day,
			ifnull(w.shift, '') shift, w.delivery_type, count(*) nos, sum(w.net_cane_weight) kg
		from `tabWeighment Slip` w left join `tabWeighbridge Shift` s on s.name = w.shift
		where w.docstatus = 1 and w.net_cane_weight > 0 and w.slip_date between %(start)s and %(after)s
		group by shift_day, w.shift, w.delivery_type
		having shift_day between %(start)s and %(day)s""",
		{"start": start, "day": report_date, "after": add_days(report_date, 1)}, as_dict=True,
	)
	keys = ["s%d" % i for i in range(3)] + ["today", "yest", "todate"]
	opening = opening_totals(report_date, start)
	types = delivery_types([r.delivery_type for r in rows] + list(opening))
	acc = {t: {k: [0, 0.0] for k in keys} for t in types}
	for name, (nos, kg) in opening.items():
		for c in ("yest", "todate"):
			acc[name][c][0] += nos
			acc[name][c][1] += kg
	for r in rows:
		a = acc[r.delivery_type or ""]
		cells = ["todate"]
		if r.shift_day == report_date:
			cells.append("today")
			if r.shift in shifts:
				cells.append("s%d" % shifts.index(r.shift))
		else:
			cells.append("yest")
		for c in cells:
			a[c][0] += r.nos
			a[c][1] += r.kg or 0

	columns = [{"fieldname": "delivery_type", "label": _("Delivery Type"), "fieldtype": "Data", "width": 200}]
	for k, label in zip(keys, list(SHIFT_LABELS) + ["Today", "Till Yesterday", "To Date"]):
		columns += [
			{"fieldname": k + "_nos", "label": _("{0} - Nos").format(_(label)), "fieldtype": "Int", "width": 90},
			{"fieldname": k + "_ton", "label": _("{0} - Tonnage").format(_(label)), "fieldtype": "Float", "precision": 3, "width": 120},
		]
	data, total = [], {"delivery_type": _("Total")}
	for t in types:
		row = {"delivery_type": t or _("(No Delivery Type)")}
		for k in keys:
			row[k + "_nos"], row[k + "_ton"] = acc[t][k][0], tons(acc[t][k][1])
			total[k + "_nos"] = total.get(k + "_nos", 0) + acc[t][k][0]
			total[k + "_ton"] = round(total.get(k + "_ton", 0) + tons(acc[t][k][1]), 3)
		data.append(row)
	data.append(total)
	return columns, data
