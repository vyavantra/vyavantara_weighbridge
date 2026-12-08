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


# The masters whose Data fields are tidied on every save (the name fields listed here are tidied whatever their type): one place, so no master is left out.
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
	"Vehicle Type": ("vehicle_type_name",),
	"Weighbridge Shift": ("shift_name",),
}


def tidy_names(doc, method=None):
	"""doc_events hook (before_insert and before_validate): no outer spaces, one space between words.

	before_insert as well, because a master named after its field is named before it is validated.
	"""
	fields = set(TIDY_FIELDS.get(doc.doctype, ()))
	fields |= {f.fieldname for f in doc.meta.fields if f.fieldtype in ("Data", "Small Text")}  # address, remarks ... too
	for field in fields:
		if doc.get(field):
			# a multi-line text keeps its line breaks; each line is tidied
			doc.set(field, "\n".join(tidy(line) for line in str(doc.get(field)).splitlines()).strip("\n"))


# Masters named by one field, which may not be there twice: name and field per master. Most of them name the
# record by that field, but "ABC" and "A B C" are two different names to the database, so they are compared here.
UNIQUE_NAMES = {
	"State Master": "state_name",
	"Cane Variety": "variety_name",
	"Delivery Type": "delivery_type_name",
	"Route Master": "route_name",
	"Contractor Group": "group_name",
	"Bank Branch": "branch_name",
	"Vehicle Type": "vehicle_type_name",
	"Weighbridge Shift": "shift_name",
	"Petrol Pump": "petrol_pump_name",
	"Diesel Receiver": "disel_receiver_name",
}


def check_unique_name(doc, method=None):
	"""doc_events validate hook: a new or renamed master may not be an existing one written with other spaces or capitals."""
	field = UNIQUE_NAMES.get(doc.doctype)
	if not field or not is_new_or_changed(doc, field):
		return
	existing = find_same(doc.doctype, field, doc.get(field), exclude=doc.name)
	if existing:
		throw_duplicate(doc.doctype, existing, _("{0} {1} already exists.").format(_(doc.meta.get_label(field)), frappe.bold(doc.get(field))))


# Bank account and Aadhaar numbers belong to one person: (field, label) per master. A Slip Boy Entry that
# brings a new farmer is checked against the farmers (the Cane Supplier it will become).
UNIQUE_NUMBERS = {
	"Cane Supplier": (("bank_account_no", "Bank Account No."), ("aadhaar_number", "Aadhaar Number")),
	"Contractor Master": (("bank_account_no", "Bank Account No."), ("aadhaar_number", "Aadhaar Number")),
	"Cane Agent": (("bank_account_no", "Bank Account No."),),
	"Slip Boy Entry": (("bank_account_no", "Bank Account No."), ("aadhaar_number", "Aadhaar Number")),
}
NUMBERS_CHECKED_AGAINST = {"Slip Boy Entry": "Cane Supplier"}


def number_key(value):
	"""1234 5678 9012 and 123456789012 are one number."""
	return re.sub(r"[\s\-]+", "", str(value or ""))


def check_unique_numbers(doc, method=None):
	"""doc_events validate hook: the same bank account or Aadhaar number cannot be on two records of a master.

	Checked when a record is created or the number is changed, so duplicates entered before this check
	existed stay editable. Blank numbers are not compared.
	"""
	if doc.doctype == "Slip Boy Entry" and doc.get("farmer"):
		return  # an existing farmer: nothing new is being entered
	target = NUMBERS_CHECKED_AGAINST.get(doc.doctype, doc.doctype)
	for field, label in UNIQUE_NUMBERS.get(doc.doctype, ()):
		key = number_key(doc.get(field))
		if not key or not is_new_or_changed(doc, field):
			continue
		same = frappe.db.sql(
			f"""select name from `tab{target}`
			where replace(replace(`{field}`, ' ', ''), '-', '') = %s and name != %s limit 1""",
			(key, str(doc.name or "") if target == doc.doctype else ""),
		)
		if same:
			throw_duplicate(target, same[0][0], _("{0} {1} is already on another record.").format(label, frappe.bold(doc.get(field))))


def name_key(value):
	"""Ram  Patil, RamPatil and ram patil are one name: all spaces are ignored when comparing."""
	return re.sub(r"\s+", "", str(value or "")).casefold()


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
