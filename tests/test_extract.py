"""app/extract.py on the four samples, our own fixtures (tests/fixtures/, made by scripts/make_fixtures.py),
and the label and row rules one by one on plain text."""
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from app import checks, extract
from app.pos import fit_for_database

ROOT = Path(__file__).resolve().parent.parent


def extract_file(path: str) -> dict:
    return extract.extract_po((ROOT / path).read_bytes())


def rows(*items):
    return [{"sku": sku, "description": desc, "quantity": qty, "unit_price": price, "line_total": total}
            for sku, desc, qty, price, total in items]


SAMPLE_1_LINES = rows(
    ("MC-001", "Body Wash 200ml", "500", "120.00", "60000.00"),
    ("MC-014", "Coffee Face Scrub 100g", "300", "95.00", "28500.00"),
    ("HY-203", "Sunscreen SPF50 50ml", "200", "180.00", "36000.00"),
    ("MC-027", "Coffee Body Scrub with Arabica Extract and Walnut Shell 250g", "150", "210.00", "31500.00"),
    ("HY-118", "Vitamin C Face Serum 30ml", "400", "245.50", "98200.00"),
)

EXPECTED = {
    "samples/sample_1_digital.pdf": {
        "po_number": "PO-2026-001", "po_date": "2026-11-15", "vendor_name": "ABC Industries",
        "line_items": SAMPLE_1_LINES, "document_total": "254200.00", "calculated_total": "254200.00",
        "totals_match": True, "extraction_method": "text_layer"},
    "samples/sample_2_mismatch.pdf": {
        "po_number": "PO-2026-003", "po_date": "2026-11-20", "vendor_name": "XYZ Cosmetics LLP",
        "line_items": SAMPLE_1_LINES[:3], "document_total": "142500.00", "calculated_total": "124500.00",
        "totals_match": False, "extraction_method": "text_layer"},
    "samples/sample_3_resent.pdf": {   # same as sample 1; its date is printed as '15 Nov 2026'
        "po_number": "PO-2026-001", "po_date": "2026-11-15", "vendor_name": "ABC Industries",
        "line_items": SAMPLE_1_LINES, "document_total": "254200.00", "calculated_total": "254200.00",
        "totals_match": True, "extraction_method": "text_layer"},
    "samples/sample_4_garbled.pdf": {
        "po_number": None, "po_date": None, "vendor_name": None, "line_items": [], "document_total": None,
        "calculated_total": None, "totals_match": None, "extraction_method": "manual"},
    # Our own POs. Order No. + Date 15/11/2026 + 'Rs.' without decimals + wrapped description + Total Amount.
    "tests/fixtures/fixture_1_order_no.pdf": {
        "po_number": "SUP-4471", "po_date": "2026-11-15", "vendor_name": "Shree Packaging Works",
        "line_items": rows(("BT-100", "Amber Glass Bottle 100ml", "1000", "45.00", "45000.00"),
                           ("CP-220", "Flip Top Cap 24mm Black", "1000", "8.00", "8000.00"),
                           ("LB-310", "Front Label Coffee Range Gloss Finish 80x60mm", "5000", "14.30", "71500.00")),
        "document_total": "124500.00", "calculated_total": "124500.00", "totals_match": True,
        "extraction_method": "text_layer"},
    # Purchase Order No. (no colon) + Order Date 05.11.2026 + '124,500' amounts + a swapped quantity (30).
    "tests/fixtures/fixture_2_purchase_order_no.pdf": {
        "po_number": "PO/2026/118", "po_date": "2026-11-05", "vendor_name": "Green Leaf Naturals",
        "line_items": rows(("MC-001", "Body Wash 200ml", "500", "120.00", "60000.00"),
                           ("MC-014", "Coffee Face Scrub 100g", "30", "95.00", "28500.00"),
                           ("HY-203", "Sunscreen SPF50 50ml", "200", "180.00", "36000.00")),
        "document_total": "124500.00", "calculated_total": "124500.00", "totals_match": True,
        "extraction_method": "text_layer"},
    # PO No. + no line items + a bare 'Total'.
    "tests/fixtures/fixture_3_no_lines.pdf": {
        "po_number": "PO-2026-200", "po_date": "2026-11-15", "vendor_name": "Bright Print Studio",
        "line_items": [], "document_total": "85000.00", "calculated_total": None, "totals_match": None,
        "extraction_method": "text_layer"},
    # P.O. No. + Vendor Name + Sr. column + '5 Nov 2026' + 'Rs.' stuck on + 'Pack of 6' in descriptions.
    "tests/fixtures/fixture_4_serial_column.pdf": {
        "po_number": "HY/26/0042", "po_date": "2026-11-05", "vendor_name": "Crystal Containers Pvt Ltd",
        "line_items": rows(("BT-050", "Glass Jar 50g Pack of 6", "200", "540.00", "108000.00"),
                           ("LD-050", "Metal Lid 50g Gold Pack of 6", "200", "90.00", "18000.00")),
        "document_total": "126000.00", "calculated_total": "126000.00", "totals_match": True,
        "extraction_method": "text_layer"},
    # Not a PO: a CV. Readable text, so not "couldn't read"; nothing filled in, typed in by hand if wanted.
    "tests/fixtures/fixture_5_not_a_po.pdf": {
        "po_number": None, "po_date": None, "vendor_name": None, "line_items": [], "document_total": None,
        "calculated_total": None, "totals_match": None, "extraction_method": "manual"},
}

