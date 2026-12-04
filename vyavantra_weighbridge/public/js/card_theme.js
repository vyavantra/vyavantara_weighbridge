// Shared "Desktop-App" card theme — same visual language as Weighment Slip
// (white rounded cards, blue gradient section headers, bold labels) applied to the
// other main transactional forms. Pure UI: it only adds a CSS class and a header
// strip above each section; it never reads or changes field values.

frappe.provide("vyavantra.weighbridge");

/**
 * @param {object} frm
 * @param {object} [icons] - optional {fieldname: "emoji"} map; a section without an
 *     entry gets a generic document icon. Pass {fieldname: null} to skip a section
 *     (leave it as a plain card with no header bar, e.g. one with no label).
 */
vyavantra.weighbridge.apply_card_theme = function (frm, icons = {}) {
	frm.page.wrapper.addClass("wbs-card-form");

	frm.$wrapper.find(".form-section[data-fieldname]").each(function () {
		const $section = $(this);
		const fieldname = $section.attr("data-fieldname");
		if (fieldname in icons && icons[fieldname] === null) return;
		if ($section.find("> .wbs-card-header").length) return; // already injected

		const $head = $section.find("> .section-head").first();
		const label = $head.length
			? $.trim($head.clone().find(".collapse-indicator").remove().end().text())
			: "";
		if (!label) return;

		const icon = icons[fieldname] || "📄";
		$section.prepend(
			`<div class="wbs-card-header"><span class="wbs-icon">${icon}</span> ${frappe.utils.escape_html(label)}</div>`
		);
	});
};

// The question put before a Diesel Issue Entry is made: its date, time and shift decide which bill takes the diesel.
vyavantra.weighbridge.diesel_datetime_question = function (date, time, shift, question) {
	const b = (v) => `<b>${frappe.utils.escape_html(String(v ?? ""))}</b>`;
	return `<span class="wbs-confirm-datetime">${__("Issue Date {0}, Time {1}, Shift {2}", [b(frappe.datetime.str_to_user(date)), b(time), b(shift)])}</span>
		<span class="wbs-confirm-question">${question}</span>`;
};

// Frappe asks "Permanently Submit X?" before a submit. This puts `html(frm)` in the place of that sentence, so the
// form's own warning is the one question asked - not a second one after Frappe's. Only this form is changed.
vyavantra.weighbridge.replace_submit_confirm = function (frm, html) {
	const submit = frm.savesubmit.bind(frm);
	frm.savesubmit = (...args) => {
		const confirm = frappe.confirm;
		frappe.confirm = (message, ...rest) => confirm(html(frm), ...rest);
		try {
			return submit(...args);
		} finally {
			frappe.confirm = confirm;
		}
	};
};

// A large green message at the top-centre of the page, where it cannot be missed (Frappe's own alert sits small in
// the bottom corner). It takes no click and goes by itself.
vyavantra.weighbridge.big_toast = function (message, ms = 2600) {
	const $el = $(`<div class="wbs-celebrate"><div class="wbs-celebrate-badge"><span class="wbs-celebrate-tick">&#10004;</span><span>${frappe.utils.escape_html(message)}</span></div></div>`);
	$("body").append($el);
	setTimeout(() => $el.fadeOut(400, () => $el.remove()), ms);
};

// A short, light celebration after a submit: a tick with the message, and confetti that falls and fades.
// It covers the page for about three seconds, never takes a click, and is skipped when the user has asked
// the system for less motion.
vyavantra.weighbridge.celebrate = function (message) {
	if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return frappe.show_alert({ message, indicator: "green" }, 5);
	const colors = ["#f97316", "#22c55e", "#3b82f6", "#eab308", "#ec4899", "#8b5cf6"];
	const pieces = Array.from({ length: 48 }, (_, i) => {
		const style = `left:${(i * 37) % 100}%;background:${colors[i % colors.length]};animation-delay:${(i % 12) * 0.08}s;animation-duration:${1.6 + (i % 5) * 0.25}s;--drift:${((i * 53) % 120) - 60}px`;
		return `<i style="${style}"></i>`;
	}).join("");
	const $el = $(`<div class="wbs-celebrate"><div class="wbs-celebrate-confetti">${pieces}</div>
		<div class="wbs-celebrate-badge"><span class="wbs-celebrate-tick">&#10004;</span><span>${frappe.utils.escape_html(message)}</span></div></div>`);
	$("body").append($el);
	setTimeout(() => $el.fadeOut(400, () => $el.remove()), 2800);
};

// A draft is not printed: no Print icon, no Print in the menu, no Ctrl+P (the server refuses it as well).
vyavantra.weighbridge.hide_print_until_submitted = function (frm, message) {
	frm.__wbs_print_doc = frm.__wbs_print_doc || frm.print_doc;
	const draft = frm.doc.docstatus === 0;
	frm.print_doc = draft ? () => frappe.msgprint(message) : frm.__wbs_print_doc;
	if (!draft) return;
	frm.toolbar?.print_icon?.hide();
	frm.page.menu.find(`a[data-label="${encodeURIComponent(__("Print"))}"]`).parent().hide();
};
