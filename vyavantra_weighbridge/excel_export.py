"""Excel (.xlsx) download of the tonnage reports, laid out like their print formats so the
mill can keep editing it in Excel: company heading, date line, bordered table, bold total row.
Numbers are written as numbers (not text), so formulas and sorting work."""

import json
from io import BytesIO

import frappe
from frappe.desk.query_report import run
from frappe.utils import cstr, flt, formatdate, getdate
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

COMPANY = "राजदत्त ॲग्रो इंडस्ट्री"
FONT = "Mangal"  # the Devanagari font Excel 2007 and later ship with
T3, T2 = "0.000", "0.00"
LABEL = "label"  # serial-number column / merged label cell

# per report: heading line, whether the season line is shown, label cells merged on total and
# summary rows, and the columns as (header, row key, number format, width)
SPECS = {
	"Tractor Contractor Tonnage Bill": {
		"title": "दिनांक {from} ते {to} मध्ये ऊस वाहतूक केलेल्या तोडणी वाहतूकदारांचे टनेज बिल",
		"season": True, "merge": 3,
		"cols": [
			("अ.नं.", "sr", None, 6), ("वाहतूकदाराचे नाव", "name", None, 30), ("वाहन नं.", "vehicle_no", None, 24),
			("एकूण टनेज", "tonnage", T3, 12), ("डिझेल लिटर", "diesel_ltr", T3, 12),
			("एकूण वाहतूक रक्कम", "total_amount", T2, 16), ("वजा होणारी 10% डिपॉझिट रक्कम", "deposit", T2, 16),
			("डिपॉझिट वजा जाता शिल्लक रक्कम", "after_deposit", T2, 16),
			("दिलेले डिझेल होणारी रक्कम प्रती ली 100 रु", "diesel_amount", T2, 16),
			("डिपॉझिट आणि डिझेल यांची होणारी एकूण वजावट रक्कम", "deposit_diesel", T2, 18),
			("दिलेले डिझेल होणारी रक्कम कपात वजा शिल्लक", "after_all", T2, 18), ("निव्वळ देय रक्कम", "final", T2, 16),
		],
	},
	"Cane Supplier Tonnage Report": {
		"title": "दिनांक {from} ते {to} पर्यंत आलेल्या ऊसाचे बिल समरी", "season": False, "merge": 0,
		"cols": [
			("अ.नं.", "sr", None, 6), ("कोड", "code", None, 10), ("शेतकरी नाव", "farmer_name", None, 34),
			("बिल न", "bill_no", None, 14), ("गाव", "village", None, 22),
			("आज\nToday", "today", T3, 12), ("आज अखेर\nTodate", "tonnage", T3, 14), ("एकूण रक्कम", "amount", T2, 16),
		],
	},
	"Transport Contractor Tonnage Report": {
		"title": "दिनांक {from} ते {to} मध्ये ऊस वाहतूक केलेल्या वाहतूकदारांची टनेज यादी", "season": False, "merge": 0,
		"cols": [
			("अ.नं.", "sr", None, 6), ("वाहतूकदाराचे नाव", "contractor_name", None, 36),
			("वाहन नं.", "vehicle_no", None, 40), ("एकूण टनेज", "tonnage", T3, 14),
		],
	},
}


@frappe.whitelist()
def download(report_name, filters=None):
	spec = SPECS.get(report_name)
	if not spec:
		frappe.throw("No Excel layout for this report")
	filters = frappe.parse_json(filters) if filters else {}
	rows = run(report_name, filters=filters).get("result") or []
	if not rows:
		frappe.throw("Nothing to export. Run the report first.")

	ws = Workbook().active
	ws.title = report_name[:31]
	n = len(spec["cols"])
	thin = Side(style="thin")
	box = Border(left=thin, right=thin, top=thin, bottom=thin)
	rowno = 1

	def line(text, size, bold=True):
		nonlocal rowno
		ws.merge_cells(start_row=rowno, start_column=1, end_row=rowno, end_column=n)
		c = ws.cell(rowno, 1, text)
		c.font = Font(name=FONT, size=size, bold=bold)
		c.alignment = Alignment(horizontal="center", vertical="center")
		rowno += 1

	line(COMPANY, 16)
	if spec["season"] and filters.get("from_date"):
		y = getdate(filters["from_date"])
		start = y.year if y.month >= 4 else y.year - 1
		line(f"हंगाम {start}-{str(start + 1)[2:]}", 12)
	dates = {"from": formatdate(filters.get("from_date"), "dd/mm/yyyy"), "to": formatdate(filters.get("to_date"), "dd/mm/yyyy")}
	line(spec["title"].replace("{from}", dates["from"]).replace("{to}", dates["to"]), 12)
	rowno += 1

	for i, (head, _k, _f, width) in enumerate(spec["cols"], 1):
		c = ws.cell(rowno, i, head)
		c.font = Font(name=FONT, size=10, bold=True)
		c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
		c.border = box
		c.fill = PatternFill("solid", fgColor="F2F2F2")
		ws.column_dimensions[get_column_letter(i)].width = width
	ws.row_dimensions[rowno].height = 62 if n > 8 else (34 if any("\n" in c[0] for c in spec["cols"]) else 20)
	ws.freeze_panes = ws.cell(rowno + 1, 1)
	rowno += 1

	serial = 0
	merge = spec["merge"]
	for r in rows:
		kind = r.get("row_type")
		if kind == "summary":  # section title inside the sheet: "एकूण सारांश (…)"
			rowno += 1
			line(cstr(r.get("name")), 12)
			continue
		if kind == "summary_head":  # the column headings again, above the periods
			for i, (head, _k, _f, _w) in enumerate(spec["cols"], 1):
				c = ws.cell(rowno, i, "कालावधी" if i == 1 else (None if i <= merge else head))
				c.font = Font(name=FONT, size=10, bold=True)
				c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
				c.border = box
				c.fill = PatternFill("solid", fgColor="F2F2F2")
			ws.merge_cells(start_row=rowno, start_column=1, end_row=rowno, end_column=merge)
			ws.row_dimensions[rowno].height = 62
			rowno += 1
			continue
		label_row = kind in ("total", "summary_row")
		if not label_row:
			serial += 1
		for i, (_h, key, fmt, _w) in enumerate(spec["cols"], 1):
			if label_row and merge and i <= merge:
				v = cstr(r.get("name")).strip() if i == 1 else None
			elif key == "sr":
				v = None if label_row else serial
			else:
				v = r.get(key)
				v = flt(v) if fmt and v not in (None, "") else (cstr(v).strip() if v is not None else v)
			c = ws.cell(rowno, i, v)
			c.font = Font(name=FONT, size=10, bold=kind in ("total", "summary_row", "contractor") and bool(fmt or label_row))
			c.border = box
			if fmt:
				c.number_format = fmt
				c.alignment = Alignment(horizontal="right", vertical="center")
			else:
				c.alignment = Alignment(vertical="center", wrap_text=True)
		if label_row and merge:
			ws.merge_cells(start_row=rowno, start_column=1, end_row=rowno, end_column=merge)
		rowno += 1

	ws.page_setup.orientation = "landscape"
	ws.page_setup.fitToWidth = 1
	ws.page_setup.fitToHeight = 0
	ws.sheet_properties.pageSetUpPr.fitToPage = True

	buf = BytesIO()
	ws.parent.save(buf)
	frappe.response["filename"] = f"{report_name} {filters.get('from_date', '')} to {filters.get('to_date', '')}.xlsx"
	frappe.response["filecontent"] = buf.getvalue()
	frappe.response["type"] = "binary"
