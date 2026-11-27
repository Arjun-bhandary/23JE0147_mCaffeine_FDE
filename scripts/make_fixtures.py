"""Generate our own test POs into tests/fixtures/. The brief asks us to test with POs we make ourselves.

    .venv/bin/python scripts/make_fixtures.py

Each PDF covers some of the brief's "messiness"; tests/test_extract.py holds the expected values.
fpdf2 is a dev-only dependency. Its built-in fonts are Latin-1 only, so these use "Rs." rather than ₹
(samples 1 to 3 cover ₹). The creation date is fixed so the files come out the same on every run.

Like samples 1-3, the header has two columns side by side, which extract_text() merges onto one line.
"""
from datetime import datetime, timezone
from pathlib import Path

from fpdf import FPDF

OUT = Path(__file__).resolve().parent.parent / "tests" / "fixtures"
FIXED_DATE = datetime(2026, 11, 27, tzinfo=timezone.utc)

# Column positions in mm: left edges for text, right edges for numbers (numbers are right-aligned).
SKU_X, DESC_X, QTY_RIGHT, RATE_RIGHT, AMOUNT_RIGHT = 15, 40, 128, 158, 195
SERIAL_X = 15  # when there is a "Sr." column, the SKU moves right
ROW_HEIGHT, WRAP_HEIGHT = 8, 5

FIXTURES = {
    # 'Order No.', a bare 'Date' with 15/11/2026, 'Rs.' amounts without decimals, a description that
    # wraps onto a second line, and a 'Total Amount' footer.
    "fixture_1_order_no.pdf": {
        "header": [("Order No. : SUP-4471", "Date : 15/11/2026"),
                   ("Supplier : Shree Packaging Works", "Payment : 30 days"),
                   ("Plot 7, MIDC Chakan, Pune 410501", "")],
        "columns": ("Item", "Description", "Qty", "Rate", "Amount"),
        "rows": [
            (None, "BT-100", ["Amber Glass Bottle 100ml"], "1,000", "Rs. 45", "Rs. 45000"),
            (None, "CP-220", ["Flip Top Cap 24mm Black"], "1,000", "Rs. 8", "Rs. 8000"),
            (None, "LB-310", ["Front Label Coffee Range Gloss", "Finish 80x60mm"], "5,000", "Rs. 14.30", "Rs. 71500"),
        ],
        "footer": [("Total Amount :", "Rs. 124500")],
    },
    # 'Purchase Order No.' with no colon, 'Order Date' 05.11.2026 (5 November, not 11 May), amounts
    # like '124,500' with no currency and no decimals, and one line-maths error: the quantity of the
    # second line is 30 where it should be 300, while its amount (28,500) and the total are right.
    "fixture_2_purchase_order_no.pdf": {
        "header": [("Purchase Order No. PO/2026/118", "Order Date : 05.11.2026"),
                   ("Vendor : Green Leaf Naturals", "Delivery : Baddi Plant"),
                   ("14 Industrial Estate, Baddi 173205", "")],
        "columns": ("SKU", "Description", "Qty", "Unit Price", "Amount"),
        "rows": [
            (None, "MC-001", ["Body Wash 200ml"], "500", "120", "60,000"),
            (None, "MC-014", ["Coffee Face Scrub 100g"], "30", "95", "28,500"),
            (None, "HY-203", ["Sunscreen SPF50 50ml"], "200", "180", "36,000"),
        ],
        "footer": [("Grand Total :", "124,500")],
    },
    # 'PO No.', a services PO with no line items at all, and a bare 'Total' footer.
    "fixture_3_no_lines.pdf": {
        "header": [("PO No. : PO-2026-200", "Date : 15-11-2026"),
                   ("Vendor : Bright Print Studio", "Payment : 15 days"),
                   ("", "")],
        "body": ["Design and artwork for the HYPHEN festive gift boxes,",
                 "as agreed in the brief of 02-11-2026."],
        "footer": [("Total :", "Rs. 85,000.00")],
    },
    # 'P.O. No.', 'Vendor Name', a 'Sr.' column, '5 Nov 2026', 'Rs.' stuck to the number, and
    # descriptions ending in 'Pack of 6' (a number that belongs to the description, not the quantity).
    "fixture_4_serial_column.pdf": {
        "header": [("P.O. No. : HY/26/0042", "Date : 5 Nov 2026"),
                   ("Vendor Name : Crystal Containers Pvt Ltd", "Payment : 45 days"),
                   ("", "")],
        "columns": ("Sr.", "Item Code", "Description", "Qty", "Rate", "Amount"),
        "rows": [
            ("1", "BT-050", ["Glass Jar 50g Pack of 6"], "200", "Rs.540", "Rs.1,08,000"),
            ("2", "LD-050", ["Metal Lid 50g Gold Pack of 6"], "200", "Rs.90", "Rs.18,000"),
        ],
        "footer": [("Grand Total :", "Rs.1,26,000")],
    },
    # Not a PO at all: a CV, a normal digital PDF with perfectly readable text. It has "Date of birth" and
    # "Total experience", so it even passes the 2-anchor-word test, but no PO field can be found in it.
    "fixture_5_not_a_po.pdf": {
        "title": "CURRICULUM VITAE - PRIYA NAIR",
        "body": ["Packaging engineer, Pune. priya.nair@example.com",
                 "Date of birth: 14 March 1994",
                 "Total experience: 7 years",
                 "2021 - now: Senior packaging engineer, a personal care brand.",
                 "Led the move to recycled PET bottles across three product lines.",
                 "2017 - 2021: Packaging engineer, a contract manufacturer.",
                 "Education: B.Tech in Polymer Engineering, 2016.",
                 "Skills: material testing, supplier audits, label artwork review."],
        "signature": False,
    },
}


