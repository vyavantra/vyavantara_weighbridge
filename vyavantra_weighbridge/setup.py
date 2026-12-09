# Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
# For license information, please see license.txt

"""Roles, default shifts, print formats and seed masters for the weighbridge module.

Everything here is idempotent. The workspace, number cards and dashboard charts are NOT built here: they are
exported into the app (workspace/, number_card/, dashboard_chart/) and synced by `bench migrate`.
"""

import frappe

ROLES = ("Weighbridge Manager", "Weighbridge User", "Slip Boy")
# the three crushing shifts; the slip picks one from its time
SHIFTS = (
	("1st Shift Morning", "04:00:00", "12:00:00"),
	("2nd Shift Day", "12:00:00", "20:00:00"),
	("3rd Shift Night", "20:00:00", "04:00:00"),
)


def after_install():
	ensure_roles()
	after_migrate_setup()


def ensure_roles():
	for role in ROLES:
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(ignore_permissions=True)


def after_migrate_setup():
	ensure_roles()
	# One failing step must not abort the whole migrate (which rolls the deploy back): print its
	# traceback so the deploy log shows it, keep it in the Error Log, and carry on with the rest.
	for step in (
		create_shifts,
		ensure_bank_fields,
		ensure_discount_fields,
		seed_states,
		seed_varieties,
		seed_delivery_types,
		set_default_print_formats,
		ensure_report_print_formats,
		ensure_bill_workflows,
		ensure_workspace_dashboard,
		ensure_autoincrement_tables,
	):
		try:
			step()
			frappe.db.commit()
		except Exception:
			frappe.db.rollback()
			print(f"vyavantra_weighbridge after_migrate: {step.__name__} failed\n{frappe.get_traceback()}")
			frappe.log_error(title=f"after_migrate_setup: {step.__name__}")
			frappe.db.commit()


# A standard DocType cannot carry `default_print_format` in its JSON (DocType.validate throws), so it is
# applied as a Property Setter, which is what Customize Form creates.
DEFAULT_PRINT_FORMATS = (
	("Weighment Slip", "Weighment Slip Print"),
	("Other Weight", "General Weighment Slip Print"),
	("Diesel Issue Entry", "Diesel Issue Slip"),
	("Tractor Contractor Bill", "Tractor Contractor Bill Print"),
	# Farmer Bill has two formats; the pad one is what is actually printed
	("Farmer Bill", "Farmer Bill Pad Print"),
	("Todani Contractor Bill", "Todani Contractor Bill Print"),
	("Agent Bill", "Agent Bill Print"),
	("Weighbridge Payment", "Cheque Issue Voucher"),
	("Weighbridge Advance", "Weighbridge Advance Print"),
)


# report print formats created once: (Print Format, report, document type, folder under print_format/)
REPORT_PRINT_FORMATS = (
	("Tractor Contractor Tonnage Bill Print", "Tractor Contractor Tonnage Bill", "Tractor Contractor Bill", "tractor_contractor_tonnage_bill_print"),
	("Cane Supplier Tonnage Report Print", "Cane Supplier Tonnage Report", "Weighment Slip", "cane_supplier_tonnage_report_print"),
	("Transport Contractor Tonnage Report Print", "Transport Contractor Tonnage Report", "Weighment Slip", "transport_contractor_tonnage_report_print"),
)


def ensure_report_print_formats():
	"""These report print formats are created once and then belong to the office: each is a normal (not standard)
	Print Format, so it is edited from the UI, and a later migrate never overwrites it."""
	for name, report, doc_type, folder in REPORT_PRINT_FORMATS:
		if frappe.db.exists("Print Format", name) or not frappe.db.exists("Report", report):
			continue
		path = frappe.get_app_path("vyavantra_weighbridge", "vyavantra_weighbridge", "print_format", folder, folder + ".html")
		with open(path, encoding="utf-8") as f:
			html = f.read()
		frappe.get_doc({
			"doctype": "Print Format", "name": name, "doc_type": doc_type, "print_format_for": "Report", "report": report,
			"print_format_type": "JS", "standard": "No", "custom_format": 0, "module": "Vyavantra Weighbridge", "html": html,
			"font_size": 10, "page_number": "Hide", "margin_top": 15, "margin_bottom": 15, "margin_left": 15, "margin_right": 15,
		}).insert(ignore_permissions=True)


