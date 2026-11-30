// Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
// For license information, please see license.txt

// 10% of the Total Amount is held back as deposit; same figure as DEPOSIT_PERCENT in tractor_contractor_bill.py
const TCB_DEPOSIT_PERCENT = 10;

frappe.ui.form.on("Tractor Contractor Bill", {
	setup(frm) {
		// only contractors with something left to bill: a submitted slip in the period that no
		// other bill of this kind has taken, whether that bill is submitted or only saved
		frm.set_query("contractor", () => ({
			query: "vyavantra_weighbridge.billing.parties_with_unbilled_slips",
			filters: {
				bill_doctype: "Tractor Contractor Bill",
				from_date: frm.doc.from_date,
				to_date: frm.doc.to_date,
				current: frm.doc.__islocal ? "" : frm.doc.name,
				contractor_type: ["in", ["Tractor Contractor", "Tractor / Cutting Contractor"]],
			},
		}));
		// rows are pulled in automatically; they can be removed but not added by hand
		frm.get_field("slips").grid.cannot_add_rows = true;
		vyavantra.weighbridge.bill_payment.setup(frm);
	},
	company(frm) {
		vyavantra.weighbridge.bill_payment.company(frm);
	},
	refresh(frm) {
		vyavantra.weighbridge.apply_card_theme(frm, {
			sb_payment: "💳",
			sb_payee_details: "🏦",
			sb_weighment_slips: "🧾",
			sb_deductions: "➖",
			sb_payment_summary: "🧮",
		});
		// Billing a period means working through one contractor after another. This carries the
		// dates into the next bill; a contractor leaves the list only once every slip of his in
		// the period is on a bill, so one billed for part of his slips still comes up.
		if (!frm.is_new()) {
			frm.add_custom_button(__("Create New Bill"), () => {
				frappe.new_doc("Tractor Contractor Bill", {
					bill_date: frm.doc.bill_date,
					from_date: frm.doc.from_date,
					to_date: frm.doc.to_date,
				});
			}).addClass("btn-primary");
		}

		vyavantra.weighbridge.bill_payment.refresh(frm);
	},
	contractor(frm) {
		clear_slips(frm);
		frm.set_value("advance_deduction", 0);
		if (!frm.doc.contractor) return frm.set_value("outstanding_advance", 0);
		frappe.db.get_value("Contractor Master", frm.doc.contractor, "advance_balance").then((r) => {
			frm.set_value("outstanding_advance", flt((r.message || {}).advance_balance));
		});
		load_slips(frm);
	},
	commission_percent: calculate_totals,
	advance_deduction: calculate_totals,
	from_date: dates_changed,
	to_date: dates_changed,
});

// A new period invalidates the chosen contractor as well as the rows: he may already be
// billed for it, or have nothing left to bill.
function dates_changed(frm) {
	if (frm.doc.docstatus !== 0) return;
	clear_slips(frm);
	if (frm.doc.contractor) {
		frm.set_value("contractor", "").then(() => {
			frappe.show_alert({ message: __("Dates changed — choose the contractor again"), indicator: "orange" });
		});
	}
}

// Replaces the old "Fetch Weighment Slips" button.
function load_slips(frm) {
	if (frm.doc.docstatus !== 0) return;
	if (!(frm.doc.contractor && frm.doc.from_date && frm.doc.to_date)) return;
	frm.call("fetch_slips").then(() => frm.refresh_fields());
}

frappe.ui.form.on("Tractor Bill Slip", {
	slips_remove: calculate_totals,
});

function clear_slips(frm) {
	if (frm.doc.docstatus === 0 && (frm.doc.slips || []).length) {
		frm.clear_table("slips");
		frm.refresh_field("slips");
		calculate_totals(frm);
	}
}

// Same sums as TractorContractorBill.calculate(); the server repeats them on save and is the authority.
function calculate_totals(frm) {
	if (frm.doc.docstatus !== 0) return;
	let quantity = 0, amount = 0, diesel_qty = 0, diesel = 0;
	(frm.doc.slips || []).forEach((row) => {
		quantity += flt(row.quantity);
		amount += flt(row.amount);
		diesel_qty += flt(row.diesel_qty);
		diesel += flt(row.diesel_amount);
	});
	const total = flt(amount, 2);
	const deposit = flt((total * TCB_DEPOSIT_PERCENT) / 100, 2);
	const commission = flt((total * flt(frm.doc.commission_percent)) / 100, 2);
	const recovery = flt(flt(frm.doc.advance_deduction) + deposit + flt(diesel, 2), 2);
	frm.set_value({
		total_quantity: flt(quantity, 3),
		total_amount: total,
		total_diesel_qty: flt(diesel_qty, 3),
		deposit_deduction: deposit,
		other_deduction: flt(diesel, 2),
		commission: commission,
		total_deductions: recovery,
		net_payable: flt(total + commission - recovery, 2),
	});
}
