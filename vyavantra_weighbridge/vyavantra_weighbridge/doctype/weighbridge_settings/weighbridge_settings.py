# Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt

from vyavantra_weighbridge.utils import LOGO_LIMITS


# Masters a new document starts with, set on the Default Masters tab of Weighbridge Settings.
# {key: settings field}; to default another master, add its field there and its key here.
DEFAULT_MASTERS = {"petrol_pump": "default_petrol_pump"}


@frappe.whitelist()
def get_default_masters():
	"""{key: master} for every default set in Weighbridge Settings; the forms fill their new documents from it.
	Open to every user, as the forms are: it holds names of masters, nothing else."""
	settings = frappe.get_cached_doc("Weighbridge Settings")
	return {key: settings.get(field) for key, field in DEFAULT_MASTERS.items() if settings.get(field)}


class WeighbridgeSettings(Document):
	def validate(self):
		self.validate_opening_totals()
		self.validate_earlier_periods()
		self.validate_edit_rules()
		for key, (low, high, _default) in LOGO_LIMITS.items():
			value = cint(self.get(key))
			if value and not low <= value <= high:
				frappe.throw(_("{0} must be between {1} and {2} px (or 0 for automatic)").format(
					_(self.meta.get_label(key)), low, high))

	def validate_earlier_periods(self):
		seen = set()
		for row in self.get("tractor_earlier_periods") or []:
			if row.from_date and row.to_date and row.from_date > row.to_date:
				frappe.throw(_("Earlier Periods row {0}: Period From is after Period To").format(row.idx))
			if (row.from_date, row.to_date) in seen:
				frappe.throw(_("Earlier Periods row {0}: this period is entered twice").format(row.idx))
			seen.add((row.from_date, row.to_date))

	def validate_edit_rules(self):
		from vyavantra_weighbridge.edit_after_submit import REGISTRY

		seen = set()
		for row in self.get("edit_rules") or []:
			if row.fieldname not in REGISTRY.get(row.reference_doctype, {}):
				frappe.throw(_("Row {0}: {1} cannot be edited after submit").format(row.idx, row.fieldname))
			key = (row.reference_doctype, row.role, row.fieldname)
			if key in seen:
				frappe.throw(_("Row {0}: {1} is already given to {2}").format(row.idx, row.fieldname, row.role))
			seen.add(key)
			row.field_label = _(frappe.get_meta(row.reference_doctype).get_label(row.fieldname))
		before = self.get_doc_before_save()
		was = {(r.reference_doctype, r.role, r.fieldname) for r in (before.get("edit_rules") if before else None) or []}
		if seen != was:
			frappe.only_for("System Manager")

	def validate_opening_totals(self):
		rows = self.get("opening_totals") or []
		if rows and not self.opening_as_on_date:
			frappe.throw(_("Enter the Opening As On Date for the Opening Totals"))
		seen = set()
		for row in rows:
			if row.delivery_type in seen:
				frappe.throw(_("Row {0}: Delivery Type {1} is entered twice in Opening Totals").format(row.idx, row.delivery_type))
			seen.add(row.delivery_type)
			if flt(row.nos) < 0 or flt(row.tonnage) < 0:
				frappe.throw(_("Row {0}: Opening Nos and Tonnage cannot be negative").format(row.idx))

	def on_update(self):
		frappe.clear_cache(doctype=self.doctype)
		# the logo size travels in the boot data, which is cached per user
		frappe.cache.delete_key("bootinfo")
