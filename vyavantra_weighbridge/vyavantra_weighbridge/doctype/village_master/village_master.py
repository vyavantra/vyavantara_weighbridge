# Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from vyavantra_weighbridge.duplicates import find_same, is_new_or_changed, throw_duplicate, tidy


class VillageMaster(Document):
	def check_duplicate_village(self):
		"""The same village once per Taluka; villages of one name in different Talukas are different places."""
		if not is_new_or_changed(self, "village_name", "taluka"):
			return
		self.village_name = tidy(self.village_name)
		filters = {"taluka": self.taluka} if self.taluka else {"taluka": ("is", "not set")}
		existing = find_same(self.doctype, "village_name", self.village_name, exclude=self.name, filters=filters)
		if existing:
			throw_duplicate(self.doctype, existing, _("Village {0} already exists in Taluka {1}").format(
				frappe.bold(self.village_name), frappe.bold(self.taluka or _("(none)"))))

	def validate(self):
		# the name is the running number the database hands out (autoincrement)
		self.village_no = self.name
		self.check_duplicate_village()
		seen = set()
		for row in self.routes:
			if row.route in seen:
				frappe.throw(_("Row #{0}: Route {1} is added twice for this village").format(row.idx, row.route))
			seen.add(row.route)
			if row.distance_km is not None and row.distance_km < 0:
				frappe.throw(_("Row #{0}: Distance cannot be negative").format(row.idx))
			if row.transport_rate is not None and row.transport_rate < 0:
				frappe.throw(_("Row #{0}: Rate cannot be negative").format(row.idx))
