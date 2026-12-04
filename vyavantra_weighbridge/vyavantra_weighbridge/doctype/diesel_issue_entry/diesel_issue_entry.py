# Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from vyavantra_weighbridge.vyavantra_weighbridge.doctype.weighbridge_settings.weighbridge_settings import get_default_masters
from vyavantra_weighbridge.duplicates import find_same, is_new_or_changed, throw_duplicate, tidy
from vyavantra_weighbridge.vyavantra_weighbridge.doctype.weighment_slip.weighment_slip import get_shift_for_time, get_tractor_contractor


class DieselIssueEntry(Document):
	def validate(self):
		if flt(self.disel_qty) <= 0:
			frappe.throw(_("Diesel Qty must be greater than zero"))
		self.check_duplicate_pavati()
		# Date, Time and Shift are entered - the entry is often made later than the diesel was issued, from the
		# paper pavti - and the Tractor Contractor Bill takes the diesel by that shift's day
		if not self.petrol_pump_name:
			self.petrol_pump_name = get_default_masters().get("petrol_pump")
		if self.issue_time and not self.shift:
			self.shift = get_shift_for_time(self.issue_time)
		if self.weighment_slip:
			self.set_from_weighment_slip()
		elif not self.disel_receiver_name:
			# diesel issued on its own is recovered from the contractor who owns the tractor
			self.disel_receiver_name = get_tractor_contractor(self.tractor_number)

	def before_print(self, settings=None):
		"""Every print route passes here. A draft has no date, time or shift yet, so it is not printed."""
		if self.docstatus == 0:
			frappe.throw(_("Submit the Diesel Issue Entry before printing it"), frappe.PermissionError)

	def check_duplicate_pavati(self):
		"""One paper pavti, one entry. A cancelled entry gives its number up, so it can be amended or re-entered."""
		if not is_new_or_changed(self, "disel_pavati_no"):
			return
		self.disel_pavati_no = tidy(self.disel_pavati_no)
		existing = find_same(
			self.doctype, "disel_pavati_no", self.disel_pavati_no, exclude=self.name,
			filters={"docstatus": ["<", 2], "disel_pavati_no": ["is", "set"]},
		)
		if existing:
			throw_duplicate(self.doctype, existing, _("Diesel Pavati No {0} is already used in Diesel Issue Entry {1}").format(
				frappe.bold(self.disel_pavati_no), existing))

	def set_from_weighment_slip(self):
		slip = frappe.db.get_value(
			"Weighment Slip", self.weighment_slip, ["docstatus", "transport_contractor", "vehicle"], as_dict=True
		)
		if not slip or slip.docstatus != 1:
			frappe.throw(_("Weighment Slip {0} is not submitted").format(self.weighment_slip))
		other = frappe.db.get_value(
			"Diesel Issue Entry",
			{"weighment_slip": self.weighment_slip, "docstatus": ["<", 2], "name": ["!=", self.name or ""]},
		)
		if other:
			frappe.throw(_("Diesel Issue Entry {0} already exists for Weighment Slip {1}").format(other, self.weighment_slip))
		# what the slip records is fixed; a slip without a contractor or tractor leaves them as entered here
		self.disel_receiver_name = slip.transport_contractor or self.disel_receiver_name
		self.tractor_number = slip.vehicle or self.tractor_number
		if not self.disel_receiver_name:
			frappe.throw(_("Choose the Transport Contractor the diesel is issued to"))

	def on_cancel(self):
		if self.tractor_bill:
			frappe.throw(_("This diesel is billed in {0}. Cancel that bill first.").format(self.tractor_bill))


@frappe.whitelist()
def get_shift(issue_time=None):
	"""Shift of the time typed on the entry, so the form fills it as soon as the time is set."""
	frappe.has_permission("Diesel Issue Entry", "create", throw=True)
	return get_shift_for_time(issue_time)


@frappe.whitelist()
def get_for_weighment_slip(weighment_slip):
	"""The Diesel Issue Entry made against a weighment slip, if any."""
	frappe.has_permission("Weighment Slip", "read", weighment_slip, throw=True)
	return frappe.db.get_value(
		"Diesel Issue Entry", {"weighment_slip": weighment_slip, "docstatus": ["<", 2]}, ["name", "disel_qty", "docstatus"],
		as_dict=True,
	)


@frappe.whitelist()
def create_from_weighment_slip(
	weighment_slip, petrol_pump, diesel_qty, transport_contractor=None, tractor_number=None, disel_pavati_no=None,
	issue_time=None, shift=None,
):
	"""Issue diesel against a submitted weighment slip: date and tractor come from the slip.
	`transport_contractor` and `tractor_number` are used only where the slip itself has none."""
	slip = frappe.get_doc("Weighment Slip", weighment_slip)
	slip.check_permission("read")
	if slip.docstatus != 1:
		frappe.throw(_("Submit the Weighment Slip first"))
	contractor = slip.transport_contractor or transport_contractor
	if not contractor:
		frappe.throw(_("Choose the Transport Contractor the diesel is issued to"))
	entry = frappe.get_doc({
		"doctype": "Diesel Issue Entry",
		"issue_date": slip.slip_date,
		"issue_time": issue_time or slip.slip_time,
		"shift": shift or (get_shift_for_time(issue_time) if issue_time else slip.shift),
		"disel_receiver_name": contractor,
		"tractor_number": slip.vehicle or tractor_number,
		"petrol_pump_name": petrol_pump,
		"disel_qty": flt(diesel_qty),
		"weighment_slip": slip.name,
		"disel_pavati_no": disel_pavati_no,
	})
	entry.insert()
	entry.submit()
	return entry.name
