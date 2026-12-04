# Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
# For license information, please see license.txt

"""Shared logic for Farmer / Tractor / Todani / Agent bills built from weighment slips."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cstr, flt, formatdate, getdate

from vyavantra_weighbridge.report_utils import shift_day_between

BILL_DOCTYPES = ("Farmer Bill", "Tractor Contractor Bill", "Todani Contractor Bill", "Agent Bill")


def same_doc(a, b):
	"""Whether two document names are the same one.

	The bills are named by autoincrement, so their own name is an integer, while a Link
	column pointing at them holds the very same name as text. Compared directly, 2 and "2"
	are not equal, which would quietly leave slips flagged to a bill that no longer holds
	them. Comparing as text keeps the two sides on the same footing.
	"""
	return bool(a) and bool(b) and cstr(a) == cstr(b)


def contractor_group_on(contractor, day):
	"""The Contractor Group `contractor` belonged to on `day`, or None.

	The group history on the Contractor Master is a list of "from this date, this group" rows; the
	latest one that has started wins. A row with no group takes the contractor out of every group.
	"""
	if not (contractor and day):
		return None
	row = frappe.db.sql(
		"""select contractor_group from `tabContractor Group Member`
		where parenttype = 'Contractor Master' and parent = %s and from_date <= %s
		order by from_date desc, idx desc limit 1""",
		(cstr(contractor), getdate(day)),
	)
	return (row[0][0] or None) if row else None


def group_rate_on(group, day):
	"""Per-ton rate of a Contractor Group on `day` from the Cane Rate Master, or None when none is set.

	Same rule as the delivery type rates: of the rows covering the day, the one with the latest From Date.
	"""
	row = frappe.db.sql(
		"""select r.rate from `tabCane Rate Master` m join `tabCane Rate Group Rate` r
			on r.parent = m.name and r.parenttype = 'Cane Rate Master'
		where m.disabled = 0 and r.contractor_group = %(g)s
			and m.effective_from <= %(d)s and (m.effective_to is null or m.effective_to >= %(d)s)
			and r.from_date <= %(d)s and (r.to_date is null or r.to_date >= %(d)s)
		order by r.from_date desc, m.effective_from desc, m.creation desc, r.idx desc limit 1""",
		{"g": group, "d": getdate(day)},
	)
	return flt(row[0][0]) if row else None


def group_rate_for(contractor, day):
	"""(group, rate) a contractor's slip of `day` is billed at; (None, None) for a contractor in no group.

	A group without a rate for that day stops the bill: guessing a rate would put a wrong amount on a cheque.
	"""
	group = contractor_group_on(contractor, day)
	if not group:
		return None, None
	rate = group_rate_on(group, day)
	if rate is None:
		frappe.throw(
			_("Contractor Group {0} has no rate for {1}. Add it under Group Rates in the Cane Rate Master.").format(
				frappe.bold(group), frappe.bold(formatdate(day))
			),
			title=_("Group Rate Missing"),
		)
	return group, rate


class SlipBill(Document):
	# --- configuration, overridden by each bill doctype -------------------------------
	party_field = None  # field on the bill holding the party
	slip_party_field = None  # field on the weighment slip holding the same party
	flag_field = None  # field on the weighment slip that links back to this bill
	slip_rate_field = None  # weighment slip field holding the per-ton rate
	party_doctype = None
	balance_deductions = ()  # (bill field, party balance field) pairs reduced on submit
	party_name_field = None  # party master field holding the party's name
	supplier_group = None  # Supplier Group of the Suppliers made for this bill's parties

	# --- lifecycle --------------------------------------------------------------------
	def validate(self):
		if self.from_date and self.to_date and self.from_date > self.to_date:
			frappe.throw(_("From Date cannot be after To Date"))
		self.validate_party()
		self.check_period_free()
		self.check_slips_free()
		self.calculate()
		if self.docstatus == 0:
			self.paid_amount = 0
		self.set_payment_status()

	def validate_party(self):
		pass

	def check_period_free(self):
		"""One saved (unpaid) bill per party and period. A party whose bill for 1 to 10 December is still saved
		is not billed for those dates again - the saved bill is submitted or deleted first. A bill for other
		dates, say 11 to 13 December, is a different period and is fine."""
		if self.docstatus != 0 or not (self.get(self.party_field) and self.from_date and self.to_date):
			return
		other = frappe.db.get_value(
			self.doctype,
			{self.party_field: self.get(self.party_field), "from_date": self.from_date, "to_date": self.to_date,
			 "docstatus": 0, "name": ["!=", cstr(self.name)]},
			"name",
		)
		if other:
			frappe.throw(
				_("{0} {1} is already saved for the same party and period. Submit or delete it first.").format(
					_(self.doctype), frappe.bold(other)),
				title=_("Bill Already Saved"),
			)

	def check_slips_free(self, lock=False):
		"""No slip may be in two bills. fetch_slips already leaves out slips that another bill has, but a list
		that was fetched before that bill was saved - a slow server, two users on the same party - still holds
		them. So the slips are checked when the bill is saved and again when it is submitted; on submit they are
		locked first so that two bills submitted together cannot both pass."""
		slips = [row.slip for row in self.slips if row.slip]
		if not slips:
			return
		if lock:
			frappe.db.sql("select name from `tabWeighment Slip` where name in %s for update", [tuple(slips)])
		child = self.meta.get_field("slips").options
		taken = frappe.db.sql(
			f"""select c.slip, c.parent from `tab{child}` c inner join `tab{self.doctype}` b on b.name = c.parent
			where c.parenttype = %(bill)s and c.slip in %(slips)s and b.docstatus < 2 and b.name != %(current)s""",
			{"bill": self.doctype, "slips": tuple(slips), "current": cstr(self.name)},
		)
		if taken:
			slip, bill = taken[0]
			frappe.throw(
				_("Weighment Slip {0} is already in {1} {2}").format(
					frappe.bold(slip), _(self.doctype), frappe.bold(bill)),
				title=_("Slip Already Billed"),
			)

	def before_submit(self):
		self.check_slips_free(lock=True)
		if not self.slips:
			frappe.throw(_("No weighment slips to bill. Check the dates and the party - there may be nothing unbilled in that period."))
		self.check_balances()
		if flt(self.net_payable) < 0:
			frappe.throw(_("Net Payable cannot be negative. Reduce the deductions."))
		for row in self.slips:
			slip = frappe.db.get_value(
				"Weighment Slip", row.slip, ["docstatus", self.flag_field, self.slip_party_field], as_dict=True
			)
			if not slip or slip.docstatus != 1:
				frappe.throw(_("Row {0}: Weighment Slip {1} is not submitted").format(row.idx, row.slip))
			if slip.get(self.flag_field) and not same_doc(slip.get(self.flag_field), self.name):
				frappe.throw(
					_("Row {0}: Weighment Slip {1} is already billed in {2}").format(
						row.idx, row.slip, slip.get(self.flag_field)
					)
				)
			if cstr(slip.get(self.slip_party_field)) != cstr(self.get(self.party_field)):
				frappe.throw(_("Row {0}: Weighment Slip {1} belongs to another party").format(row.idx, row.slip))

	def on_submit(self):
		for row in self.slips:
			frappe.db.set_value("Weighment Slip", row.slip, self.flag_field, cstr(self.name), update_modified=False)
		self.adjust_balances(-1)

	def on_cancel(self):
		if flt(self.paid_amount):
			frappe.throw(_("Cancel the payments made against this bill first"))
		for row in self.slips:
			if same_doc(frappe.db.get_value("Weighment Slip", row.slip, self.flag_field), self.name):
				frappe.db.set_value("Weighment Slip", row.slip, self.flag_field, None, update_modified=False)
		self.adjust_balances(1)

	# --- calculation ------------------------------------------------------------------
	def calculate(self):
		total_qty = total_amount = total_farakt = 0.0
		for row in self.slips:
			row.quantity = flt(row.net_weight) / 1000
			self.set_row_rate(row)
			row.amount = flt(row.quantity * flt(row.rate), 2)
			row.farakt_amount = flt(row.quantity * flt(row.farakt_rate), 2)
			total_qty += row.quantity
			total_amount += row.amount
			total_farakt += row.farakt_amount
		self.total_quantity = flt(total_qty, 3)
		self.total_amount = flt(total_amount, 2)
		if self.meta.has_field("farakt_amount"):
			self.farakt_amount = flt(total_farakt, 2)
		self.compute_net()
		self.outstanding_amount = flt(flt(self.net_payable) - flt(self.paid_amount), 2)

	def set_row_rate(self, row):
		pass

	def compute_net(self):
		raise NotImplementedError

	def set_payment_status(self):
		if self.docstatus == 0 or not flt(self.paid_amount):
			self.payment_status = "Unpaid"
		elif flt(self.outstanding_amount) <= 0:
			self.payment_status = "Paid"
		else:
			self.payment_status = "Partly Paid"

	# --- slips ------------------------------------------------------------------------
	def available_slip_names(self):
		"""Submitted slips of this party in the period that nothing else has taken.

		A slip is taken either by a submitted bill - which stamps the flag field on it - or by
		another bill that is only saved, whose rows hold it without any flag. Both have to be
		excluded, otherwise a farmer billed for 2 of his 5 slips would have those 2 pulled into
		the next bill as well.
		"""
		child = self.meta.get_field("slips").options
		return frappe.db.sql_list(
			"""
			select ws.name from `tabWeighment Slip` ws
			where ws.docstatus = 1
			  and ws.`{slip_party}` = %(party)s
			  and {shift_day}
			  and ifnull(ws.`{flag}`, '') = ''
			  and not exists (
				select 1 from `tab{child}` c
				inner join `tab{bill}` b on b.name = c.parent
				where c.parenttype = %(bill)s and c.slip = ws.name
				  and b.docstatus < 2 and b.name != %(current)s
			  )
			order by ws.slip_date, ws.serial_no, ws.name
			""".format(slip_party=self.slip_party_field, flag=self.flag_field,
					   child=child, bill=self.doctype, shift_day=shift_day_between("ws")),
			{"party": cstr(self.get(self.party_field)), "from_date": self.from_date, "to_date": self.to_date,
			 "bill": self.doctype, "current": self.name or ""},
		)

	@frappe.whitelist()
	def fetch_slips(self):
		party = self.get(self.party_field)
		if not (party and self.from_date and self.to_date):
			frappe.throw(_("Select the party, From Date and To Date first"))
		slips = frappe.get_all(
			"Weighment Slip",
			filters={"name": ["in", self.available_slip_names() or [""]]},
			fields=["name", "slip_date", "vehicle_no", "village", "net_cane_weight", "cane_rate",
					"transport_rate", "todani_rate", "farakt_rate"],
			order_by="slip_date, serial_no, name",
		)
		self.set("slips", [])
		for s in slips:
			self.append("slips", {
				"slip": s.name, "slip_date": s.slip_date, "vehicle": s.vehicle_no, "village": s.village,
				"net_weight": s.net_cane_weight, "rate": self.slip_rate(s),
				"farakt_rate": s.farakt_rate if self.meta.has_field("farakt_amount") else 0,
			})
		self.calculate()
		if not slips:
			frappe.msgprint(_("No unbilled, submitted weighment slips found for the selected period."))
		return len(slips)

	def slip_rate(self, slip):
		return flt(slip.get(self.slip_rate_field))

	# --- advance / deposit balances ---------------------------------------------------
	def check_balances(self):
		if not self.balance_deductions:
			return
		party = self.get(self.party_field)
		for bill_field, bal_field in self.balance_deductions:
			ded = flt(self.get(bill_field))
			if ded < 0:
				frappe.throw(_("{0} cannot be negative").format(self.meta.get_label(bill_field)))
			bal = flt(frappe.db.get_value(self.party_doctype, party, bal_field))
			if ded > bal:
				frappe.throw(
					_("{0} of {1} exceeds the available balance of {2}").format(
						self.meta.get_label(bill_field), ded, bal
					)
				)

	def adjust_balances(self, sign):
		party = self.get(self.party_field)
		for bill_field, bal_field in self.balance_deductions:
			ded = flt(self.get(bill_field))
			if ded:
				frappe.db.sql(
					f"update `tab{self.party_doctype}` set `{bal_field}` = `{bal_field}` + %s where name = %s",
					(sign * ded, party),
				)

	# --- payment through the workflow: Unpaid (saved) -> Pay -> Paid (submitted) ----------------
	def before_insert(self):
		if not self.meta.has_field("paid_from"):
			return
		for field, value in get_payment_defaults(self.doctype).items():
			if value and not self.get(field):
				self.set(field, value)

	def payment_amount(self):
		return flt(self.net_payable, 2)

	def validate_payment_details(self):
		"""Everything Pay needs is chosen on the bill itself: company, the two accounts and the bank reference."""
		labels = [self.meta.get_label(f) for f in ("company", "paid_from", "paid_to", "reference_no", "reference_date")
		          if not self.get(f)]
		if labels:
			frappe.throw(_("Fill these before Pay: {0}").format(", ".join(labels)))
		if self.payment_amount() <= 0:
			frappe.throw(_("There is nothing to pay on this bill"))
		for field, party_types in (("paid_from", ()), ("paid_to", ("Receivable", "Payable"))):
			account = frappe.db.get_value("Account", self.get(field), ["company", "is_group", "account_type"], as_dict=True)
			label = self.meta.get_label(field)
			if account.company != self.company:
				frappe.throw(_("{0}: account {1} does not belong to {2}").format(label, self.get(field), self.company))
			if account.is_group:
				frappe.throw(_("{0}: {1} is a group account; choose a ledger account").format(label, self.get(field)))
			if account.account_type in party_types:
				frappe.throw(_("{0}: {1} is a party account; choose the expense account the bill is booked to").format(
					label, self.get(field)))

	def book_payment(self):
		"""Book the purchase against the party and pay it from the bank, both on the Reference Date.

		ERPNext only lets a party sit on a Payable account, so the bank cannot pay the expense account directly:
		a Journal Entry books Paid To -> party payable, and the Payment Entry pays that payable from Paid From.
		"""
		from erpnext.accounts.party import get_party_account

		amount = self.payment_amount()
		party = self.get(self.party_field)
		supplier = get_or_create_supplier(self.party_doctype, party, self.party_name_field, self.supplier_group)
		payable = get_party_account("Supplier", supplier, self.company)
		cost_center = frappe.get_cached_value("Company", self.company, "cost_center")
		remarks = _("{0} {1} ({2} to {3}), {4} - {5}").format(
			_(self.doctype), self.name, self.from_date, self.to_date, party,
			frappe.db.get_value(self.party_doctype, party, self.party_name_field),
		)

		purchase = frappe.new_doc("Journal Entry")
		purchase.update({
			"voucher_type": "Journal Entry", "company": self.company, "posting_date": self.reference_date,
			"user_remark": remarks,
		})
		purchase.append("accounts", {
			"account": self.paid_to, "cost_center": cost_center, "debit_in_account_currency": amount,
		})
		purchase.append("accounts", {
			"account": payable, "party_type": "Supplier", "party": supplier, "credit_in_account_currency": amount,
		})

		entry = frappe.new_doc("Payment Entry")
		entry.update({
			"payment_type": "Pay", "company": self.company, "posting_date": self.reference_date,
			"party_type": "Supplier", "party": supplier,
			"paid_from": self.paid_from, "paid_to": payable,
			"paid_amount": amount, "received_amount": amount,
			"source_exchange_rate": 1, "target_exchange_rate": 1,
			"reference_no": self.reference_no, "reference_date": self.reference_date,
			"cost_center": cost_center, "custom_remarks": 1, "remarks": remarks,
		})
		# carry the mode through to the accounting, so the bank reconciliation and the
		# payment reports show how the money went out, not just that it did
		if self.meta.has_field("mode_of_payment") and self.get("mode_of_payment"):
			entry.mode_of_payment = self.mode_of_payment
		# whoever may Pay the bill books its payment, with or without a role on the accounting documents
		for doc in (purchase, entry):
			doc.flags.ignore_permissions = True
		purchase.insert()
		purchase.submit()
		entry.append("references", {
			"reference_doctype": "Journal Entry", "reference_name": purchase.name, "allocated_amount": amount,
		})
		entry.insert()
		entry.submit()
		self.db_set({"journal_entry": purchase.name, "payment_entry": entry.name, "paid_amount": amount,
		             "outstanding_amount": 0, "payment_status": "Paid"})

	def cancel_payment(self):
		# the payment goes first: it is allocated against the purchase entry
		for doctype, field in (("Payment Entry", "payment_entry"), ("Journal Entry", "journal_entry")):
			name = self.get(field)
			if name and frappe.db.get_value(doctype, name, "docstatus") == 1:
				doc = frappe.get_doc(doctype, name)
				# both are cancelled from their own bill, which is the document linked to them
				doc.flags.ignore_links = True
				doc.flags.ignore_permissions = True
				doc.cancel()
		self.db_set({"paid_amount": 0, "outstanding_amount": flt(self.net_payable, 2), "payment_status": "Unpaid"})

	# --- payments ---------------------------------------------------------------------
	def apply_payment(self, amount):
		"""Called by Weighbridge Payment on submit (+) / cancel (-)."""
		paid = flt(flt(self.paid_amount) + flt(amount), 2)
		outstanding = flt(flt(self.net_payable) - paid, 2)
		if paid < 0 or outstanding < 0:
			frappe.throw(_("Payment would exceed the net payable amount of {0}").format(self.name))
		status = "Paid" if outstanding <= 0 else ("Partly Paid" if paid else "Unpaid")
		self.db_set({"paid_amount": paid, "outstanding_amount": outstanding, "payment_status": status})


@frappe.whitelist()
def get_payment_defaults(doctype):
	"""What a new bill starts with, from Weighbridge Settings. Each can be changed on the bill before Pay."""
	settings = frappe.get_cached_doc("Weighbridge Settings")
	return {
		"company": settings.company,
		"paid_from": settings.bank_account,
		"paid_to": settings.cane_purchase_account if doctype == "Farmer Bill" else None,
	}


def get_or_create_supplier(party_doctype, party, name_field, supplier_group):
	"""The Supplier a party's payments are booked against; made from the party master the first time."""
	master = frappe.db.get_value(party_doctype, party, ["supplier", name_field], as_dict=True)
	if not master:
		frappe.throw(_("{0} {1} does not exist").format(_(party_doctype), party))
	if master.supplier:
		return master.supplier

	if not frappe.db.exists("Supplier Group", supplier_group):
		root = frappe.db.get_value("Supplier Group", {"is_group": 1, "parent_supplier_group": ["in", ["", None]]})
		frappe.get_doc({
			"doctype": "Supplier Group", "supplier_group_name": supplier_group, "parent_supplier_group": root,
		}).insert(ignore_permissions=True)

	# Suppliers are named by their name: a second party of the same name carries its own number
	supplier_name = (master.get(name_field) or "").strip() or str(party)
	if frappe.db.exists("Supplier", supplier_name) or frappe.db.exists("Supplier", {"supplier_name": supplier_name}):
		supplier_name = f"{supplier_name} - {party}"
	supplier = frappe.get_doc({
		"doctype": "Supplier", "supplier_name": supplier_name, "supplier_group": supplier_group,
		"supplier_type": "Individual",
	}).insert(ignore_permissions=True)
	frappe.db.set_value(party_doctype, party, "supplier", supplier.name, update_modified=False)
	return supplier.name


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def parties_with_unbilled_slips(doctype, txt, searchfield, start, page_len, filters):
	"""Link query for the party field on a bill: only parties there is something to bill.

	A party is offered while it still has a submitted weighment slip in the chosen period that
	nothing has taken - taken meaning either flagged by a submitted bill, or sitting in the rows
	of a bill that is merely saved. So a party billed for only some of his slips keeps appearing
	until the rest are billed too, and drops out only once nothing of his is left in the period.
	The bill being edited is ignored, otherwise its own party would disappear from its own field.

	filters: bill_doctype, from_date, to_date, current (the bill's name, may be empty),
	         plus any plain equals/in filters for the party master (contractor_type ...).
	"""
	from frappe.model.base_document import get_controller

	filters = frappe.parse_json(filters) if isinstance(filters, str) else (filters or {})
	bill_doctype = filters.pop("bill_doctype", None)
	from_date = filters.pop("from_date", None)
	to_date = filters.pop("to_date", None)
	current = filters.pop("current", None) or ""
	if not (bill_doctype and from_date and to_date):
		return []

	ctrl = get_controller(bill_doctype)
	slip_party = ctrl.slip_party_field
	flag = ctrl.flag_field
	party_field = ctrl.party_field
	# Todani and Agent bills do not declare party_name_field, so fall back to the master's own
	# title field - without a second column the dropdown would show bare ids like "223".
	child = frappe.get_meta(bill_doctype).get_field("slips").options
	name_field = ctrl.party_name_field or frappe.get_meta(doctype).title_field
	if name_field and not frappe.get_meta(doctype).get_field(name_field):
		name_field = None
	if not (slip_party and flag and party_field):
		return []

	frappe.has_permission(doctype, throw=True)

	conditions = ["p.disabled = 0"] if frappe.get_meta(doctype).get_field("disabled") else []
	values = {"from_date": from_date, "to_date": to_date, "txt": "%%%s%%" % (txt or ""),
			  "current": current, "bill": bill_doctype}

	# the remaining filters are the plain ones the form passes (contractor_type, ...)
	for i, (field, value) in enumerate(filters.items()):
		if not frappe.get_meta(doctype).get_field(field):
			continue
		key = "f%d" % i
		if isinstance(value, (list, tuple)) and len(value) == 2 and str(value[0]).lower() == "in":
			members = list(value[1])
			keys = []
			for j, m in enumerate(members):
				values["%s_%d" % (key, j)] = m
				keys.append("%%(%s_%d)s" % (key, j))
			conditions.append("p.`%s` in (%s)" % (field, ", ".join(keys)))
		else:
			values[key] = value
			conditions.append("p.`%s` = %%(%s)s" % (field, key))

	name_select = ", p.`%s`" % name_field if name_field else ""
	search = "(p.name like %(txt)s" + (" or p.`%s` like %%(txt)s" % name_field if name_field else "") + ")"

	return frappe.db.sql(
		"""
		select p.name{name_select}
		from `tab{party_doctype}` p
		where {conditions}
		  and {search}
		  and exists (
			select 1 from `tabWeighment Slip` ws
			where ws.docstatus = 1
			  and ws.`{slip_party}` = p.name
			  and {shift_day}
			  and ifnull(ws.`{flag}`, '') = ''
			  and not exists (
				select 1 from `tab{child}` c
				inner join `tab{bill_doctype}` b on b.name = c.parent
				where c.parenttype = %(bill)s and c.slip = ws.name
				  and b.docstatus < 2 and b.name != %(current)s
			  )
		  )
		order by p.name
		limit %(start)s, %(page_len)s
		""".format(
			name_select=name_select, party_doctype=doctype, conditions=" and ".join(conditions) or "1 = 1",
			search=search, slip_party=slip_party, flag=flag, bill_doctype=bill_doctype, child=child,
			shift_day=shift_day_between("ws"),
		),
		dict(values, start=start, page_len=page_len),
	)
