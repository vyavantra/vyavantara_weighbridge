# Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
# For license information, please see license.txt

"""Editing chosen fields of a SUBMITTED Weighment Slip / Other Weight.

Which role may change which field is set in Weighbridge Settings > Edit After Submit. This module is the
server side of it. It does not lean on Frappe's allow_on_submit (that is per field for everybody); instead the
form's "Update Data" button sends the new values here, and

  * preview() answers what would change - the fields asked for AND what follows from them (a new farmer brings
    his name, village and route rates) - and what stops it (a bill already holds the slip);
  * apply() redoes the same work and saves the slip with Frappe's update-after-submit check switched off for
    this one save, so the controller recalculates exactly as it does for a new slip and Frappe writes the
    version history.

REGISTRY lists every field that can be offered, with the bill doctypes that forbid changing it. A field that is
not in it cannot be given to anybody. Add a field here to offer it; if it drags other fields along, handle that
in the matching `_follow_*` function.
"""

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt

BILLS = ("Farmer Bill", "Tractor Contractor Bill", "Todani Contractor Bill", "Agent Bill")

# doctype -> {field: bill doctypes that must not hold the slip while this field changes}
REGISTRY = {
	"Weighment Slip": {
		# the farmer decides the village and the route; every bill carries one of them
		"farmer": BILLS,
		"vehicle": ("Tractor Contractor Bill",),
		"transport_contractor": ("Tractor Contractor Bill",),
		"cutting_contractor": ("Todani Contractor Bill",),
		"agent": ("Agent Bill",),
		"gross_weight": BILLS,
		"tare_weight": BILLS,
		"variety": (),
		"cane_type": (),
		"trolley_type": (),
		"trolley_type_2": (),
		"trailer": (),
		"trailer_2": (),
		"gat_no": (),
		"deduction_reason": (),
		"remarks": (),
	},
	"Other Weight": {
		"party_name": (),
		"transporter": (),
		"product_name": (),
		"place": (),
		"vehicle_type": (),
		"vehicle_no": (),
		"clerk": (),
		"supervisor": (),
		"description": (),
		"remarks": (),
		"loaded_weight": (),
		"empty_weight": (),
	},
}


def allowed_fields(doctype, user=None):
	"""The fields of `doctype` that the roles of `user` may edit after submit."""
	roles = set(frappe.get_roles(user))
	offered = REGISTRY.get(doctype, {})
	if "System Manager" in roles:  # the administrators may change every offered field, with no rule needed
		return set(offered)
	rows = frappe.get_cached_doc("Weighbridge Settings").get("edit_rules") or []
	return {r.fieldname for r in rows if r.reference_doctype == doctype and r.role in roles and r.fieldname in offered}


def bills_holding(slip, bill_doctype):
	"""Name of a bill of `bill_doctype` - draft or submitted, not cancelled - that has this slip among its rows."""
	child = frappe.get_meta(bill_doctype).get_field("slips").options
	rows = frappe.db.sql(
		f"""select b.name from `tab{child}` c join `tab{bill_doctype}` b on b.name = c.parent
		where c.parenttype = %s and c.slip = %s and b.docstatus < 2 limit 1""",
		(bill_doctype, cstr(slip)),
	)
	return rows[0][0] if rows else None


# --- for the forms ----------------------------------------------------------------------

@frappe.whitelist()
def get_editable(doctype, name):
	"""The fields of this submitted document the current user may edit, with their values - [] for none."""
	allowed = allowed_fields(doctype)
	if not allowed:
		return []
	doc = frappe.get_doc(doctype, name)
	if doc.docstatus != 1 or not doc.has_permission("read"):
		return []
	return [
		{"fieldname": df.fieldname, "label": _(df.label), "fieldtype": df.fieldtype, "options": df.options,
		 "value": doc.get(df.fieldname)}
		for df in doc.meta.fields
		if df.fieldname in allowed
	]


@frappe.whitelist()
def get_offered_fields(doctype):
	"""For the Add Fields dialog of Weighbridge Settings: the fields of `doctype` that can be given, in form order."""
	frappe.only_for("System Manager")
	offered = REGISTRY.get(doctype, {})
	return [{"fieldname": df.fieldname, "label": _(df.label)} for df in frappe.get_meta(doctype).fields if df.fieldname in offered]


