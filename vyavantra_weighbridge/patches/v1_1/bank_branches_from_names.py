import frappe

MASTERS = ("Cane Supplier", "Contractor Master", "Cane Agent", "Slip Boy Entry")


def execute():
	"""Branch Name became a Link to Bank Branch: make a Bank Branch of every branch typed so far, so the records
	that carry one keep it. Only adds Bank Branch records; nothing on the farmers, contractors or agents changes."""
	frappe.reload_doc("vyavantra_weighbridge", "doctype", "bank_branch")
	for doctype in MASTERS:
		frappe.reload_doc("vyavantra_weighbridge", "doctype", frappe.scrub(doctype))
		names = frappe.db.sql_list(
			f"select distinct branch_name from `tab{doctype}` where ifnull(branch_name, '') != ''"
		)
		for name in names:
			name = " ".join(name.split())
			if name and not frappe.db.exists("Bank Branch", name):
				frappe.get_doc({"doctype": "Bank Branch", "branch_name": name}).insert(ignore_permissions=True)
