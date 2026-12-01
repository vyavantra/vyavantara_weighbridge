# Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import cint, flt, getdate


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


def check_access():
	frappe.has_permission("Weighment Slip", "report", throw=True)


def fmt_date(d):
	return getdate(d).strftime("%d/%m/%Y")


@frappe.whitelist()
def get_report_heading():
	s = frappe.get_cached_doc("Weighbridge Settings")
	company = s.report_company_name or s.company or frappe.defaults.get_global_default("company") or ""
	return {"company": company, "address": s.report_address or "", "phone": s.report_phone or ""}
