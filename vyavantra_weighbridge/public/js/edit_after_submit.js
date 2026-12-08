// Editing chosen fields of a SUBMITTED Weighment Slip / Other Weight (rules: Weighbridge Settings >
// Edit After Submit; server side: edit_after_submit.py).
//
//   "Update Data" button -> a dialog with the fields this user may change -> "Review Changes" asks the
//   server what would change (the fields AND what follows from them) -> the review shows old -> new and
//   writes nothing -> "Confirm & Save" saves it.

frappe.provide("vyavantra.weighbridge");

const EAS = "vyavantra_weighbridge.edit_after_submit.";

vyavantra.weighbridge.update_data_button = function (frm) {
	if (frm.doc.docstatus !== 1) return;
	frappe
		.xcall(EAS + "get_editable", { doctype: frm.doctype, name: frm.doc.name })
		.then((fields) => {
			if (!fields || !fields.length || frm.doc.docstatus !== 1) return;
			frm.add_custom_button(__("Update Data"), () => eas_edit_dialog(frm, fields));
		})
		.catch(() => {});
};

function eas_edit_dialog(frm, defs) {
	const d = new frappe.ui.Dialog({
		title: __("Update Data"),
		size: "large",
		fields: defs
			.map((f) => ({
				fieldname: f.fieldname,
				label: f.label,
				fieldtype: f.fieldtype,
				options: f.options,
				default: f.value,
			}))
			.concat([
				{ fieldtype: "Section Break" },
				{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason (optional)") },
			]),
		primary_action_label: __("Review Changes"),
		primary_action(values) {
			const changed = {};
			defs.forEach((f) => {
				if (eas_differs(f, frm.doc[f.fieldname], values[f.fieldname])) changed[f.fieldname] = values[f.fieldname];
			});
			if (!Object.keys(changed).length) {
				frappe.show_alert({ message: __("Nothing was changed"), indicator: "orange" });
				return;
			}
			eas_review(frm, d, changed, values.reason, null);
		},
	});
	d.show();
}

function eas_differs(f, old, now) {
	if (f.fieldtype === "Int") return cint(old) !== cint(now);
	if (["Float", "Currency", "Percent"].includes(f.fieldtype)) return flt(old) !== flt(now);
	return (old || "").toString().trim() !== (now || "").toString().trim();
}

function eas_review(frm, edit_dialog, changed, reason, route) {
	frappe
		.xcall(EAS + "preview", { doctype: frm.doctype, name: frm.doc.name, values: changed, route })
		.then((r) => {
			if (r.needs_route && r.needs_route.length) {
				// the new farmer's village has several routes and none is the slip's: ask which
				frappe.prompt(
					[{ fieldname: "route", fieldtype: "Select", label: __("Village Route"), options: r.needs_route.join("\n"), reqd: 1 }],
					(v) => eas_review(frm, edit_dialog, changed, reason, v.route),
					__("This farmer's village has more than one route"),
					__("Continue")
				);
				return;
			}
			eas_confirm(frm, edit_dialog, changed, reason, route, r);
		});
}

function eas_confirm(frm, edit_dialog, changed, reason, route, r) {
	const esc = frappe.utils.escape_html;
	const blocked = r.blocks && r.blocks.length;
	const rows = (r.changes || [])
		.map(
			(c) => `<tr${c.derived ? "" : ' style="font-weight:600"'}>
				<td style="padding:5px 8px">${esc(c.label)}${c.derived ? ' <span class="text-muted">(' + __("follows") + ")</span>" : ""}</td>
				<td style="padding:5px 8px;color:#b42318">${esc(c.old || "-")}</td>
				<td style="padding:5px 8px;color:#067647">${esc(c.new || "-")}</td></tr>`
		)
		.join("");
	const body = blocked
		? `<div style="color:#b42318;font-weight:600;line-height:1.7">${r.blocks.map((b) => b).join("<br>")}</div>`
		: `<div class="text-muted" style="margin-bottom:8px">${__("Nothing is saved until you confirm.")}</div>
		   <table class="table table-bordered" style="font-size:13px"><thead><tr><th>${__("Field")}</th><th>${__("Now")}</th><th>${__("After")}</th></tr></thead><tbody>${rows}</tbody></table>`;
	const d = new frappe.ui.Dialog({
		title: blocked ? __("Cannot Update") : __("Review Changes"),
		size: "large",
		fields: [{ fieldtype: "HTML", fieldname: "body", options: body }],
		primary_action_label: blocked ? __("Close") : __("Confirm & Save"),
		primary_action() {
			if (blocked) return d.hide();
			frappe
				.xcall(EAS + "apply", { doctype: frm.doctype, name: frm.doc.name, values: changed, reason, route })
				.then(() => {
					d.hide();
					edit_dialog.hide();
					frappe.show_alert({ message: __("Updated"), indicator: "green" });
					frm.reload_doc();
				});
		},
	});
	d.show();
}