@frappe.whitelist()
def missing_permissions(doctype, role):
	"""Of Write and Submit, the permissions `role` lacks on `doctype`; Frappe wants both for an edit after submit."""
	frappe.only_for("System Manager")
	meta = frappe.get_meta(doctype)
	return [p for p in ("write", "submit") if not any(d.role == role and d.get(p) for d in meta.get("permissions"))]


@frappe.whitelist()
def preview(doctype, name, values, route=None):
	"""What `values` would change on this document, and what blocks it. Nothing is written."""
	result, _doc = build(doctype, name, values, route)
	result.pop("after_save", None)  # functions, kept for apply()
	return result


@frappe.whitelist()
def apply(doctype, name, values, reason=None, route=None):
	"""Save the edit. Refused, with the reasons, when anything blocks it."""
	result, doc = build(doctype, name, values, route)
	if result["blocks"]:
		frappe.throw("<br>".join(result["blocks"]), title=_("Cannot Update"))
	if result["needs_route"]:
		frappe.throw(_("Select the Village Route"))
	if not result["changes"]:
		frappe.throw(_("Nothing was changed"))

	doc.flags.ignore_validate_update_after_submit = True
	doc.flags.edited_after_submit = True
	doc.save()
	for follow in result.pop("after_save", []):
		follow()
	summary = "<br>".join(f"{c['label']}: {c['old'] or '-'} &rarr; {c['new'] or '-'}" for c in result["changes"])
	doc.add_comment("Edit", _("Edited after submit") + (f" ({cstr(reason).strip()})" if cstr(reason).strip() else "") + "<br>" + summary)
	return result["changes"]


# --- the work ---------------------------------------------------------------------------

def build(doctype, name, values, route=None):
	"""(result, doc): the document with the new values and their consequences worked out in memory, and a
	result {changes, blocks, needs_route} describing it. Saving it is apply()'s business."""
	values = frappe.parse_json(values) or {}
	allowed = allowed_fields(doctype)
	for field in values:
		if field not in allowed:
			frappe.throw(_("You are not allowed to change {0} after submit").format(field), frappe.PermissionError)

	orig = frappe.get_doc(doctype, name)
	if orig.docstatus != 1:
		frappe.throw(_("Only a submitted {0} is edited here").format(_(doctype)))
	doc = frappe.get_doc(doctype, name)
	doc.load_doc_before_save()

	result = {"changes": [], "blocks": [], "needs_route": [], "after_save": [], "extra": []}
	asked = {f: v for f, v in values.items() if differs(doc.meta.get_field(f), orig.get(f), v)}
	if not asked:
		return result, doc

	for field in asked:
		for bill in REGISTRY[doctype][field]:
			held = bills_holding(name, bill)
			if held:
				result["blocks"].append(
					_("{0} cannot be changed: the slip is already on {1} {2}").format(
						frappe.bold(_(doc.meta.get_label(field))), _(bill), held)
				)
	if result["blocks"]:
		return result, doc

	for field, value in asked.items():
		doc.set(field, value or None)
	follow = globals().get("follow_" + frappe.scrub(doctype))
	if follow:
		follow(doc, orig, asked, route, result)
	if result["needs_route"]:
		return result, doc

	doc.flags.edited_after_submit = True
	try:
		doc.run_method("validate")
	except frappe.ValidationError as e:
		result["blocks"].append(cstr(e) or frappe.get_message_log()[-1].get("message", ""))
		return result, doc

	for df in doc.meta.fields:
		if df.fieldtype in frappe.model.no_value_fields or df.fieldtype in ("Table", "Table MultiSelect"):
			continue
		if differs(df, orig.get(df.fieldname), doc.get(df.fieldname)):
			result["changes"].append({
				"fieldname": df.fieldname, "label": _(df.label), "old": cstr(orig.get(df.fieldname)),
				"new": cstr(doc.get(df.fieldname)), "derived": df.fieldname not in asked,
			})
	result["changes"] += result.pop("extra")
	return result, doc


def differs(df, old, new):
	if df and df.fieldtype == "Int":
		return cint(old) != cint(new)
	if df and df.fieldtype in ("Float", "Currency", "Percent"):
		return flt(old) != flt(new)
	return cstr(old).strip() != cstr(new).strip()


