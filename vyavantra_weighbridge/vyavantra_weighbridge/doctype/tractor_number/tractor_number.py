# Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document

from vyavantra_weighbridge.duplicates import find_same, is_new_or_changed, throw_duplicate, vehicle_key


class TractorNumber(Document):
	def validate(self):
		self.normalise_number()
		self.check_duplicate()
		self.check_same_vehicle()

	def normalise_number(self):
		"""A vehicle number is written in capitals with no spaces or dashes: mh 11-ab 1234 is MH11AB1234.

		Only a new or changed number is rewritten, so old records that still carry spaces or dashes (and
		the slips that copied them) stay as they are until someone retypes the number.
		"""
		if self.tractor_number and is_new_or_changed(self, "tractor_number"):
			self.tractor_number = re.sub(r"[\s-]+", "", self.tractor_number).upper()

	def check_same_vehicle(self):
		"""A new or changed number may not be an existing one written with spaces or dashes (MH11AB1234 = MH-11-AB-1234)."""
		if not is_new_or_changed(self, "tractor_number"):
			return
		existing = find_same(self.doctype, "tractor_number", self.tractor_number, key=vehicle_key, exclude=self.name)
		if existing:
			number = frappe.db.get_value(self.doctype, existing, "tractor_number")
			throw_duplicate(self.doctype, existing, _("Vehicle {0} already exists as {1}").format(
				frappe.bold(self.tractor_number), frappe.bold(number)))

	def check_duplicate(self):
		"""The same vehicle must not be on two records, or a slip would pick the wrong owner."""
		if not self.tractor_number:
			return

		existing = frappe.db.get_value(
			"Tractor Number",
			{"tractor_number": self.tractor_number, "name": ("!=", self.name)},
			"name",
		)
		if existing:
			frappe.throw(
				_("Vehicle {0} already exists as {1}").format(
					frappe.bold(self.tractor_number), frappe.utils.get_link_to_form("Tractor Number", existing)
				),
				title=_("Duplicate Vehicle"),
			)
