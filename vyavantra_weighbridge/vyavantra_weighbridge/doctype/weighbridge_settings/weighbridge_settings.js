// Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
// For license information, please see license.txt

const EAS_SETTINGS = "vyavantra_weighbridge.edit_after_submit.";

frappe.ui.form.on("Weighbridge Settings", {
	refresh(frm) {
		// rows are made with the dialog, so the field list always comes from what the server offers
		const grid = frm.fields_dict.edit_rules && frm.fields_dict.edit_rules.grid;
		if (grid && !grid.__eas_button) {
			grid.__eas_button = true;
			grid.add_custom_button(__("Add Fields"), () => add_edit_rules(frm));
		}
	},
});

function add_edit_rules(frm) {
	const fields_html = (list) =>
		list
			.map(
				(f) => `<label style="display:block;margin:4px 0"><input type="checkbox" class="eas-field" value="${f.fieldname}" data-label="${frappe.utils.escape_html(f.label)}"> ${frappe.utils.escape_html(f.label)}</label>`
			)
			.join("");
	const d = new frappe.ui.Dialog({
		title: __("Add Fields"),
		fields: [
			{ fieldname: "reference_doctype", fieldtype: "Select", label: __("Doctype"), options: "Weighment Slip\nOther Weight", reqd: 1, default: "Weighment Slip",
				change() { load_fields(); } },
			{ fieldname: "role", fieldtype: "Link", label: __("Role"), options: "Role", reqd: 1,
				change() { warn_permissions(); } },
			{ fieldname: "fields", fieldtype: "HTML", label: __("Fields") },
		],
		primary_action_label: __("Add"),
		primary_action(values) {
			const picked = d.$wrapper.find(".eas-field:checked").toArray();
			if (!picked.length) return frappe.msgprint(__("Tick at least one field"));
			const have = new Set((frm.doc.edit_rules || []).map((r) => [r.reference_doctype, r.role, r.fieldname].join("|")));
			picked.forEach((el) => {
				const key = [values.reference_doctype, values.role, el.value].join("|");
				if (have.has(key)) return;
				frm.add_child("edit_rules", {
					reference_doctype: values.reference_doctype, role: values.role,
					fieldname: el.value, field_label: el.dataset.label,
				});
			});
			frm.refresh_field("edit_rules");
			frm.dirty();
			d.hide();
			frappe.show_alert({ message: __("Added. Save the settings to keep them."), indicator: "green" });
		},
	});

	function load_fields() {
		const dt = d.get_value("reference_doctype");
		if (!dt) return;
		frappe.xcall(EAS_SETTINGS + "get_offered_fields", { doctype: dt }).then((list) => {
			d.fields_dict.fields.$wrapper.html(`<div style="max-height:320px;overflow:auto">${fields_html(list)}</div>`);
		});
	}
	function warn_permissions() {
		const dt = d.get_value("reference_doctype"), role = d.get_value("role");
		if (!dt || !role) return;
		frappe.xcall(EAS_SETTINGS + "missing_permissions", { doctype: dt, role }).then((missing) => {
			if (missing && missing.length)
				frappe.msgprint({
					title: __("Permission missing"),
					indicator: "orange",
					message: __("{0} has no {1} permission on {2}. Without it the role cannot save an edit after submit. Give it in Role Permissions Manager.", [role, missing.join(" / "), dt]),
				});
		});
	}
	d.show();
	load_fields();
}