# What app/checks.py says about each, afterwards: (field, level) pairs.
EXPECTED_CHECKS = {
    "samples/sample_1_digital.pdf": [],
    "samples/sample_2_mismatch.pdf": [("document_total", "error")],          # 1,42,500 printed vs 1,24,500
    "samples/sample_3_resent.pdf": [],
    "samples/sample_4_garbled.pdf": [("po_number", "error"), ("po_date", "error"), ("vendor_name", "error"),
                                     ("document_total", "error"), ("lines", "warning")],
    "tests/fixtures/fixture_1_order_no.pdf": [],
    "tests/fixtures/fixture_2_purchase_order_no.pdf": [("lines.1.line_total", "error")],   # 30 x 95 != 28,500
    "tests/fixtures/fixture_3_no_lines.pdf": [("lines", "warning")],                    # Line items not checked
    "tests/fixtures/fixture_4_serial_column.pdf": [],
    "tests/fixtures/fixture_5_not_a_po.pdf": [("po_number", "error"), ("po_date", "error"), ("vendor_name", "error"),
                                              ("document_total", "error"), ("lines", "warning")],
}


@pytest.mark.parametrize("path", EXPECTED)
def test_extracted_values(path):
    assert extract.as_json(extract_file(path)) == EXPECTED[path]


@pytest.mark.parametrize("path", EXPECTED_CHECKS)
def test_checks_on_extracted_values(path):
    result = extract_file(path)
    assert [(i["field"], i["level"]) for i in checks.run_checks(result, result["line_items"])] == EXPECTED_CHECKS[path]


def test_no_lines_fixture_says_line_items_not_checked():
    result = extract_file("tests/fixtures/fixture_3_no_lines.pdf")
    assert checks.run_checks(result, [])[0]["message"] == "Line items not checked"


def test_sample_4_is_recognised_as_a_scanned_page_with_the_simple_message():
    result = extract_file("samples/sample_4_garbled.pdf")
    assert result["reason"] == "scanned"
    assert result["note"] == "We couldn't read this PDF automatically. Please type the details in."
    assert "scanned page" in result["detail"]


def test_a_readable_non_po_says_so_instead_of_couldnt_read():
    """A CV is perfectly readable: it must not be told "We couldn't read this PDF automatically"."""
    result = extract_file("tests/fixtures/fixture_5_not_a_po.pdf")   # has "Date of birth", "Total experience"
    assert result["reason"] == "not_a_po" and result["extraction_method"] == "manual"
    assert result["note"] == ("This PDF's text doesn't look like a purchase order. No PO number, date or total "
                              "was found. Check you picked the right file, or type the details in.")
    assert "couldn't read" not in result["note"]


def test_readable_text_without_po_words_gets_the_not_a_po_note():
    """The other way in: real text with fewer than 2 of PO/Order, Date, Total (made on the fly with fpdf2)."""
    from fpdf import FPDF
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=11)
    for line in ["Dear Sir, thank you for the meeting last week about the new bottle range.",
                 "We look forward to working with your team on the samples for the next season."]:
        pdf.cell(text=line, new_x="LMARGIN", new_y="NEXT")
    result = extract.extract_po(bytes(pdf.output()))
    assert (result["reason"], result["note"]) == ("not_a_po", extract.NOT_A_PO_NOTE)


