# Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
# For license information, please see license.txt

"""Other Weight slips grouped by their Supplier - the slip's Transporter, which is chosen from Supplier."""

import frappe
from frappe import _
from frappe.utils import flt, getdate, nowdate

WEIGHTS = ("load_wt", "empty_wt", "net_wt")


def execute(filters=None):
	frappe.has_permission("Other Weight", "report", throw=True)
	filters = frappe._dict(filters or {})
	from_date, to_date = getdate(filters.from_date or nowdate()), getdate(filters.to_date or nowdate())
	if from_date > to_date:
		frappe.throw(_("From Date cannot be after To Date"))

	conditions = "o.docstatus = 1 and o.slip_date between %(from_date)s and %(to_date)s"
	values = {"from_date": from_date, "to_date": to_date}
	if filters.supplier:
		conditions += " and o.transporter = %(supplier)s"
		values["supplier"] = filters.supplier
	if filters.product_name:
		conditions += " and o.product_name = %(product)s"
		values["product"] = filters.product_name

	rows = frappe.db.sql(
		f"""select ifnull(o.transporter, '') supplier, ifnull(ts.supplier_name, o.transporter) supplier_name,
			o.slip_date, o.serial_no, o.name slip_name, ifnull(i.item_name, o.product_name) product,
			ifnull(pc.customer_name, o.party_name) party_name, o.place, o.vehicle_type, tn.tractor_number vehicle_no,
			o.loaded_weight load_wt, o.empty_weight empty_wt, o.net_weight net_wt
		from `tabOther Weight` o
		left join `tabSupplier` ts on ts.name = o.transporter
		left join `tabItem` i on i.name = o.product_name
		left join `tabCustomer` pc on pc.name = o.party_name
		left join `tabTractor Number` tn on tn.name = o.vehicle_no
		where {conditions}
		order by ifnull(o.transporter, '') = '', supplier_name, supplier, o.slip_date, o.serial_no, o.name""",
		values,
		as_dict=True,
	)

	columns = [
		{"fieldname": "slip_date", "label": _("Date"), "fieldtype": "Date", "width": 95},
		{"fieldname": "slip_no", "label": _("SlipNo"), "fieldtype": "Data", "width": 85},
		{"fieldname": "product", "label": _("Product"), "fieldtype": "Data", "width": 200},
		{"fieldname": "party_name", "label": _("Party Name"), "fieldtype": "Data", "width": 160},
		{"fieldname": "place", "label": _("Place"), "fieldtype": "Data", "width": 110},
		{"fieldname": "vehicle_type", "label": _("Veh Type"), "fieldtype": "Data", "width": 90},
		{"fieldname": "vehicle_no", "label": _("Vehno"), "fieldtype": "Data", "width": 110},
		{"fieldname": "load_wt", "label": _("Load Wt"), "fieldtype": "Float", "precision": 2, "width": 95},
		{"fieldname": "empty_wt", "label": _("Empty Wt"), "fieldtype": "Float", "precision": 2, "width": 95},
		{"fieldname": "net_wt", "label": _("Net Wt"), "fieldtype": "Float", "precision": 2, "width": 95},
	]

	def total(label, group, row_type):
		row = {k: round(sum(flt(r[k]) for r in group), 2) for k in WEIGHTS}
		row.update(product=label, row_type=row_type)
		return row

	groups = {}
	for r in rows:
		groups.setdefault(r.supplier, []).append(r)

	data = []
	for supplier, group in groups.items():
		name = group[0].supplier_name or supplier or _("(No Supplier)")
		data.append({"product": _("Supplier") + ": " + name, "row_type": "supplier"})
		for r in group:
			data.append({
				"slip_date": r.slip_date, "slip_no": r.serial_no or r.slip_name, "product": r.product or "",
				"party_name": r.party_name or "", "place": r.place or "", "vehicle_type": r.vehicle_type or "",
				"vehicle_no": r.vehicle_no or "", "load_wt": flt(r.load_wt), "empty_wt": flt(r.empty_wt),
				"net_wt": flt(r.net_wt), "row_type": "slip",
			})
		data.append(total(_("Supplier Total ({0} trips)").format(len(group)), group, "subtotal"))
	if rows:
		data.append(total(_("Grand Total ({0} trips)").format(len(rows)), rows, "total"))

	return columns, data
