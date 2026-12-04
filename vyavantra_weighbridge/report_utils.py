# Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import add_days, cint, flt, getdate, to_timedelta


def delivery_types(extra=()):
	"""The rows of a report by Delivery Type: every enabled type, then any other in `extra` - a disabled
	type that still has slips, or slips with none - so that nothing is missing from the total."""
	types = frappe.get_all("Delivery Type", filters={"disabled": 0}, pluck="name", order_by="creation asc")
	for name in extra:
		if (name or "") not in types:
			types.append(name or "")
	return types


def tons(kg):
	return round(flt(kg) / 1000.0, 3)


def default_season_start(d):
	"""Sugar season starts on 1 October."""
	d = getdate(d)
	return getdate("%s-10-01" % (d.year if d.month >= 10 else d.year - 1))


def opening_totals(report_date, season_start):
	"""{delivery type: (nos, kg)} brought over from the software used earlier, as it applies to a report.

	The totals in Weighbridge Settings count up to the Opening As On Date. They belong to a report of
	that date or later whose season includes it - so an earlier report does not show them, and the
	next season starts clean without anyone having to remove them.
	"""
	settings = frappe.get_cached_doc("Weighbridge Settings")
	as_on = settings.get("opening_as_on_date")
	if not as_on or not getdate(season_start) <= getdate(as_on) <= getdate(report_date):
		return {}
	return {row.delivery_type: (cint(row.nos), flt(row.tonnage) * 1000) for row in settings.get("opening_totals") or []}


def shift_day(ref, date="slip_date", time="slip_time", shift="shift"):
	"""SQL for the day a slip belongs to: the day its shift began. A shift that runs past midnight (8 PM to
	4 AM) belongs to the day it started, so a slip of 2 December before 4 AM counts for 1 December. Whether
	a shift crosses midnight, and where it ends, is read from the Weighbridge Shift master. `ref` is the
	table or alias in the query; the field names are those of a Weighment Slip unless given (a Diesel Issue Entry
	has issue_date, issue_time, shift)."""
	return (
		f"date_sub({ref}.{date}, interval ifnull((select if(sh.start_time > sh.end_time and {ref}.{time} < sh.end_time, 1, 0) "
		f"from `tabWeighbridge Shift` sh where sh.name = {ref}.{shift}), 0) day)"
	)


def slip_day(slip_date, slip_time, shift):
	"""The same day as `shift_day` gives in SQL, for one slip: the day its shift began. The Cane Rate that
	applies to a slip is the one of this day, so a rate that changes at midnight reaches the slips of the
	night shift only at 4 AM."""
	if not (slip_date and slip_time and shift):
		return getdate(slip_date) if slip_date else None
	start, end = frappe.db.get_value("Weighbridge Shift", shift, ["start_time", "end_time"]) or (None, None)
	if start is not None and end is not None and to_timedelta(start) > to_timedelta(end) and to_timedelta(slip_time) < to_timedelta(end):
		return getdate(add_days(slip_date, -1))
	return getdate(slip_date)


def shift_day_between(ref, date="slip_date", time="slip_time", shift="shift"):
	"""WHERE condition for %(from_date)s..%(to_date)s by shift day. The slip_date bounds let the index work and
	reach one day past the range for those early-morning slips."""
	return (
		f"({ref}.{date} between %(from_date)s and date_add(%(to_date)s, interval 1 day) "
		f"and {shift_day(ref, date, time, shift)} between %(from_date)s and %(to_date)s)"
	)


def check_access():
	frappe.has_permission("Weighment Slip", "report", throw=True)


def fmt_date(d):
	return getdate(d).strftime("%d/%m/%Y")


@frappe.whitelist()
def get_report_heading():
	s = frappe.get_cached_doc("Weighbridge Settings")
	company = s.report_company_name or s.company or frappe.defaults.get_global_default("company") or ""
	return {"company": company, "address": s.report_address or "", "phone": s.report_phone or ""}
