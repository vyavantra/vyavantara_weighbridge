# Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
# For license information, please see license.txt

from datetime import datetime

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import get_time

TIME_12 = "%I:%M %p"
# what an operator may type: 2:35 PM, 02:35pm, 2.35 PM, 14:35
TYPED_FORMATS = ("%I:%M %p", "%I:%M%p", "%I.%M %p", "%I.%M%p", "%I %p", "%I%p", "%H:%M", "%H:%M:%S")


def parse_time_12(text):
	text = " ".join((text or "").upper().split())
	for fmt in TYPED_FORMATS:
		try:
			return datetime.strptime(text, fmt).time()
		except ValueError:
			pass
	return None


def update_vehicle_numbers(tractor=None):
	"""Copy the number of one Tractor Number - or of all of them - onto the Brix entries.

	An export writes a Link as the id it holds (TRNO-2026-00016), so the entry keeps the number itself in
	vehicle_no. Frappe fills it when an entry is saved; this covers entries made before the field existed
	and a number corrected afterwards.
	"""
	condition = "and t.name = %(tractor)s" if tractor else ""
	frappe.db.sql(
		f"""update `tabBrix Entry` b inner join `tabTractor Number` t on t.name = b.tractor_number
		set b.vehicle_no = t.tractor_number
		where ifnull(b.vehicle_no, '') != ifnull(t.tractor_number, '') {condition}""",
		{"tractor": tractor},
	)


def sync_from_tractor(doc, method=None):
	"""doc_events hook: a corrected vehicle number reaches the entries already made."""
	update_vehicle_numbers(doc.name)


class BrixEntry(Document):
	def validate(self):
		# Time is stored on the 24 hour clock in entry_time; the form shows and takes it as entry_time_12
		typed = self.has_value_changed("entry_time_12") and not self.has_value_changed("entry_time")
		if typed and self.entry_time_12:
			time = parse_time_12(self.entry_time_12)
			if not time:
				frappe.throw(_("Time {0} is not a clock time. Enter it like 02:35 PM.").format(self.entry_time_12))
			self.entry_time = time.strftime("%H:%M:%S")
		self.entry_time_12 = get_time(self.entry_time).strftime(TIME_12) if self.entry_time else None
