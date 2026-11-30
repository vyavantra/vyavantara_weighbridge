// Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
// For license information, please see license.txt

const FB_PARTY_QUERY = "vyavantra_weighbridge.billing.parties_with_unbilled_slips";

frappe.ui.form.on("Farmer Bill", {
	setup(frm) {
		// slips are pulled in automatically once farmer and dates are set; rows can be removed
		// but never added by hand
		frm.get_field("slips").grid.cannot_add_rows = true;

		// only farmers with something left to bill: a submitted slip in the period that no other
		// bill has taken, whether that bill is submitted or only saved
		frm.set_query("farmer", () => ({
			query: FB_PARTY_QUERY,
			filters: {
				bill_doctype: "Farmer Bill",
				from_date: frm.doc.from_date,
				to_date: frm.doc.to_date,
				current: frm.doc.__islocal ? "" : frm.doc.name,
			},
		}));

		vyavantra.weighbridge.bill_payment.setup(frm);
	},
	company(frm) {
		vyavantra.weighbridge.bill_payment.company(frm);
	},
	refresh(frm) {
		vyavantra.weighbridge.apply_card_theme(frm, {
			dates_section: "📅",
			sb_farmer: "👤",
			sb_payment: "💳",
			sb_payee_details: "🏦",
			sb_weighment_slips: "🧾",
			sb_amounts: "🧮",
		});
		// Billing a period means working through one farmer after another. This carries the dates
		// straight into the next bill; a farmer leaves the list only once every slip of his in
		// the period is on a bill, so one billed for part of his slips still comes up.
		if (!frm.is_new()) {
			frm.add_custom_button(__("Create New Bill"), () => {
				frappe.new_doc("Farmer Bill", {
					bill_date: frm.doc.bill_date,
					from_date: frm.doc.from_date,
					to_date: frm.doc.to_date,
				});
			}).addClass("btn-primary");
		}

		vyavantra.weighbridge.bill_payment.refresh(frm);
	},
	farmer(frm) {
		load_slips(frm);
	},
	from_date(frm) {
		dates_changed(frm);
	},
	to_date(frm) {
		dates_changed(frm);
	},
});

// Changing a date invalidates both the chosen farmer (he may now be billed already, or have
// nothing left in the new period) and the rows that came from the old one.
function dates_changed(frm) {
	if (frm.doc.docstatus !== 0) return;
	clear_slips(frm);
	if (frm.doc.farmer) {
		frm.set_value("farmer", "").then(() => {
			frappe.show_alert({
				message: __("Dates changed — choose the farmer again"),
				indicator: "orange",
			});
		});
	}
}

function clear_slips(frm) {
	if (frm.doc.docstatus === 0 && (frm.doc.slips || []).length) {
		frm.clear_table("slips");
		frm.refresh_field("slips");
	}
}

// Replaces the old "Fetch Weighment Slips" button: as soon as the farmer and both dates are
// known, the period's unbilled slips are loaded.
function load_slips(frm) {
	if (frm.doc.docstatus !== 0) return;
	clear_slips(frm);
	if (!(frm.doc.farmer && frm.doc.from_date && frm.doc.to_date)) return;
	frm.call("fetch_slips").then(() => frm.refresh_fields());
}