def put(pdf: FPDF, x: float, y: float, text: str, right: bool = False, bold: bool = False) -> None:
    """Write text with its left edge at x, or its right edge at x when right=True."""
    if not text:
        return
    pdf.set_font("Helvetica", "B" if bold else "", 10)
    pdf.set_xy(x - pdf.get_string_width(text) if right else x, y)
    pdf.cell(text=text)


def build(spec: dict) -> FPDF:
    pdf = FPDF(format="A4")
    pdf.set_creation_date(FIXED_DATE)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 14)
    pdf.set_xy(15, 15)
    pdf.cell(text=spec.get("title", "PEP BRANDS - PURCHASE ORDER"))

    y = 30
    for left, right in spec.get("header", []):
        put(pdf, 15, y, left)
        put(pdf, 195, y, right, right=True)
        y += 7

    y += 5
    for line in spec.get("body", []):
        put(pdf, 15, y, line)
        y += 7

    if "columns" in spec:
        serial = spec["columns"][0] == "Sr."
        sku_x, desc_x = (25, 50) if serial else (SKU_X, DESC_X)
        names = spec["columns"][1:] if serial else spec["columns"]
        if serial:
            put(pdf, SERIAL_X, y, "Sr.", bold=True)
        put(pdf, sku_x, y, names[0], bold=True)
        put(pdf, desc_x, y, names[1], bold=True)
        for right_edge, name in zip((QTY_RIGHT, RATE_RIGHT, AMOUNT_RIGHT), names[2:]):
            put(pdf, right_edge, y, name, right=True, bold=True)
        y += ROW_HEIGHT
        for number, sku, description, qty, rate, amount in spec["rows"]:
            if number:
                put(pdf, SERIAL_X, y, number)
            put(pdf, sku_x, y, sku)
            put(pdf, desc_x, y, description[0])
            put(pdf, QTY_RIGHT, y, qty, right=True)
            put(pdf, RATE_RIGHT, y, rate, right=True)
            put(pdf, AMOUNT_RIGHT, y, amount, right=True)
            for wrapped in description[1:]:   # a description that wraps onto the next line
                y += WRAP_HEIGHT
                put(pdf, desc_x, y, wrapped)
            y += ROW_HEIGHT

    y += 4
    for label, value in spec.get("footer", []):
        put(pdf, 130, y, label, bold=True)
        put(pdf, AMOUNT_RIGHT, y, value, right=True, bold=True)
        y += 7
    if spec.get("signature", True):
        put(pdf, 15, y + 15, "Authorised Signatory: ____________________")
    return pdf


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, spec in FIXTURES.items():
        build(spec).output(str(OUT / name))
        print(f"wrote tests/fixtures/{name}")


if __name__ == "__main__":
    main()