def set_default_print_formats():
	for doctype, print_format in DEFAULT_PRINT_FORMATS:
		if not (frappe.db.exists("DocType", doctype) and frappe.db.exists("Print Format", print_format)):
			continue
		frappe.make_property_setter(
			{
				"doctype": doctype,
				"doctype_or_field": "DocType",
				"property": "default_print_format",
				"value": print_format,
				"property_type": "Data",
			}
		)


def create_shifts():
	if not frappe.db.exists("DocType", "Weighbridge Shift"):
		return
	for name, start, end in SHIFTS:
		if not frappe.db.exists("Weighbridge Shift", name):
			frappe.get_doc(
				{"doctype": "Weighbridge Shift", "shift_name": name, "start_time": start, "end_time": end}
			).insert(ignore_permissions=True)


DELIVERY_TYPES = ("Farm Delivery", "Gate Cane", "Harvesting Machine")
VARIETIES = ("86032", "265", "10001", "15012", "671", "9805", "8005", "419", "0265")
# the masters carry a State so bills and cheques read right; everyone here is in Maharashtra, the rest
# are seeded for the odd supplier from across a border
STATES = (
	"Maharashtra",
	"Karnataka",
	"Gujarat",
	"Madhya Pradesh",
	"Telangana",
	"Andhra Pradesh",
	"Goa",
)


def seed_states():
	if not frappe.db.exists("DocType", "State Master"):
		return
	for state in STATES:
		if not frappe.db.exists("State Master", state):
			frappe.get_doc({"doctype": "State Master", "state_name": state}).insert(ignore_permissions=True)


def ensure_bank_fields():
	"""IFSC code and address on the core Bank doctype (the weighbridge uses Bank, not its own bank master)."""
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	create_custom_fields({"Bank": [
		{"fieldname": "ifsc_code", "fieldtype": "Data", "label": "IFSC Code", "insert_after": "bank_name",
		 "in_list_view": 1},
		{"fieldname": "bank_address", "fieldtype": "Small Text", "label": "Address", "insert_after": "ifsc_code"},
	]}, ignore_validate=True)


# Line discount the way a factory reads a bill: Qty and Rate stay exactly as typed, the discount only
# lowers the line Amount. ERPNext's own Discount (%) / Discount Amount work the other way round, they
# recompute Rate from Price List Rate, which hides the rate the buyer agreed on.
DISCOUNT_FIELDS = [
	{
		"fieldname": "vw_discount_type",
		"fieldtype": "Select",
		"label": "Discount Type",
		"options": "\nPercentage\nAmount",
		"insert_after": "rate",
		"in_list_view": 1,
		"columns": 1,
		"translatable": 0,
	},
	{
		"fieldname": "vw_discount_value",
		"fieldtype": "Float",
		"label": "Discount",
		"insert_after": "vw_discount_type",
		"depends_on": "eval:doc.vw_discount_type",
		"mandatory_depends_on": "eval:doc.vw_discount_type",
		"in_list_view": 1,
		"columns": 1,
		"description": "Percentage of the line, or a flat amount off the line",
	},
	{
		"fieldname": "vw_discount_amount",
		"fieldtype": "Currency",
		"label": "Discount Amount",
		"insert_after": "vw_discount_value",
		"depends_on": "eval:doc.vw_discount_type",
		"read_only": 1,
		"no_copy": 1,
		"description": "What the discount took off this line",
	},
]


def ensure_discount_fields():
	"""Discount Type / Discount on the invoice item rows of both Sales and Purchase Invoice."""
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	create_custom_fields(
		{dt: DISCOUNT_FIELDS for dt in ("Sales Invoice Item", "Purchase Invoice Item")},
		ignore_validate=True,
	)


