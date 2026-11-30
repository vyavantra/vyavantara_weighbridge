// Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
// For license information, please see license.txt

frappe.ui.form.on("Agent Bill", {
	setup(frm) {
		// only agents with something left to bill: a submitted slip in the period that no other
		// agent bill has taken, whether that bill is submitted or only saved
		frm.set_query("agent", () => ({
			query: "vyavantra_weighbridge.billing.parties_with_unbilled_slips",
			filters: {
				bill_doctype: "Agent Bill",
				from_date: frm.doc.from_date,
				to_date: frm.doc.to_date,
				current: frm.doc.__islocal ? "" : frm.doc.name,
			},
		}));
		frm.get_field("slips").grid.cannot_add_rows = true;
	},
	refresh(frm) {
		if (frm.doc.docstatus === 1 && flt(frm.doc.outstanding_amount) > 0) {
			frm.add_custom_button(__("Make Payment"), () => {
				frappe.new_doc("Weighbridge Payment", { bill_doctype: "Agent Bill", bill: frm.doc.name });
			}).addClass("btn-primary");
		}
		// Billing a period means working through one agent after another. This carries the dates
		// into the next bill; an agent leaves the list only once every slip of his in the period
		// is on a bill, so one billed for part of his slips still comes up.
		if (!frm.is_new()) {
			frm.add_custom_button(__("Create New Bill"), () => {
				frappe.new_doc("Agent Bill", {
					bill_date: frm.doc.bill_date,
					from_date: frm.doc.from_date,
					to_date: frm.doc.to_date,
				});
			}).addClass("btn-primary");
		}
	},
	// this used to be declared twice - the second one silently replaced the first, so the
	// commission rate and the balance headline never came through. One handler does both jobs.
	agent(frm) {
		clear_slips(frm);
		if (!frm.doc.agent) return;
		frappe.db.get_value("Cane Agent", frm.doc.agent, ["commission_rate", "advance_balance"]).then((r) => {
			const b = r.message || {};
			frm.set_value("commission_rate", b.commission_rate);
			frm.dashboard.set_headline(__("Advance balance: {0}", [format_currency(b.advance_balance)]));
		});
		load_slips(frm);
	},
	from_date: dates_changed,
	to_date: dates_changed,
});

// A new period invalidates the chosen agent as well as the rows.
function dates_changed(frm) {
	if (frm.doc.docstatus !== 0) return;
	clear_slips(frm);
	if (frm.doc.agent) {
		frm.set_value("agent", "").then(() => {
			frappe.show_alert({ message: __("Dates changed — choose the agent again"), indicator: "orange" });
		});
	}
}

function clear_slips(frm) {
	if (frm.doc.docstatus === 0 && (frm.doc.slips || []).length) {
		frm.clear_table("slips");
		frm.refresh_field("slips");
	}
}

// Replaces the old "Fetch Weighment Slips" button: as soon as the agent and both dates are
// known, the period's unbilled slips are loaded.
function load_slips(frm) {
	if (frm.doc.docstatus !== 0) return;
	if (!(frm.doc.agent && frm.doc.from_date && frm.doc.to_date)) return;
	frm.call("fetch_slips").then(() => frm.refresh_fields());
}
