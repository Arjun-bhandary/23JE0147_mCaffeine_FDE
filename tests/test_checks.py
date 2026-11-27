"""app/checks.py: required fields, positive numbers, line maths, PO maths, and the ₹1.00 tolerance."""
from datetime import date
from decimal import Decimal as D

from app.checks import LINES_NOT_CHECKED, has_errors, run_checks, totals_summary


def header(**overrides):
    po = {"po_number": "PO-2026-001", "po_date": date(2026, 11, 15), "vendor_name": "ABC Industries",
          "document_total": D("124500.00")}
    return {**po, **overrides}


def line(quantity, price, total):
    return {"quantity": D(quantity) if quantity else None, "unit_price": D(price) if price else None,
            "line_total": D(total) if total else None}


SAMPLE_LINES = [line("500", "120.00", "60000.00"), line("300", "95.00", "28500.00"), line("200", "180.00", "36000.00")]


def fields(issues, level="error"):
    return [i["field"] for i in issues if i["level"] == level]


def test_the_brief_example_passes():
    issues = run_checks(header(), SAMPLE_LINES)
    assert issues == []
    assert totals_summary(header(), SAMPLE_LINES) == {"calculated_total": "124500.00", "totals_match": True}


def test_printed_total_that_doesnt_match_the_lines_is_flagged_on_document_total():
    issues = run_checks(header(document_total=D("142500.00")), SAMPLE_LINES)   # sample 2
    assert fields(issues) == ["document_total"]
    assert "₹1,24,500.00" in issues[0]["message"] and "₹1,42,500.00" in issues[0]["message"]
    assert totals_summary(header(document_total=D("142500.00")), SAMPLE_LINES)["totals_match"] is False


def test_required_header_fields():
    issues = run_checks({"po_number": None, "po_date": None, "vendor_name": "", "document_total": None}, SAMPLE_LINES)
    assert fields(issues) == ["po_number", "po_date", "vendor_name", "document_total"]


def test_po_total_must_be_positive():
    assert "document_total" in fields(run_checks(header(document_total=D("0")), []))


def test_no_lines_is_a_warning_not_a_pass_and_not_an_error():
    issues = run_checks(header(), [])
    assert issues == [{"field": "lines", "level": "warning", "message": LINES_NOT_CHECKED}]
    assert not has_errors(issues)
    assert totals_summary(header(), [])["totals_match"] is None   # "not checked", not True


def test_line_values_must_be_present_and_positive():
    issues = run_checks(header(document_total=D("1")), [line(None, "0", None)])
    assert fields(issues) == ["lines.0.quantity", "lines.0.unit_price", "lines.0.line_total"]


def test_line_maths_tolerance_is_one_rupee_inclusive():
    exactly_one_off = [line("1", "100.00", "101.00")]
    just_over = [line("1", "100.00", "101.01")]
    assert run_checks(header(document_total=D("101.00")), exactly_one_off) == []
    issues = run_checks(header(document_total=D("101.01")), just_over)
    assert fields(issues) == ["lines.0.line_total"]
    assert "Line 1" in issues[0]["message"]


def test_line_maths_one_rupee_under_also_passes():
    assert run_checks(header(document_total=D("99.00")), [line("1", "100.00", "99.00")]) == []


def test_po_maths_tolerance_is_one_rupee_inclusive():
    lines = [line("1", "100.00", "100.00")]
    assert run_checks(header(document_total=D("101.00")), lines) == []
    assert run_checks(header(document_total=D("99.00")), lines) == []
    assert fields(run_checks(header(document_total=D("101.01")), lines)) == ["document_total"]
    assert fields(run_checks(header(document_total=D("98.99")), lines)) == ["document_total"]


def test_wrong_line_is_named_by_its_index():
    lines = [line("500", "120.00", "60000.00"), line("300", "95.00", "2850.00")]   # 28,500 typed as 2,850
    assert fields(run_checks(header(document_total=D("62850.00")), lines)) == ["lines.1.line_total"]


def test_fractional_quantities_and_prices_use_exact_decimals():
    # 0.1 x 3 is exactly 0.3 in Decimal (it isn't in float), and 0.355 x 1000 = 355.00
    lines = [line("3", "0.1000", "0.30"), line("1000", "0.3550", "355.00")]
    assert run_checks(header(document_total=D("355.30")), lines) == []
