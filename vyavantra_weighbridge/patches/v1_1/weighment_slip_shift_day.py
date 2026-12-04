import frappe

from vyavantra_weighbridge.report_utils import shift_day


def execute():
	"""Shift Day of the slips already submitted: the day their shift began (see report_utils.shift_day)."""
	frappe.reload_doc("vyavantra_weighbridge", "doctype", "weighment_slip")
	frappe.db.sql(
		f"update `tabWeighment Slip` set shift_day = {shift_day('`tabWeighment Slip`')} "
		"where docstatus = 1 and slip_date is not null"
	)
