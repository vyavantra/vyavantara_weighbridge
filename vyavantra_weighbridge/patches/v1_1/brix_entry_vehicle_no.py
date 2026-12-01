import frappe

from vyavantra_weighbridge.vyavantra_weighbridge.doctype.brix_entry.brix_entry import update_vehicle_numbers


def execute():
	"""Fill the vehicle number on the Brix entries already made."""
	frappe.reload_doc("vyavantra_weighbridge", "doctype", "brix_entry")
	update_vehicle_numbers()
