// Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
// For license information, please see license.txt

/* Tractors in the "New Contractor Master" popup.

   A contractor is almost always created from a Weighment Slip, in the middle of weighing a
   vehicle, and the tractor he has brought is the very next thing the operator knows. Frappe's
   quick entry cannot show it: has_child_table() in quick_entry.js abandons the popup
   altogether as soon as a child table is among its fields, and opens the full Contractor
   Master form instead - which loses the slip the operator was in the middle of.

   Frappe looks for `frappe.ui.form.<DocType>QuickEntryForm` before falling back to the
   default one (see make_quick_entry), so Contractor Master gets its own: the popup stays, with
   the tractor rows in it. Entering the tractor here pays off twice, because the slip then
   fills its own Vehicle from the contractor's one tractor.

   The grid is declared with its own `fields`, the way a dialog table is - the shape ERPNext
   uses for the BOM dialog - rather than leaning on the child doctype's own layout. */

frappe.provide("frappe.ui.form");

frappe.ui.form.ContractorMasterQuickEntryForm = class ContractorMasterQuickEntryForm extends (
	frappe.ui.form.QuickEntryForm
) {
	set_meta_and_mandatory_fields() {
		super.set_meta_and_mandatory_fields();
		this.mandatory = this.mandatory.concat([
			{ fieldtype: "Section Break", label: __("Tractors") },
			{
				fieldname: "tractors",
				fieldtype: "Table",
				label: __("Tractors"),
				// no `options` here on purpose: a dialog grid takes its columns from `fields`,
				// and naming the child doctype would set grid.doctype and send the grid looking
				// for a child meta the slip's page has never loaded. The server works the child
				// doctype out from the parent's own field.
				description: __("At least one Tractor Number is required, except for a Cutting Contractor."),
				data: [],
				fields: [
					{
						fieldname: "tractor_number",
						fieldtype: "Link",
						label: __("Tractor Number"),
						options: "Tractor Number",
						in_list_view: 1,
						// checked on Save as a whole (see insert), so a spare blank row is not an error
						reqd: 0,
						columns: 9,
					},
				],
			},
		]);
	}

	// the popup is kept even though one of its fields is a child table
	has_child_table() {
		return false;
	}

	// Checked before anything is sent: when the server refuses a save, quick entry gives the popup up
	// for the full form, and the slip the operator was on is lost.
	insert() {
		const doc = this.update_doc();
		if (doc.contractor_type !== "Cutting Contractor" && !doc.tractors.length) {
			frappe.msgprint({
				title: __("Tractor Number Required"),
				message: __("Add at least one Tractor Number for the new contractor"),
				indicator: "red",
			});
			this.dialog.working = false;
			return Promise.resolve();
		}
		return super.insert();
	}

	// a refusal from the server - a tractor that belongs to someone else - also leaves the popup open
	render_dialog() {
		this.skip_redirect_on_error = true;
		super.render_dialog();
	}

	update_doc() {
		const doc = super.update_doc();
		const grid = this.dialog.fields_dict.tractors;
		const rows = (grid && grid.get_value()) || [];
		// only the number is carried over, so the server names and parents the rows itself,
		// and the blank row a grid leaves behind is dropped rather than failing validation
		doc.tractors = rows
			.filter((row) => row.tractor_number)
			.map((row) => ({ tractor_number: row.tractor_number }));
		return doc;
	}
};
