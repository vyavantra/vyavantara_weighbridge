# Copyright (c) 2026, Vyavantra Tech Solution PVT. LTD and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class VehicleType(Document):
	"""Kind of vehicle (tractor, trolley ...), chosen on the Tractor Number; the office adds and removes the types."""
