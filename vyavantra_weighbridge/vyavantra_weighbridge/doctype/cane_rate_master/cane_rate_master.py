# Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate, nowdate


class CaneRateMaster(Document):
	def validate(self):
		if self.effective_to and getdate(self.effective_to) < getdate(self.effective_from):
			frappe.throw(_("Effective To cannot be before Effective From"))
		if not 0 <= flt(self.binding_deduction_percent) <= 100:
			frappe.throw(_("Binding Deduction % must be between 0 and 100"))
		self.keep_diesel_rate_history()
		self.validate_rate_periods()
		self.validate_group_rates()

	def validate_rate_periods(self):
		"""Each Delivery Type may carry as many rate rows as the season needs, one per period.

		So a Delivery Type is allowed to appear more than once - 3300 from 1 October, 3700 from
		1 December. What it may not do is start twice on the same day, because then there would
		be no way to say which rate a slip of that day should take.
		"""
		if not self.rates:
			frappe.throw(_("Add the rate of at least one Delivery Type"))
		starts = {}
		for row in self.rates:
			start = getdate(row.from_date) if row.from_date else getdate(self.effective_from)
			if row.from_date and start < getdate(self.effective_from):
				frappe.throw(_("Row {0}: From Date cannot be before this master's Effective From ({1})").format(
					row.idx, frappe.format(self.effective_from, {"fieldtype": "Date"})))
			if row.to_date and getdate(row.to_date) < start:
				frappe.throw(_("Row {0}: To Date cannot be before From Date").format(row.idx))
			if self.effective_to and start > getdate(self.effective_to):
				frappe.throw(_("Row {0}: From Date is after this master's Effective To ({1}), so this rate would never apply").format(
					row.idx, frappe.format(self.effective_to, {"fieldtype": "Date"})))
			key = (row.delivery_type, start)
			if key in starts:
				frappe.throw(_("Row {0}: {1} already starts on {2} in row {3}. Give this row a different From Date.").format(
					row.idx, row.delivery_type, frappe.format(start, {"fieldtype": "Date"}), starts[key]))
			starts[key] = row.idx
			if flt(row.cane_rate) <= 0:
				frappe.throw(_("Row {0}: Cane Rate must be greater than zero").format(row.idx))
			if flt(row.todani_rate) < 0 or flt(row.farak_rate) < 0:
				frappe.throw(_("Row {0}: rates cannot be negative").format(row.idx))

	def validate_group_rates(self):
		"""One per-ton rate per Contractor Group and period; a group may not start twice on the same day."""
		starts = {}
		for row in self.group_rates:
			start = getdate(row.from_date)
			if start < getdate(self.effective_from) or (self.effective_to and start > getdate(self.effective_to)):
				frappe.throw(_("Group Rates row {0}: From Date is outside this master's Effective From / To, so the rate would never apply").format(row.idx))
			if row.to_date and getdate(row.to_date) < start:
				frappe.throw(_("Group Rates row {0}: To Date cannot be before From Date").format(row.idx))
			if flt(row.rate) <= 0:
				frappe.throw(_("Group Rates row {0}: Rate must be greater than zero").format(row.idx))
			key = (row.contractor_group, start)
			if key in starts:
				frappe.throw(_("Group Rates row {0}: {1} already starts on {2} in row {3}").format(
					row.idx, row.contractor_group, frappe.format(start, {"fieldtype": "Date"}), starts[key]))
			starts[key] = row.idx

	def keep_diesel_rate_history(self):
		"""A changed Diesel Rate takes effect from its date; the rate it replaces stays on record for earlier diesel."""
		if flt(self.diesel_rate) < 0:
			frappe.throw(_("Diesel Rate cannot be negative"))
		if not self.diesel_effective_date:
			self.diesel_effective_date = self.effective_from
		before = self.get_doc_before_save()
		if not before or not before.diesel_effective_date:
			return
		rate_changed = flt(before.diesel_rate) != flt(self.diesel_rate)
		date_changed = getdate(before.diesel_effective_date) != getdate(self.diesel_effective_date)
		if not rate_changed:
			return
		if not date_changed:
			frappe.throw(_("Set the Diesel Effective Date from which the new Diesel Rate applies"))
		if getdate(self.diesel_effective_date) < getdate(before.diesel_effective_date):
			frappe.throw(_("The new Diesel Effective Date cannot be before the current one ({0})").format(
				frappe.format(before.diesel_effective_date, {"fieldtype": "Date"})))
		self.append("diesel_rate_history", {"effective_from": before.diesel_effective_date, "rate": before.diesel_rate})


@frappe.whitelist()
def rates_on(date=None):
	"""The rates the weighbridge would give a slip dated `date`, one entry per Delivery Type.

	Answers "what are the rates right now" from the same place a slip gets them, so the form can
	show it without a second opinion of its own.
	"""
	from vyavantra_weighbridge.vyavantra_weighbridge.doctype.weighment_slip.weighment_slip import (
		get_rate_master_rates,
	)

	frappe.has_permission("Cane Rate Master", throw=True)
	date = getdate(date) if date else getdate(nowdate())
	out = []
	for delivery_type in frappe.get_all(
		"Delivery Type", filters={"disabled": 0}, pluck="name", order_by="creation"
	):
		rates = get_rate_master_rates(date, delivery_type)
		if rates:
			out.append(dict(rates, delivery_type=delivery_type))
	return out
