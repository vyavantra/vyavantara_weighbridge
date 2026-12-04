(function () {
	const root = root_element;
	const $ = (role) => root.querySelector('[data-role="' + role + '"]');

	// ── navigation ────────────────────────────────────────────────
	root.querySelectorAll("[data-kind]").forEach((el) => {
		const go = () => {
			const kind = el.getAttribute("data-kind");
			const target = el.getAttribute("data-target");
			if (kind === "new") {
				frappe.new_doc(target);
			} else if (kind === "drafts") {
				frappe.route_options = { docstatus: "0" }; // a string: Frappe drops a plain 0 as empty
				frappe.set_route("list", target);
			} else if (kind === "report") {
				// every report here is a Script Report, and those only ever open at
				// /app/query-report/<name>. The doctype/view/report route is for
				// Report Builder reports and renders nothing for these.
				frappe.set_route("query-report", target);
			} else {
				// a tile opens the list on the filters it was counted with (set below, once the figures are in)
				frappe.route_options = el._filters || null;
				frappe.set_route("list", target);
			}
		};
		el.addEventListener("click", go);
		// the stat tiles are divs, so give them the keyboard behaviour a button has
		if (el.tagName !== "BUTTON") {
			el.setAttribute("tabindex", "0");
			el.setAttribute("role", "link");
			el.addEventListener("keydown", (e) => {
				if (e.key === "Enter" || e.key === " ") {
					e.preventDefault();
					go();
				}
			});
		}
	});

	// each link gets the small round document icon the cards show beside it
	const LINK_ICON = '<span class="vwb-lic"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">' +
		'<path d="M7 3h7l4 4v13a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z"/><path d="M14 3v4h4M9 13h6M9 17h6" stroke-linecap="round"/></svg></span>';
	root.querySelectorAll(".vwb-link").forEach((el) => el.insertAdjacentHTML("afterbegin", LINK_ICON));

	// ── hide what this user may not open ──────────────────────────
	// Runs twice: once straight away off frappe's own boot data, then again when the
	// server answers. The first pass matters - if the stats call ever fails, the page
	// must still not show a card the user has no business seeing.
	function applyPermissions(can) {
		if (!can) {
			const boot = (frappe.boot && frappe.boot.user && frappe.boot.user.can_read) || null;
			if (!boot) return;
			can = {};
			boot.forEach((dt) => { can[dt] = true; });
			// an unlisted doctype means "not readable" only because boot lists every
			// readable one, so flip the default for anything the page asks about
			root.querySelectorAll("[data-target], [data-needs]").forEach((el) => {
				const needs = el.getAttribute("data-needs");
				(needs ? needs.split("|") : [el.getAttribute("data-target")]).forEach((dt) => {
					if (dt && can[dt] === undefined) can[dt] = false;
				});
			});
		}
		const allowed = (el) => {
			const needs = el.getAttribute("data-needs");
			const list = needs
				? needs.split("|")
				: [el.getAttribute("data-target")];
			// a "needs" list means: show when ANY one of them is readable
			return list.some((dt) => can[dt] !== false);
		};

		root.querySelectorAll(".vwb-link, .vwb-stat, .vwb-new, .vwb-qa").forEach((el) => {
			if (!allowed(el)) el.hidden = true;
		});
		// a card with nothing left to show goes too
		root.querySelectorAll(".vwb-card").forEach((card) => {
			const live = card.querySelectorAll(".vwb-link:not([hidden])").length;
			if (!live) card.hidden = true;
		});
		const quick = root.querySelector(".vwb-quick");
		if (quick && !quick.querySelectorAll(".vwb-qa:not([hidden])").length) quick.hidden = true;
		// and if every tile went, drop the whole strip so there is no empty gap
		const stats = root.querySelector(".vwb-stats");
		if (stats && !stats.querySelectorAll(".vwb-stat:not([hidden])").length) {
			stats.hidden = true;
		}
	}

	// ── numbers ───────────────────────────────────────────────────
	const fmt = (n) => (n || 0).toLocaleString("en-IN");
	const tonnes = (kg) => {
		const t = (kg || 0) / 1000;
		if (!t) return "0";
		const dp = t < 100 ? 2 : 1;
		return t.toLocaleString("en-IN", { minimumFractionDigits: dp, maximumFractionDigits: dp });
	};
	const put = (role, text, isZero) => {
		const el = $(role);
		if (!el) return;
		el.textContent = text;
		el.classList.toggle("is-zero", !!isZero);
	};

	function sparkline(trend) {
		const svg = $("spark");
		if (!svg || !trend || !trend.length) return;
		const vals = trend.map((d) => d.kg || 0);
		const max = Math.max.apply(null, vals);
		const W = 120, H = 28, n = vals.length;
		if (!max) {
			svg.innerHTML = '<line x1="0" y1="' + (H - 2) + '" x2="' + W + '" y2="' + (H - 2) +
				'" stroke="#dfe5ec" stroke-width="1.5" stroke-linecap="round"/>';
			return;
		}
		const step = W / (n - 1);
		const pts = vals.map((v, i) => [i * step, H - 2 - (v / max) * (H - 6)]);
		const line = pts.map((p) => p[0].toFixed(1) + "," + p[1].toFixed(1)).join(" ");
		const area = "0," + H + " " + line + " " + W + "," + H;
		const last = pts[pts.length - 1];
		svg.innerHTML =
			'<polygon points="' + area + '" fill="rgba(13,122,62,0.13)"/>' +
			'<polyline points="' + line + '" fill="none" stroke="#0d7a3e" stroke-width="1.8" ' +
			'stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>' +
			'<circle cx="' + last[0].toFixed(1) + '" cy="' + last[1].toFixed(1) + '" r="2.6" fill="#0d7a3e"/>';
	}

	// the last seven days as bars, beside This month
	function bars(trend) {
		const svg = $("bars");
		if (!svg || !trend || !trend.length) return;
		const vals = trend.map((d) => d.kg || 0);
		const max = Math.max.apply(null, vals) || 1;
		const n = vals.length, W = 84, H = 36, gap = 4, bw = (W - gap * (n - 1)) / n;
		svg.innerHTML = vals.map((v, i) => {
			const h = Math.max(3, (v / max) * (H - 2));
			return '<rect x="' + (i * (bw + gap)).toFixed(1) + '" y="' + (H - h).toFixed(1) + '" width="' + bw.toFixed(1) +
				'" height="' + h.toFixed(1) + '" rx="2" fill="#3b6fe0" opacity="' + (0.3 + 0.7 * (i + 1) / n).toFixed(2) + '"/>';
		}).join("");
	}

	applyPermissions(null); // immediate pass, before the server is asked anything

	frappe.call({ method: "vyavantra_weighbridge.api.workspace_stats" }).then((r) => {
		const s = (r && r.message) || {};
		applyPermissions(s.can_read);

		if (s.can_read_slips) {
			const slips = (n) => fmt(n) + " slip" + (n === 1 ? "" : "s");
			put("month_kg", tonnes(s.month_kg) + " MT", !s.month_kg);
			$("month_slips").textContent = slips(s.month_slips);
			put("today_kg_v", tonnes(s.today_kg) + " MT", !s.today_kg);
			$("today_kg").textContent = s.today_slips ? slips(s.today_slips) + " submitted" : "no slips yet today";
			if (s.shift) {
				put("shift_kg", tonnes(s.shift_kg) + " MT", !s.shift_kg);
				$("shift_name").textContent = s.shift + " \u00b7 " + slips(s.shift_slips);
			} else {
				put("shift_kg", "\u2014", true);
				$("shift_name").textContent = "no shift running now";
			}
			put("open_drafts", fmt(s.open_drafts), !s.open_drafts);
			$("tile_drafts").classList.toggle("is-pending", s.open_drafts > 0);
			sparkline(s.trend);
			bars(s.trend);

			// what each tile opens: the submitted slips that were counted in it, by shift day
			const tile = (role, filters) => { const el = $(role); if (el) el._filters = filters; };
			tile("tile_month", { docstatus: 1, shift_day: ["between", [s.month_from, s.date]] });
			tile("tile_today", { docstatus: 1, shift_day: s.date });
			if (s.shift) tile("tile_shift", { docstatus: 1, shift: s.shift, shift_day: s.shift_day });
		}
	}).catch(() => {
		// the figures are a bonus; the links must keep working without them
		root.querySelectorAll(".vwb-stat").forEach((el) => { el.hidden = true; });
		const strip = root.querySelector(".vwb-stats");
		if (strip) strip.hidden = true;
	});
})();