def test_unreadable_pdfs_keep_the_couldnt_read_note():
    assert extract_file("samples/sample_4_garbled.pdf")["note"] == extract.UNREADABLE_NOTE


def test_a_file_that_isnt_really_a_pdf_cant_be_opened():
    with pytest.raises(extract.UnreadablePDF):
        extract.extract_po(b"%PDF-1.4\nnot really a pdf at all")


# --- Readability ----------------------------------------------------------------------------------

PO_TEXT = "PO Number : PO-1 PO Date : 15-11-2026\nVendor : ABC Industries\nMC-001 Body Wash 500 120.00 60000.00\nPO TOTAL : 60000.00"
GARBLE = "×¸÷ ¿«°×¦¶ U«¿¦®¸÷¿°§¯ ×C±¿§¨°¤¤¦ ¶÷¯°·¨¨¸ «¬¬Y¶ ·A÷¤¶T¨© ¯±¶§® ´¸÷ ÷¶©®®«×¶T¦¦"


@pytest.mark.parametrize("text, coverage, reason", [
    (PO_TEXT, 0.0, None),
    (PO_TEXT, 1.0, None),                    # a digital PDF with a logo image is still readable
    (GARBLE * 3, 0.0, "garbled"),            # plenty of characters, but not real text
    (GARBLE * 3, 1.0, "scanned"),            # ...on top of a page-sized picture
    ("", 1.0, "scanned"),
    ("", 0.0, "no_text"),
    ("Page 1", 0.0, "no_text"),
    ("Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do eiusmod tempor.", 0.0, "not_a_po"),  # real text, no PO words
    ("Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do eiusmod tempor.", 1.0, "not_a_po"),  # even over an image
])
def test_unreadable_reason(text, coverage, reason):
    assert extract.unreadable_reason(text, coverage) == reason


# --- Header labels ----------------------------------------------------------------------------------

@pytest.mark.parametrize("line, number", [
    ("PO Number : PO-2026-001 PO Date : 15-11-2026", "PO-2026-001"),
    ("P.O. # : PO-2026-003 PO Date : 20.11.2026", "PO-2026-003"),
    ("PO No. : 4471", "4471"),
    ("Order No. : sup-4471", "SUP-4471"),
    ("Purchase Order No. PO/2026/118", "PO/2026/118"),
])
def test_po_number_labels(line, number):
    assert extract.find_po_number([line]) == number


def test_po_number_needs_a_digit_and_is_never_guessed():
    assert extract.find_po_number(["Terms: Quote PO number on all invoices."]) is None
    assert extract.find_po_number(["Invoice No. : INV-7"]) is None   # not a PO number label


@pytest.mark.parametrize("line, day", [
    ("PO Date : 15-11-2026", date(2026, 11, 15)),
    ("Order Date : 05.11.2026", date(2026, 11, 5)),
    ("Date : 15/11/2026", date(2026, 11, 15)),
    ("Vendor : ABC Industries Date : 15 Nov 2026", date(2026, 11, 15)),   # merged columns before a bare Date
])
def test_date_labels(line, day):
    assert extract.find_date([line]) == day


def test_other_dates_are_not_the_po_date():
    assert extract.find_date(["Delivery Date : 30-11-2026", "Invoice Date : 01-12-2026"]) is None
    assert extract.find_date(["Delivery Date : 30-11-2026 PO Date : 15-11-2026"]) == date(2026, 11, 15)


def test_an_impossible_date_stays_blank():
    assert extract.find_date(["PO Date : 31-02-2026", "Date : 15-11-2026"]) is None   # no fallback guess


@pytest.mark.parametrize("line, vendor", [
    ("Vendor : ABC Industries Delivery : Bhiwandi Warehouse", "ABC Industries"),
    ("Supplier : Shree Packaging Works Payment : 30 days", "Shree Packaging Works"),
    ("Vendor Name : Crystal Containers Pvt Ltd", "Crystal Containers Pvt Ltd"),
])
def test_vendor_stops_at_the_next_label(line, vendor):
    assert extract.find_vendor([line]) == vendor


def test_vendor_is_first_line_only():
    assert extract.find_vendor(["SUPPLIER", "Green Leaf Naturals"]) is None   # no label on the name's line