def seed_varieties():
	if not frappe.db.exists("DocType", "Cane Variety"):
		return
	for v in VARIETIES:
		if not frappe.db.exists("Cane Variety", v):
			frappe.get_doc({"doctype": "Cane Variety", "variety_name": v}).insert(ignore_permissions=True)


def seed_delivery_types():
	if not frappe.db.exists("DocType", "Delivery Type"):
		return
	for d in DELIVERY_TYPES:
		if not frappe.db.exists("Delivery Type", d):
			frappe.get_doc({"doctype": "Delivery Type", "delivery_type_name": d}).insert(ignore_permissions=True)


# Bills that are paid through a workflow: saved as Unpaid, Pay submits the bill and books the payment.
BILL_WORKFLOWS = {
	"Farmer Bill Payment": "Farmer Bill",
	"Tractor Contractor Bill Payment": "Tractor Contractor Bill",
}
MANAGERS = ("Accounts Manager", "Weighbridge Manager", "System Manager")


def ensure_bill_workflows():
	"""Unpaid (saved) -> Pay -> Paid (submitted, payment booked) -> Cancel -> Cancelled (payment cancelled).

	The definition lives here: every migrate puts the workflows back to it.
	"""
	for state, style in (("Unpaid", "Warning"), ("Paid", "Success"), ("Cancelled", "Danger")):
		if not frappe.db.exists("Workflow State", state):
			frappe.get_doc({"doctype": "Workflow State", "workflow_state_name": state, "style": style}).insert(
				ignore_permissions=True
			)
	for action in ("Pay", "Cancel"):
		if not frappe.db.exists("Workflow Action Master", action):
			frappe.get_doc({"doctype": "Workflow Action Master", "workflow_action_name": action}).insert(
				ignore_permissions=True
			)

	def transitions(state, action, next_state, roles):
		return [
			{"state": state, "action": action, "next_state": next_state, "allowed": role, "allow_self_approval": 1}
			for role in roles
		]

	for name, doctype in BILL_WORKFLOWS.items():
		if not frappe.db.exists("DocType", doctype) or not frappe.get_meta(doctype).has_field("workflow_status"):
			continue
		workflow = frappe.get_doc("Workflow", name) if frappe.db.exists("Workflow", name) else frappe.new_doc("Workflow")
		workflow.update({
			"workflow_name": name,
			"document_type": doctype,
			"workflow_state_field": "workflow_status",
			"is_active": 1,
			"send_email_alert": 0,
		})
		workflow.set("states", [
			{"state": "Unpaid", "doc_status": "0", "allow_edit": "All"},
			{"state": "Paid", "doc_status": "1", "allow_edit": "System Manager"},
			{"state": "Cancelled", "doc_status": "2", "allow_edit": "System Manager"},
		])
		workflow.set("transitions", (
			transitions("Unpaid", "Pay", "Paid", (*MANAGERS, "Accounts User"))
			+ transitions("Paid", "Cancel", "Cancelled", MANAGERS)
		))
		workflow.save(ignore_permissions=True)


# ─────────────────────────────────────────────────────────────────────────────
# Workspace dashboard
#
# The workspace shows one Custom HTML Block instead of the stock link cards. The block's
# source lives in workspace_dashboard/ so it ships with the app and reaches every site on
# migrate; the Custom HTML Block record itself is just a copy of those three files.
# ─────────────────────────────────────────────────────────────────────────────

# (block, workspace, html file, id of the block inside the workspace). Both blocks share the
# same stylesheet and script; Billing Reports only has its own markup.
DASHBOARDS = (
	("Weighbridge Premium Dashboard", "Vyavantra Weighbridge", "dashboard.html", "vwb_premium_dash"),
	("Billing Reports Dashboard", "Billing Reports", "billing.html", "vwb_billing_dash"),
)


