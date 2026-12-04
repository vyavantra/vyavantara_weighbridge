# Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import flt

from vyavantra_weighbridge.billing import SlipBill, group_rate_for


class TodaniContractorBill(SlipBill):
	party_field = "contractor"
	slip_party_field = "cutting_contractor"
	flag_field = "todani_bill"
	slip_rate_field = "todani_rate"
	party_doctype = "Contractor Master"
	balance_deductions = (("advance_deduction", "advance_balance"), ("deposit_deduction", "deposit_balance"))
	allowed_types = ("Cutting Contractor", "Tractor / Cutting Contractor")

	def validate_party(self):
		ctype = frappe.db.get_value("Contractor Master", self.contractor, "contractor_type")
		if ctype not in self.allowed_types:
			frappe.throw(_("{0} is a {1} contractor; this bill is for {2} contractors").format(
				self.contractor, ctype, " / ".join(self.allowed_types)))

	def set_row_rate(self, row):
		"""A contractor in a Contractor Group is paid the group's per-ton rate of the slip's shift day, not the slip's Todani Rate."""
		if self.docstatus != 0 or not row.slip:
			return
		slip = frappe.db.get_value("Weighment Slip", row.slip, ["shift_day", "slip_date"], as_dict=True)
		group, rate = group_rate_for(self.contractor, slip and (slip.shift_day or slip.slip_date))
		row.contractor_group = group
		if group:
			row.rate = rate

	def compute_net(self):
		self.total_deductions = flt(
			flt(self.farakt_amount) + flt(self.advance_deduction) + flt(self.deposit_deduction)
			+ flt(self.other_deduction), 2)
		self.net_payable = flt(flt(self.total_amount) - self.total_deductions, 2)