@pytest.mark.parametrize("lines, total", [
    (["PO TOTAL : ₹2,54,200.00"], Decimal("254200.00")),
    (["Grand Total Rs. 1,91,400.00"], Decimal("191400.00")),
    (["Total Amount : 124,500"], Decimal("124500.00")),
    (["Total : Rs. 85,000.00"], Decimal("85000.00")),
    (["Sub Total : 1,00,000", "GST : 18,000", "Grand Total : 1,18,000"], Decimal("118000.00")),
    (["Sub Total : 1,00,000"], None),          # never Sub Total
    (["Subtotal : 1,00,000"], None),
    (["Sub-Total : 1,00,000"], None),
    (["Total Qty : 1,200 units"], None),       # the amount must follow the label directly
])
def test_total_labels(lines, total):
    assert extract.find_total(lines) == total


# --- Line items -----------------------------------------------------------------------------------

@pytest.mark.parametrize("line, expected", [
    ("MC-001 Body Wash 200ml 500 ₹120.00 ₹60,000.00", ("MC-001", "Body Wash 200ml", "500", "120", "60000")),
    ("MC-001 Body Wash 200ml 500 INR 120.00 INR 60,000.00", ("MC-001", "Body Wash 200ml", "500", "120", "60000")),
    ("BT-100 Amber Glass Bottle 100ml 1,000 Rs. 45 Rs. 45000", ("BT-100", "Amber Glass Bottle 100ml", "1000", "45", "45000")),
    ("1 BT-050 Glass Jar 50g Pack of 6 200 Rs.540 Rs.1,08,000", ("BT-050", "Glass Jar 50g Pack of 6", "200", "540", "108000")),
    ("HY-203 Sunscreen SPF50 50ml 200 180 36,000", ("HY-203", "Sunscreen SPF50 50ml", "200", "180", "36000")),
])
def test_rows_are_read_from_the_right(line, expected):
    row = extract.parse_item_row(line)
    sku, description, qty, price, total = expected
    assert (row["sku"], row["description"]) == (sku, description)
    assert (row["quantity"], row["unit_price"], row["line_total"]) == (Decimal(qty), Decimal(price), Decimal(total))


@pytest.mark.parametrize("line", [
    "SKU Description Qty Unit Price Amount",
    "and Walnut Shell 250g",
    "PO TOTAL : ₹2,54,200.00",
    "MC-001 Body Wash 200ml 500 ₹120.00",          # only two numbers: not a complete row
    "PO Number : PO-2026-001 PO Date : 15-11-2026",
])
def test_lines_that_are_not_rows(line):
    assert extract.parse_item_row(line) is None


def test_a_number_that_cant_be_read_stays_blank():
    row = extract.parse_item_row("MC-001 Body Wash 500 12,34 60,000.00")   # bad grouping in the price
    assert row["unit_price"] is None and row["quantity"] == Decimal("500") and row["line_total"] == Decimal("60000")


def test_wrapped_descriptions_join_and_footers_end_the_table():
    lines = ["SKU Description Qty Unit Price Amount",
             "MC-027 Coffee Body Scrub with Arabica 150 210.00 31,500.00",
             "Extract and Walnut Shell 250g",
             "Page 1 of 2",                                  # not part of the description
             "SKU Description Qty Unit Price Amount",        # header repeated on the next page
             "HY-118 Vitamin C Face Serum 30ml 400 245.50 98,200.00",
             "Delivery : Bhiwandi",                          # a label line is not a description
             "Sub Total : 1,29,700.00",
             "and this line is after the table"]
    items = extract.find_line_items(lines)
    assert [i["description"] for i in items] == ["Coffee Body Scrub with Arabica Extract and Walnut Shell 250g",
                                                 "Vitamin C Face Serum 30ml"]


# --- Extracted values are fitted to the database, never forced in -----------------------------------

def test_values_the_database_would_refuse_become_blanks():
    found = {"po_number": "X" * 51, "po_date": None, "vendor_name": "ABC", "document_total": Decimal("10") ** 12,
             "line_items": [{"sku": "MC-1", "description": "d", "quantity": Decimal("0"),
                             "unit_price": Decimal("5"), "line_total": Decimal("0")}]}
    header, lines = fit_for_database(found)
    assert header["po_number"] is None and header["document_total"] is None and header["vendor_name"] == "ABC"
    assert lines[0]["quantity"] is None and lines[0]["unit_price"] == Decimal("5")
