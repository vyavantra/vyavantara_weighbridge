// Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
// For license information, please see license.txt

const PATH = "vyavantra_weighbridge.vyavantra_weighbridge.doctype.diesel_issue_entry.diesel_issue_entry.";
const SETTINGS_PATH = "vyavantra_weighbridge.vyavantra_weighbridge.doctype.weighbridge_settings.weighbridge_settings.";
const DIESEL_PAVTI_FORMAT = "Diesel Issue Slip";

frappe.ui.form.on("Diesel Issue Entry", {
	setup(frm) {
		confirm_date_time_on_submit(frm);
		frm.set_query("disel_receiver_name", () => ({ filters: { contractor_type: ["in", ["Tractor Contractor", "Tractor / Cutting Contractor"]], disabled: 0 } }));
	},
	onload(frm) {
		// today, now and the shift of now - the user changes them when the diesel was issued earlier
		if (frm.is_new() && !frm.doc.petrol_pump_name) {
			frappe.xcall(SETTINGS_PATH + "get_default_masters").then((d) => d.petrol_pump && frm.set_value("petrol_pump_name", d.petrol_pump));
		}
		if (frm.is_new() && !frm.doc.weighment_slip) {
			frm.set_value("issue_date", frappe.datetime.get_today());
			frm.set_value("issue_time", frappe.datetime.now_time());
		}
	},
	issue_time(frm) {
		if (!frm.doc.issue_time) return;
		frappe.call({ method: PATH + "get_shift", args: { issue_time: frm.doc.issue_time } }).then((r) => {
			if (r.message) frm.set_value("shift", r.message);
		});
	},
	refresh(frm) {
		vyavantra.weighbridge.apply_card_theme(frm);
		vyavantra.weighbridge.hide_print_until_submitted(frm, __("Submit the entry first - it is printed after it is submitted"));
		if (frm.doc.docstatus === 1) {
			frm.add_custom_button(__("Print Diesel Pavti"), () => {
				frm.meta.default_print_format = DIESEL_PAVTI_FORMAT;
				frm.print_doc();
			}).addClass("btn-primary");
		}
	},
	tractor_number(frm) {
		// diesel issued on its own is recovered from the contractor who owns the tractor
		if (frm.doc.weighment_slip || !frm.doc.tractor_number) return;
		frappe.call({
			method: "vyavantra_weighbridge.vyavantra_weighbridge.doctype.weighment_slip.weighment_slip.get_tractor_contractor",
			args: { tractor: frm.doc.tractor_number },
		}).then((r) => {
			if (r.message) frm.set_value("disel_receiver_name", r.message);
		});
	},
});

// The date, time and shift decide which bill takes this diesel, so Submit asks about them.
function confirm_date_time_on_submit(frm) {
	vyavantra.weighbridge.replace_submit_confirm(frm, () =>
		vyavantra.weighbridge.diesel_datetime_question(
			frm.doc.issue_date, frm.doc.issue_time, frm.doc.shift, __("Are these correct? Submit {0}?", [frm.docname])
		)
	);
}
