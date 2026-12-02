# Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
# For license information, please see license.txt

"""What a weighing slip takes on when it is submitted."""

import frappe
from frappe.utils import cint, getdate, now_datetime


def stamp_for_submit(doc):
	"""Date the slip at the moment it is submitted.

	Slip Date and Slip Time become the time of submit, whatever they were while the slip was a draft; the
	caller works out what follows from them (the shift, the rates). Serial No. counts the slips of a day, so
	a slip that moves to another day takes the next number of that day rather than keeping one that the day
	may already have given to someone else.
	"""
	now = now_datetime()
	before = getdate(doc.slip_date) if doc.slip_date else None
	doc.slip_date = now.date()
	doc.slip_time = now.strftime("%H:%M:%S")
	if before != doc.slip_date:
		doc.serial_no = cint(
			frappe.db.sql(
				f"select max(serial_no) from `tab{doc.doctype}` where slip_date = %s and name != %s",
				(doc.slip_date, str(doc.name)),
			)[0][0]
		) + 1
