# Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
# For license information, please see license.txt

"""The names behind a Diesel Issue Entry's links, held on the entry itself.

An export writes a Link field as the id it holds - 336, TRNO-2026-00016 - which says nothing to
whoever reads the sheet. Each of the three links therefore has a read-only field beside it holding
the name, which Frappe fills when an entry is saved. These functions cover what it does not: the
entries made before the fields existed, and a master that is renamed afterwards.
"""

import frappe

# master doctype -> (link field on the entry, name field on the master, name field on the entry)
NAMES = {
	"Contractor Master": ("disel_receiver_name", "contractor_name", "contractor_name"),
	"Tractor Number": ("tractor_number", "tractor_number", "vehicle_no"),
	"Petrol Pump": ("petrol_pump_name", "petrol_pump_name", "pump_name"),
}


def update_names(doctype, name=None):
	"""Copy the current name of one `doctype` record - or of all of them - onto the diesel entries."""
	link, source, target = NAMES[doctype]
	condition = "and m.name = %(name)s" if name else ""
	frappe.db.sql(
		f"""update `tabDiesel Issue Entry` d
		inner join `tab{doctype}` m on m.name = d.`{link}`
		set d.`{target}` = m.`{source}`
		where ifnull(d.`{target}`, '') != ifnull(m.`{source}`, '') {condition}""",
		{"name": str(name)},
	)


def sync_from_master(doc, method=None):
	"""doc_events hook: a corrected name reaches the entries already made."""
	update_names(doc.doctype, doc.name)
