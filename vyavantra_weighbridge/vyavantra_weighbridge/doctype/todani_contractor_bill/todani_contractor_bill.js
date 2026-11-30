// Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
// For license information, please see license.txt

frappe.ui.form.on("Todani Contractor Bill", {
	setup(frm) {
		// only contractors with something left to bill: a submitted slip in the period that no
		// other bill of this kind has taken, whether that bill is submitted or only saved
		frm.set_query("contractor", () => ({
			query: "vyavantra_weighbridge.billing.parties_with_unbilled_slips",
			filters: {
				bill_doctype: "Todani Contractor Bill",
				from_date: frm.doc.from_date,
				to_date: frm.doc.to_date,
				current: frm.doc.__islocal ? "" : frm.doc.name,
				contractor_type: ["in", ["Cutting Contractor", "Tractor / Cutting Contractor"]],
			},
		}));
		frm.get_field("slips").grid.cannot_add_rows = true;
	},
	refresh(frm) {
		if (frm.doc.docstatus === 1 && flt(frm.doc.outstanding_amount) > 0) {
			frm.add_custom_button(__("Make Payment"), () => {
				frappe.new_doc("Weighbridge Payment", { bill_doctype: "Todani Contractor Bill", bill: frm.doc.name });
			}).addClass("btn-primary");
		}
		// Billing a period means working through one contractor after another. This carries the
		// dates into the next bill; a contractor leaves the list only once every slip of his in
		// the period is on a bill, so one billed for part of his slips still comes up.
		if (!frm.is_new()) {
			frm.add_custom_button(__("Create New Bill"), () => {
				frappe.new_doc("Todani Contractor Bill", {
					bill_date: frm.doc.bill_date,
					from_date: frm.doc.from_date,
					to_date: frm.doc.to_date,
				});
			}).addClass("btn-primary");
		}

	},
	// this used to be declared twice - the second one silently replaced the first, so the
	// balance headline never ran. One handler now does both jobs.
	contractor(frm) {
		clear_slips(frm);
		if (!frm.doc.contractor) return;
		frappe.db.get_value("Contractor Master", frm.doc.contractor, ["advance_balance", "deposit_balance"]).then((r) => {
			const b = r.message || {};
			frm.dashboard.set_headline(
				__("Advance balance: {0} | Deposit balance: {1}", [
					format_currency(b.advance_balance),
					format_currency(b.deposit_balance),
				])
			);
		});
		load_slips(frm);
	},
	from_date: dates_changed,
	to_date: dates_changed,
});

// A new period invalidates the chosen contractor as well as the rows.
function dates_changed(frm) {
	if (frm.doc.docstatus !== 0) return;
	clear_slips(frm);
	if (frm.doc.contractor) {
		frm.set_value("contractor", "").then(() => {
			frappe.show_alert({ message: __("Dates changed — choose the contractor again"), indicator: "orange" });
		});
	}
}

function clear_slips(frm) {
	if (frm.doc.docstatus === 0 && (frm.doc.slips || []).length) {
		frm.clear_table("slips");
		frm.refresh_field("slips");
	}
}

// Replaces the old "Fetch Weighment Slips" button.
function load_slips(frm) {
	if (frm.doc.docstatus !== 0) return;
	if (!(frm.doc.contractor && frm.doc.from_date && frm.doc.to_date)) return;
	frm.call("fetch_slips").then(() => frm.refresh_fields());
}
