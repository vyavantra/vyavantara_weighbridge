import frappe

# Other Weight used to be named GWS-2026-00002. It now takes a plain running number like the Weighment
# Slip (Frappe's autoincrement naming: a bigint name column fed by a database sequence).
#
# The existing slips are renamed first, to the number at the end of their old name (GWS-2026-00002 -> 2),
# which rename_doc carries through every link. A number already taken - or a name with none - gets the
# next free one. The column itself is converted by setup.ensure_autoincrement_tables after the migrate,
# once every name is numeric. Runs before the model sync, like the Cane Supplier patch.


def execute():
	if not frappe.db.exists("DocType", "Other Weight"):
		return
	if frappe.db.get_value("DocType", "Other Weight", "autoname") == "autoincrement":
		return  # already converted

	slips = frappe.get_all("Other Weight", fields=["name"], order_by="creation, name")
	names = [s.name for s in slips]
	taken = {n for n in names if n.isdigit()}
	next_free = max((int(n) for n in taken), default=0) + 1

	for name in names:
		if name.isdigit():
			continue
		tail = name.rsplit("-", 1)[-1]
		number = str(int(tail)) if tail.isdigit() else ""
		if not number or number in taken:
			number = str(next_free)
			next_free += 1
		next_free = max(next_free, int(number) + 1)
		frappe.rename_doc("Other Weight", name, number, force=True, show_alert=False)
		taken.add(number)

	frappe.db.commit()