def follow_weighment_slip(doc, orig, asked, route, result):
	"""What the rest of a Weighment Slip does when these fields change; the weights need nothing here, the
	controller recalculates them."""
	from vyavantra_weighbridge.vyavantra_weighbridge.doctype.weighment_slip.weighment_slip import get_village_route_rows

	for weight in ("gross_weight", "tare_weight"):
		if weight in asked and not flt(doc.get(weight)):
			frappe.throw(_("{0} cannot be empty").format(_(doc.meta.get_label(weight))))

	if "farmer" in asked:
		if not doc.farmer:
			frappe.throw(_("A Weighment Slip needs a farmer"))
		farmer = frappe.db.get_value("Cane Supplier", doc.farmer, ["farmer_name", "village"], as_dict=True)
		doc.farmer_name, doc.village = farmer.farmer_name, farmer.village
		doc.village_name = frappe.db.get_value("Village Master", doc.village, "village_name") if doc.village else None
		# the route belongs to the village: keep it if the new village has it, take the only one it has,
		# otherwise ask
		routes = get_village_route_rows(doc.village)
		if routes and doc.route not in routes:
			if len(routes) == 1:
				doc.route = next(iter(routes))
			elif route in routes:
				doc.route = route
			else:
				doc.route = None
				result["needs_route"] = list(routes)
				return
		elif not routes:
			doc.route = None
		doc.set_route_details()

	if "vehicle" in asked:
		if not doc.vehicle:
			frappe.throw(_("A Weighment Slip needs a vehicle"))
		# the vehicle number on the slip itself is worked out by validate; the Diesel Pavati of the slip names the
		# same tractor, so it follows
		diesel = frappe.db.get_value(
			"Diesel Issue Entry", {"weighment_slip": doc.name, "docstatus": 1}, ["name", "tractor_number", "tractor_bill"], as_dict=True)
		if diesel and cstr(diesel.tractor_number) != cstr(doc.vehicle):
			if diesel.tractor_bill:
				result["blocks"].append(
					_("The Diesel Pavti {0} of this slip is already on Tractor Contractor Bill {1}").format(diesel.name, diesel.tractor_bill))
			else:
				result["extra"].append({
					"fieldname": "tractor_number", "derived": True, "old": cstr(diesel.tractor_number), "new": cstr(doc.vehicle),
					"label": _("Diesel Pavti {0}: Tractor").format(diesel.name),
				})
				result["after_save"].append(lambda: move_diesel_tractor(diesel.name, doc.vehicle))

	if "transport_contractor" in asked:
		diesel = frappe.db.get_value(
			"Diesel Issue Entry", {"weighment_slip": doc.name, "docstatus": 1},
			["name", "disel_receiver_name", "tractor_bill"], as_dict=True,
		)
		if diesel and cstr(diesel.disel_receiver_name) == cstr(orig.transport_contractor):
			if diesel.tractor_bill:
				result["blocks"].append(
					_("The Diesel Pavti {0} of this slip is already on Tractor Contractor Bill {1}").format(diesel.name, diesel.tractor_bill))
			elif doc.transport_contractor:
				result["extra"].append({
					"fieldname": "disel_receiver_name", "derived": True, "old": cstr(orig.transport_contractor),
					"new": cstr(doc.transport_contractor),
					"label": _("Diesel Pavti {0}: Contractor").format(diesel.name),
				})
				result["after_save"].append(lambda: move_diesel(diesel.name, doc.transport_contractor))


def move_diesel_tractor(diesel, tractor):
	"""The Diesel Pavti of the slip follows the slip's vehicle (a submitted entry, so written directly)."""
	number = frappe.db.get_value("Tractor Number", tractor, "tractor_number")
	frappe.db.set_value("Diesel Issue Entry", diesel, {"tractor_number": tractor, "vehicle_no": number}, update_modified=False)


def move_diesel(diesel, contractor):
	"""The Diesel Pavti of the slip follows its transport contractor (a submitted entry, so written directly)."""
	from vyavantra_weighbridge.vyavantra_weighbridge.doctype.diesel_issue_entry.names import update_names

	frappe.db.set_value("Diesel Issue Entry", diesel, "disel_receiver_name", contractor, update_modified=False)
	update_names("Contractor Master", contractor)