def ensure_workspace_dashboard():
	import json
	import os

	folder = os.path.join(os.path.dirname(__file__), "workspace_dashboard")
	for block_name, workspace, html_file, block_id in DASHBOARDS:
		try:
			parts = {}
			for key, filename in (("html", html_file), ("style", "dashboard.css"), ("script", "dashboard.js")):
				with open(os.path.join(folder, filename), encoding="utf-8") as f:
					parts[key] = f.read()
		except OSError:
			continue

		if frappe.db.exists("Custom HTML Block", block_name):
			block = frappe.get_doc("Custom HTML Block", block_name)
			if (block.html, block.style, block.script) != (parts["html"], parts["style"], parts["script"]):
				block.update(parts)
				block.save(ignore_permissions=True)
		else:
			block = frappe.get_doc({"doctype": "Custom HTML Block", "private": 0, **parts})
			block.insert(ignore_permissions=True, set_name=block_name)

		if not frappe.db.exists("Workspace", workspace):
			continue

		# Point the workspace at the block. This part runs even when the block itself was already
		# up to date: re-importing the workspace JSON (which migrate does whenever its `modified`
		# moves) resets `content` back to the stock cards, and without this the dashboard would
		# quietly disappear. The Workspace Link rows are left alone - they still drive the sidebar
		# and global search, the dashboard just renders in their place.
		content = json.dumps([{
			"id": block_id, "type": "custom_block", "data": {"custom_block_name": block_name, "col": 12},
		}])
		wired = frappe.db.get_value("Workspace", workspace, "content") == content
		has_row = frappe.db.exists("Workspace Custom Block", {"parent": workspace, "custom_block_name": block_name})
		if wired and has_row:
			continue

		frappe.db.set_value("Workspace", workspace, "content", content, update_modified=False)
		frappe.db.delete("Workspace Custom Block", {"parent": workspace})
		frappe.get_doc({
			"doctype": "Workspace Custom Block", "parent": workspace,
			"parenttype": "Workspace", "parentfield": "custom_blocks",
			"custom_block_name": block_name, "label": block_name, "idx": 1,
		}).insert(ignore_permissions=True)


def ensure_autoincrement_tables():
	"""Give every Autoincrement doctype the sequence and bigint name column it needs.

	Frappe only builds those when the table is first created. A doctype that is switched to
	Autoincrement later - as Farmer Bill, Weighment Slip, Diesel Issue Entry and Tractor
	Contractor Bill were - keeps its varchar name column and gets no sequence, so the first
	"+ New" fails with "Unknown SEQUENCE". Idempotent, so it simply does nothing once set up.
	"""
	doctypes = frappe.get_all(
		"DocType",
		filters={"module": "Vyavantra Weighbridge", "naming_rule": "Autoincrement", "issingle": 0},
		pluck="name",
	)
	for doctype in doctypes:
		table = "tab" + doctype

		# 1. the sequence the next id is read from
		frappe.db.create_sequence(doctype, check_not_exists=True)

		# 2. the column itself. Only safe while every existing name is already a number -
		#    a leftover "FB-2026-00004" cannot become a bigint.
		col = frappe.db.sql(
			"""select data_type from information_schema.columns
			where table_schema = %s and table_name = %s and column_name = 'name'""",
			(frappe.conf.db_name, table),
		)
		if col and col[0][0].lower() not in ("bigint", "int"):
			non_numeric = frappe.db.sql(
				f"select name from `{table}` where name regexp '[^0-9]' limit 1"
			)
			if non_numeric:
				frappe.log_error(
					title="Autoincrement name column not converted",
					message=(
						f"{doctype} still holds non-numeric ids such as {non_numeric[0][0]}. "
						"Remove or rename them, then migrate again."
					),
				)
				continue
			frappe.db.change_column_type(doctype, "name", "bigint", nullable=False)

		# 3. point the sequence past whatever is already there
		max_id = frappe.db.sql(f"select max(cast(name as unsigned)) from `{table}`")[0][0] or 0
		frappe.db.set_next_sequence_val(doctype, int(max_id), is_val_used=True)
