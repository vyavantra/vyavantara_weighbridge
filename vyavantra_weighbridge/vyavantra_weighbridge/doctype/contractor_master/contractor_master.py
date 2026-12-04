# Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from vyavantra_weighbridge.duplicates import throw_duplicate


class ContractorMaster(Document):
	def validate(self):
		# the name is the running number the database hands out (autoincrement)
		self.contractor_no = self.name
		self.check_tractor_given()
		self.check_duplicate_tractors()
		self.check_group_history()
		self.check_tractors_of_others()
		self.build_address()

	def check_tractor_given(self):
		"""A new contractor who does transport comes with at least one tractor; a Cutting Contractor need not
		have one. Records made before this rule stay editable."""
		if not self.is_new() or self.flags.ignore_tractor_required or self.contractor_type == "Cutting Contractor":
			return
		if not any(row.tractor_number for row in self.tractors):
			frappe.throw(_("Add at least one Tractor Number for the new contractor"), title=_("Tractor Number Required"))

	def check_duplicate_tractors(self):
		seen = set()
		for row in self.tractors:
			if row.tractor_number in seen:
				frappe.throw(_("Row {0}: Tractor Number {1} is entered twice").format(row.idx, row.tractor_number))
			seen.add(row.tractor_number)

	def check_group_history(self):
		seen = set()
		for row in self.groups:
			if row.from_date in seen:
				frappe.throw(_("Row {0}: a group already starts on {1}").format(row.idx, frappe.format(row.from_date, {"fieldtype": "Date"})))
			seen.add(row.from_date)

	def check_tractors_of_others(self):
		"""A tractor belongs to one contractor. Names may repeat - two men can share one - so the tractor is
		what tells records apart. Only tractors added now are checked, and a Tractor Number ticked
		"Allow for Multiple Contractors" - a stand-in such as NEW - is not checked at all."""
		before = None if self.is_new() else self.get_doc_before_save()
		held = {row.tractor_number for row in before.tractors} if before else set()
		for row in self.tractors:
			if not row.tractor_number or row.tractor_number in held:
				continue
			if frappe.db.get_value("Tractor Number", row.tractor_number, "allow_multiple_contractors"):
				continue
			other = frappe.db.get_value(
				"Contractor Tractor",
				{
					"tractor_number": row.tractor_number,
					"parenttype": self.doctype,
					"parent": ("!=", str(self.name or "")),
				},
				"parent",
			)
			if other:
				number = frappe.db.get_value("Tractor Number", row.tractor_number, "tractor_number")
				owner = frappe.db.get_value(self.doctype, other, "contractor_name")
				throw_duplicate(self.doctype, other, _("Row {0}: Tractor {1} already belongs to {2}").format(
					row.idx, frappe.bold(number or row.tractor_number), frappe.bold(owner or other)))

	def build_address(self):
		"""One readable address line out of the places chosen above it, for bills and cheques."""
		# str(): village is a Link to Village Master, whose name is a bigint (autoincrement),
		# so frappe hands it back as an int rather than str
		parts = [self.village, self.taluka and _("Tal. {0}").format(self.taluka), self.district, self.state]
		self.address = ", ".join(str(p) for p in parts if p)
