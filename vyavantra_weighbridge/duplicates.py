# Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
# For license information, please see license.txt

"""No master twice.

Names typed by hand differ in ways that do not make them different records: capitals, a double
space, a dash in a vehicle number. These checks compare the names with that noise removed.

They run when a record is created, or when the compared value is changed, and not on every save:
duplicates entered before the check existed must stay editable.
"""

import re

import frappe
from frappe import _


def tidy(value):
	"""The name as it should be stored: no outer spaces, single spaces inside."""
	return " ".join(str(value or "").split())


# The name fields of the masters, tidied on every save: one place, so no master is left out.
TIDY_FIELDS = {
	"Cane Supplier": ("farmer_name", "branch_name"),
	"Contractor Master": ("contractor_name", "branch_name"),
	"Cane Agent": ("agent_name", "branch_name"),
	"Slip Boy Entry": ("new_farmer_name", "branch_name"),
	"Village Master": ("village_name",),
	"Taluka Master": ("taluka_name",),
	"District Master": ("district_name",),
	"State Master": ("state_name",),
	"Cane Variety": ("variety_name",),
	"Delivery Type": ("delivery_type_name",),
	"Route Master": ("route_name",),
	"Petrol Pump": ("petrol_pump_name",),
	"Diesel Receiver": ("disel_receiver_name",),
	"Contractor Group": ("group_name",),
	"Bank Branch": ("branch_name",),
	"Weighbridge Shift": ("shift_name",),
}


def tidy_names(doc, method=None):
	"""doc_events hook (before_insert and before_validate): no outer spaces, one space between words.

	before_insert as well, because a master named after its field is named before it is validated.
	"""
	for field in TIDY_FIELDS.get(doc.doctype, ()):
		if doc.get(field):
			doc.set(field, tidy(doc.get(field)))


def name_key(value):
	return tidy(value).casefold()


def vehicle_key(value):
	"""MH11 AB 1234, MH-11-AB-1234 and mh11ab1234 are one vehicle."""
	return re.sub(r"[\s\-./]+", "", str(value or "")).casefold()


def is_new_or_changed(doc, *fields):
	before = None if doc.is_new() else doc.get_doc_before_save()
	if not before:
		return True
	return any(str(before.get(f) or "") != str(doc.get(f) or "") for f in fields)


def find_same(doctype, field, value, key=name_key, exclude=None, filters=None):
	"""Name of another record of `doctype` whose `field` is the same once noise is removed."""
	wanted = key(value)
	if not wanted:
		return None
	for row in frappe.get_all(doctype, filters=filters or {}, fields=["name", field]):
		if str(row.name) != str(exclude or "") and key(row[field]) == wanted:
			return row.name
	return None


def throw_duplicate(doctype, existing, message):
	frappe.throw(
		"{0}<br>{1}".format(message, frappe.utils.get_link_to_form(doctype, existing)),
		frappe.ValidationError,
		title=_("Already Exists"),
	)
