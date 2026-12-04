# Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class ContractorGroup(Document):
	"""A set of contractors billed together, e.g. one man with ten tractors. Its per-ton rate lives in the Cane Rate Master."""
