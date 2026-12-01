import frappe

from vyavantra_weighbridge.vyavantra_weighbridge.doctype.diesel_issue_entry.names import NAMES, update_names


def execute():
	"""Fill the contractor, vehicle and petrol pump names on the diesel entries already made."""
	frappe.reload_doc("vyavantra_weighbridge", "doctype", "diesel_issue_entry")
	for doctype in NAMES:
		update_names(doctype)
