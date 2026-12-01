# Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from vyavantra_weighbridge.duplicates import find_same, throw_duplicate, tidy


class TalukaMaster(Document):
	# the record is named after the Taluka, so the name is checked before it is given
	def before_insert(self):
		self.taluka_name = tidy(self.taluka_name)
		self.check_duplicate(self.taluka_name)

	def before_rename(self, old, new, merge=False):
		# merging two records into one is how an existing duplicate gets cleaned up
		if not merge:
			self.check_duplicate(new, exclude=old)

	def check_duplicate(self, value, exclude=None):
		existing = find_same(self.doctype, "taluka_name", value, exclude=exclude)
		if existing:
			throw_duplicate(self.doctype, existing, _("Taluka {0} already exists").format(frappe.bold(tidy(value))))
