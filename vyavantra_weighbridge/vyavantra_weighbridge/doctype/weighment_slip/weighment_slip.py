# Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
# For license information, please see license.txt

from decimal import ROUND_HALF_UP, Decimal

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, get_time, getdate, nowtime

from vyavantra_weighbridge.duplicates import is_new_or_changed, throw_duplicate, tidy
from vyavantra_weighbridge.report_utils import slip_day
from vyavantra_weighbridge.weighing import stamp_for_submit

BILL_LINKS = ("farmer_bill", "tractor_bill", "todani_bill", "agent_bill")


def round_kg(value):
	"""Whole kilograms, half rounded up (2.5 -> 3). Decimal keeps 1.005-style floats from rounding the wrong way.
	The client mirrors this in weighment_slip.js (`kg()`); both must give the same figure."""
	return int(Decimal(repr(flt(value))).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def percent_of_kg(kg, percent):
	"""`percent` % of `kg` as whole kilograms, half rounded up."""
	return int((Decimal(repr(flt(kg))) * Decimal(repr(flt(percent))) / 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


class WeighmentSlip(Document):
	def before_insert(self):
		self.serial_no = (
			cint(
				frappe.db.sql(
					"select max(serial_no) from `tabWeighment Slip` where slip_date = %s", self.slip_date
				)[0][0]
			)
			+ 1
		)

	def validate(self):
		if not self.slip_time:
			self.slip_time = nowtime()
		self.set_vehicle_defaults()
		if self.docstatus == 0:
			self.shift = get_shift_for_time(self.slip_time)
			self.set_route_details()
			self.fetch_rates()
		self.validate_contractors()
		self.validate_trailers()
		self.check_trolley()
		self.check_field_slip()
		self.calculate_weights()
		if self.amended_from and not self.correction_reason:
			frappe.throw(_("Please enter the reason for the re-weighing / correction"))

	def before_print(self, settings=None):
		"""Every print route - the print page, PDF, the preview - passes here. A draft is not printed: its date, shift
		and rates are only settled when it is submitted."""
		if self.docstatus == 0:
			frappe.throw(_("Submit the Weighment Slip before printing it"), frappe.PermissionError)

	def check_trolley(self):
		"""Either Trolley Type will do. The form marks each one mandatory while the other is empty
		(mandatory_depends_on), but Frappe applies that in the form only, so the server asks too."""
		if self.docstatus < 2 and not (self.trolley_type or self.trolley_type_2):
			frappe.throw(_("Select Trolley Type 1 or Trolley Type 2"), title=_("Trolley Type Required"))

	def check_field_slip(self):
		"""One paper field slip, one Weighment Slip. A cancelled slip gives its number up, so it can be amended."""
		if not self.field_slip_number or not is_new_or_changed(self, "field_slip_number"):
			return
		self.field_slip_number = tidy(self.field_slip_number)
		existing = duplicate_field_slip(self.field_slip_number, self.name)
		if existing:
			throw_duplicate(self.doctype, existing, _("Field Slip Number {0} is already on Weighment Slip {1}").format(
				frappe.bold(self.field_slip_number), existing))

	def validate_trailers(self):
		"""The member's cane can arrive on two trailers behind one tractor, but not twice on the same one."""
		if self.trailer_2 and self.trailer_2 == self.trailer:
			frappe.throw(_("Trailer 2 cannot be the same as Trailer 1"))
		if self.trailer_2 and not self.trailer:
			frappe.throw(_("Please fill Trailer 1 before Trailer 2"))

	# --- defaults ---------------------------------------------------------------------
	def set_vehicle_defaults(self):
		if self.vehicle:
			# the number itself, kept on the slip for registers and bills (the link holds the record id)
			self.vehicle_no = frappe.db.get_value("Tractor Number", self.vehicle, "tractor_number")
			if not self.transport_contractor:
				self.transport_contractor = get_tractor_contractor(self.vehicle)
		if self.farmer and not self.village:
			self.village = frappe.db.get_value("Cane Supplier", self.farmer, "village")

	def set_route_details(self):
		routes = get_village_route_rows(self.village)
		if self.route:
			if not self.village:
				frappe.throw(_("Select the member (village) before the route"))
			row = routes.get(self.route)
			if not row:
				frappe.throw(_("Route {0} is not defined for village {1}").format(self.route, self.village))
			self.distance = flt(row.distance_km)
			self.transport_rate = flt(row.transport_rate)
		elif routes:
			frappe.throw(_("Please select a route for village {0}").format(self.village))
		else:
			# village without routes: no distance and no route rate
			self.distance = 0
			self.transport_rate = 0

	def fetch_rates(self):
		rates = get_rate_master_rates(slip_day(self.slip_date, self.slip_time, self.shift), self.delivery_type)
		if not rates:
			frappe.throw(
				_("No Cane Rate Master has a rate for Delivery Type {0} on {1}").format(
					frappe.bold(self.delivery_type), frappe.format(getdate(self.slip_date), "Date")
				)
			)
		self.cane_rate = rates["cane_rate"]
		self.todani_rate = rates["todani_rate"]
		self.farakt_rate = rates["farakt_rate"]
		# The same effective-dated master supplies the displayed percent and the calculated deduction.
		self.binding_deduction_percent = rates["binding_deduction_percent"]

	def validate_contractors(self):
		for field, allowed in (
			("transport_contractor", ("Tractor Contractor", "Tractor / Cutting Contractor")),
			("cutting_contractor", ("Cutting Contractor", "Tractor / Cutting Contractor")),
		):
			c = self.get(field)
			if c:
				ctype = frappe.db.get_value("Contractor Master", c, "contractor_type")
				if ctype not in allowed:
					frappe.throw(
						_("{0} must be a {1} contractor").format(self.meta.get_label(field), _(" / ").join(allowed))
					)

	def calculate_weights(self):
		"""Every weight is whole kilograms. Cane Weight = Loaded - Empty.
		Binding Material = Binding Deduction % (Cane Rate Master) of the Cane Weight, so 1% takes 10 Kg off a ton.
		Net Cane Weight = Cane Weight - Binding Material. Other Deduction (Kg) = Other Deduction % of the Net Cane Weight.
		Net Weight = Net Cane Weight - Other Deduction, the quantity that is billed.
		Each percentage is rounded half-up to a whole Kg at the figure itself, so the chain always adds up.
		Every figure is recalculated here, whatever the client sent; the binding of a slip that is no longer a draft
		is kept as it was saved."""
		percent = flt(self.other_deduction_percent)
		if flt(self.gross_weight) < 0 or flt(self.tare_weight) < 0:
			frappe.throw(_("Weights cannot be negative"))
		if not 0 <= percent <= 100:
			frappe.throw(_("Other Deduction % must be between 0 and 100"))
		loaded, empty = round_kg(self.gross_weight), round_kg(self.tare_weight)
		if loaded and empty and loaded <= empty:
			frappe.throw(_("Loaded Vehicle Weight must be greater than Empty Vehicle Weight"))
		self.gross_weight, self.tare_weight = loaded, empty
		# the formula always applies: with the empty weight still 0 the figures simply follow the loaded weight
		self.cane_weight = loaded - empty if loaded else 0
		if self.docstatus == 0:
			self.binding_deduction_percent = self.get_binding_percent()
			self.mat_weight = percent_of_kg(self.cane_weight, self.binding_deduction_percent)
		else:
			# Submitted slips retain the percent and binding from the original draft, even if the
			# effective master is edited later.
			saved = self.get_doc_before_save()
			self.binding_deduction_percent = flt(saved.binding_deduction_percent if saved else self.binding_deduction_percent)
			if self.flags.edited_after_submit:
				# a weight corrected after submit (edit_after_submit.py): the binding follows the new cane weight,
				# at the percent the slip was submitted with
				self.mat_weight = percent_of_kg(self.cane_weight, self.binding_deduction_percent)
			else:
				self.mat_weight = round_kg(saved.mat_weight if saved else self.mat_weight)
		self.finish_weights()

	def finish_weights(self):
		"""Everything that follows from the Binding Material: the net weights."""
		if not 0 <= self.mat_weight <= self.cane_weight:
			frappe.throw(_("Binding Material Weight cannot be more than the Cane Weight"))
		self.net_after_binding = self.cane_weight - self.mat_weight
		self.other_deduction = percent_of_kg(self.net_after_binding, flt(self.other_deduction_percent))
		self.net_cane_weight = self.net_after_binding - self.other_deduction

	def get_binding_percent(self):
		"""Binding Deduction % of the Cane Rate Master that applies to this slip (set while the rates are fetched)."""
		if "binding_deduction_percent" not in self.flags:
			rates = get_rate_master_rates(slip_day(self.slip_date, self.slip_time, self.shift), self.delivery_type)
			self.flags.binding_deduction_percent = rates["binding_deduction_percent"] if rates else 0
		return flt(self.flags.binding_deduction_percent)

	# --- submit / cancel --------------------------------------------------------------
	def before_submit(self):
		# both weighings first: only a complete slip is dated
		if not flt(self.gross_weight):
			frappe.throw(_("Loaded Vehicle Weight is not taken yet"))
		if not flt(self.tare_weight):
			frappe.throw(_("Empty Vehicle Weight is not taken yet"))
		# the slip carries the date and time of its submit, and with them the shift and the rates of that day
		stamp_for_submit(self)
		self.shift = get_shift_for_time(self.slip_time)
		self.shift_day = slip_day(self.slip_date, self.slip_time, self.shift)
		self.fetch_rates()
		self.mat_weight = percent_of_kg(self.cane_weight, self.binding_deduction_percent)
		self.finish_weights()
		if flt(self.net_cane_weight) <= 0:
			frappe.throw(_("Net Weight must be greater than zero"))

	def on_cancel(self):
		billed = [self.get(f) for f in BILL_LINKS if self.get(f)]
		if billed:
			frappe.throw(_("Weighment Slip is already billed in {0}. Cancel the bill first.").format(", ".join(billed)))


@frappe.whitelist()
def duplicate_field_slip(field_slip_number, name=None):
	"""The Weighment Slip, not cancelled, that already carries this Field Slip Number. The form asks it before a
	weight is read, so a duplicate is refused before anything is taken or saved."""
	frappe.has_permission("Weighment Slip", "read", throw=True)
	return frappe.db.get_value(
		"Weighment Slip",
		{"field_slip_number": tidy(field_slip_number), "docstatus": ["<", 2], "name": ["!=", str(name or "")]},
		"name",
	)


@frappe.whitelist()
def get_tractor_contractor(tractor):
	"""The Tractor contractor that owns this Tractor Number, when exactly one enabled contractor does."""
	if not tractor:
		return None
	owners = frappe.db.sql(
		"""select distinct c.name from `tabContractor Master` c join `tabContractor Tractor` t
		on t.parent = c.name and t.parenttype = 'Contractor Master'
		where t.tractor_number = %s and c.contractor_type in ('Tractor Contractor', 'Tractor / Cutting Contractor') and c.disabled = 0""",
		tractor,
	)
	return owners[0][0] if len(owners) == 1 else None


@frappe.whitelist()
def get_contractor_tractors(contractor):
	"""A contractor's tractors as {value: Tractor Number record, label: the vehicle number}.

	Not frappe.db.get_list: a child doctype like Contractor Tractor has no permissions of its
	own, and get_list silently returns nothing for one unless parent_doctype is also passed.
	"""
	if not contractor:
		return []
	frappe.has_permission("Contractor Master", "read", throw=True)
	return frappe.db.sql(
		"""select t.tractor_number as value, ifnull(nullif(n.tractor_number, ''), t.tractor_number) as label
		from `tabContractor Tractor` t left join `tabTractor Number` n on n.name = t.tractor_number
		where t.parent = %s and t.parenttype = 'Contractor Master' order by t.idx""",
		str(contractor),
		as_dict=True,
	)


def get_village_route_rows(village):
	"""{route name: Village Route row} for a village."""
	if not village:
		return {}
	return {r.route: r for r in frappe.get_cached_doc("Village Master", village).routes}


def get_rate_master_rates(slip_date, delivery_type):
	"""Cane / Todani / Farak rate of `delivery_type` and the Binding Deduction % that apply on `slip_date`.

	Rates move during a season, so each rate row carries its own period. Of the rows for this
	Delivery Type, the one that wins is the row with the latest From Date that is not after
	`slip_date`, and whose To Date - if it has one - has not passed. So a row saying 3300 from
	1 October and another saying 3700 from 1 December give 3300 to a slip dated 15 November and
	3700 to one dated 15 December, and a rate entered today for a date still to come changes
	nothing until that date arrives.

	A row with no From Date starts with the master's own Effective From, which is what the rows
	entered before rates had periods fall back to. None when no master has a rate for that
	Delivery Type on that date.
	"""
	if not (slip_date and delivery_type):
		return None
	row = frappe.db.sql(
		"""select r.cane_rate, r.todani_rate, r.farak_rate, m.binding_deduction_percent
		from `tabCane Rate Master` m join `tabCane Rate Delivery Type` r
			on r.parent = m.name and r.parenttype = 'Cane Rate Master'
		where m.disabled = 0 and r.delivery_type = %(t)s
			and m.effective_from <= %(d)s and (m.effective_to is null or m.effective_to >= %(d)s)
			and ifnull(r.from_date, m.effective_from) <= %(d)s
			and (r.to_date is null or r.to_date >= %(d)s)
		order by ifnull(r.from_date, m.effective_from) desc, m.effective_from desc, m.creation desc, r.idx desc
		limit 1""",
		{"d": getdate(slip_date), "t": delivery_type},
		as_dict=True,
	)
	if not row:
		return None
	return {
		"cane_rate": flt(row[0].cane_rate),
		"todani_rate": flt(row[0].todani_rate),
		"farakt_rate": flt(row[0].farak_rate),
		"binding_deduction_percent": flt(row[0].binding_deduction_percent),
	}


@frappe.whitelist()
def get_cane_rates(slip_date=None, delivery_type=None):
	"""Rates and Binding Deduction % the slip uses as soon as the Delivery Type / date is chosen. {} when the master has no rate for them."""
	frappe.has_permission("Weighment Slip", "read", throw=True)
	return get_rate_master_rates(slip_date, delivery_type) or {}


@frappe.whitelist()
def get_village_routes(village):
	"""Routes of a village with their distance and rate, for the route picker on the slip."""
	frappe.has_permission("Village Master", "read", doc=village, throw=True)
	return [
		{"route": r.route, "distance_km": flt(r.distance_km), "transport_rate": flt(r.transport_rate)}
		for r in get_village_route_rows(village).values()
	]


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def route_query(doctype, txt, searchfield, start, page_len, filters):
	"""Link search for the slip's Route field: only the routes defined for the member's village.

	The village's own Village Route rows are the source, so a route that is not set up for the village
	can never be picked.
	"""
	filters = frappe.parse_json(filters) if isinstance(filters, str) else filters
	village = (filters or {}).get("village")
	if not village:
		return []
	txt = (txt or "").strip().lower()
	rows = [
		(r.route, _("{0} Km  |  Rs {1} per Ton").format(f"{flt(r.distance_km):g}", f"{flt(r.transport_rate):g}"))
		for r in get_village_route_rows(village).values()
		if not txt or txt in r.route.lower()
	]
	return rows[cint(start) : cint(start) + cint(page_len)]


def get_shift_for_time(slip_time):
	"""Name of the enabled Weighbridge Shift that contains `slip_time`, or None.

	A shift that crosses midnight (start later than end, e.g. 20:00-04:00) matches both late evening
	and early morning. The end time itself belongs to the next shift.
	"""
	if not slip_time:
		return None
	t = get_time(slip_time)
	for sh in frappe.get_all(
		"Weighbridge Shift",
		filters={"disabled": 0},
		fields=["name", "start_time", "end_time"],
		order_by="start_time",
	):
		start, end = get_time(sh.start_time), get_time(sh.end_time)
		if (start <= t < end) if start < end else (t >= start or t < end):
			return sh.name
	return None


@frappe.whitelist()
def get_shift(slip_time=None):
	"""Shift for the time typed on the slip, so the form can fill it as soon as the time changes."""
	frappe.has_permission("Weighment Slip", "read", throw=True)
	return get_shift_for_time(slip_time)
