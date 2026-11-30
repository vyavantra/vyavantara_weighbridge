// Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
// For license information, please see license.txt

const CRM_RATES_ON = "vyavantra_weighbridge.vyavantra_weighbridge.doctype.cane_rate_master.cane_rate_master.rates_on";

frappe.ui.form.on("Cane Rate Master", {
	setup(frm) {
		frm.set_query("delivery_type", "rates", () => ({ filters: { disabled: 0 } }));
	},
	refresh(frm) {
		seed_rows(frm);
		show_current_rates(frm);
		// Rates move during a season. Rather than editing a rate in place - which would change
		// what every past slip was worth - a change starts a new period from its own date.
		if (!frm.is_new()) {
			frm.add_custom_button(__("New Rate Period"), () => add_rate_period(frm)).addClass("btn-primary");
		}
	},
});

// a new master starts with one row per enabled Delivery Type, only the rates are left to fill
// (Frappe already adds one empty row to a required table, so "empty" means no rate entered yet)
function seed_rows(frm) {
	const untouched = () => (frm.doc.rates || []).every((row) => !row.cane_rate);
	if (!frm.is_new() || !untouched()) return;
	frappe.db
		.get_list("Delivery Type", { filters: { disabled: 0 }, pluck: "name", order_by: "creation", limit: 50 })
		.then((types) => {
			if (!frm.is_new() || !untouched()) return;
			frm.clear_table("rates");
			types.forEach((delivery_type) =>
				frm.add_child("rates", { delivery_type, from_date: frm.doc.effective_from })
			);
			frm.refresh_field("rates");
		});
}

// What a slip written today would actually be paid — read from the same place a slip reads it,
// so the form never offers a second opinion of its own.
function show_current_rates(frm) {
	if (frm.is_new()) return;
	frappe.call({ method: CRM_RATES_ON, callback: ({ message }) => {
		const rows = message || [];
		if (!rows.length) {
			frm.dashboard.set_headline(
				__("No cane rate applies today — check the From Date and To Date on the rate rows.")
			);
			return;
		}
		// the headline is rendered as HTML, and a Delivery Type name is master data, not ours
		const parts = rows.map(
			(r) => `${frappe.utils.escape_html(r.delivery_type)}: ${format_currency(r.cane_rate)}`
		);
		frm.dashboard.set_headline(__("Rates in use today — {0}", [parts.join(" &nbsp;|&nbsp; ")]));
	} });
}

// Copies each Delivery Type's latest rates into a new row starting on the chosen date, ready to
// be edited. The old rows stay exactly as they are, so slips already written keep their rates.
function add_rate_period(frm) {
	frappe.prompt(
		[{
			fieldname: "from_date",
			fieldtype: "Date",
			label: __("New rates apply from"),
			reqd: 1,
			default: frappe.datetime.get_today(),
			description: __("Slips dated before this keep the rates they have now."),
		}],
		({ from_date }) => {
			const latest = {};
			(frm.doc.rates || []).forEach((row) => {
				if (!row.delivery_type) return;
				const start = row.from_date || frm.doc.effective_from || "";
				const held = latest[row.delivery_type];
				if (!held || start > held.start) latest[row.delivery_type] = { start, row };
			});
			let added = 0;
			Object.keys(latest).forEach((delivery_type) => {
				if (latest[delivery_type].start === from_date) return; // that day is already a period start
				const src = latest[delivery_type].row;
				frm.add_child("rates", {
					delivery_type,
					from_date,
					cane_rate: src.cane_rate,
					todani_rate: src.todani_rate,
					farak_rate: src.farak_rate,
				});
				added += 1;
			});
			frm.refresh_field("rates");
			if (!added) {
				frappe.msgprint(__("Every Delivery Type already has a rate starting on that date."));
				return;
			}
			frappe.show_alert({
				message: __("{0} rows added — change the rates in them and save", [added]),
				indicator: "green",
			});
		},
		__("New Rate Period"),
		__("Add rows")
	);
}
