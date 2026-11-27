"""The PO checks. Pure functions over a PO's header and lines (Decimal / date values), no database.

Every problem names the field it is about, so the form can highlight that field:
    {"field": "document_total", "level": "error", "message": "..."}
Field names: po_number, po_date, vendor_name, document_total, lines, lines.<index>.<column>
(index counts from 0, like the array; messages count lines from 1, like people do).

"error" blocks submit. "warning" doesn't; the only warning is "Line items not checked".
PUT shows these as information; submit runs them again on what is stored and refuses on any error.
"""
from decimal import Decimal

from app.parse import decimal_text, format_inr

TOLERANCE = Decimal("1.00")  # "within ₹1", inclusive: off by exactly ₹1.00 still passes
LINES_NOT_CHECKED = "Line items not checked"

REQUIRED = (
    ("po_number", "PO number"),
    ("po_date", "PO date"),
    ("vendor_name", "Vendor"),
    ("document_total", "PO total"),
)


def issue(field: str, message: str, level: str = "error") -> dict:
    return {"field": field, "level": level, "message": message}


def run_checks(po: dict, lines: list[dict]) -> list[dict]:
    """All problems with this PO, errors and warnings, in a stable order."""
    issues = []

    # 1. Required header fields.
    for field, label in REQUIRED:
        if po.get(field) in (None, ""):
            issues.append(issue(field, f"{label} is required."))
    total = po.get("document_total")
    if total is not None and total <= 0:
        issues.append(issue("document_total", "PO total must be greater than 0."))

    # 2 + 3. Each line: positive quantity and unit price, and quantity x unit price = line total.
    if not lines:
        issues.append(issue("lines", LINES_NOT_CHECKED, level="warning"))
    for i, line in enumerate(lines):
        quantity, price, line_total = line.get("quantity"), line.get("unit_price"), line.get("line_total")
        for column, value, label in (("quantity", quantity, "Quantity"), ("unit_price", price, "Unit price")):
            if value is None:
                issues.append(issue(f"lines.{i}.{column}", f"Line {i + 1}: {label.lower()} is required."))
            elif value <= 0:
                issues.append(issue(f"lines.{i}.{column}", f"Line {i + 1}: {label.lower()} must be greater than 0."))
        if line_total is None:
            issues.append(issue(f"lines.{i}.line_total", f"Line {i + 1}: line total is required."))
        elif quantity is not None and price is not None and quantity > 0 and price > 0:
            expected = quantity * price
            if abs(expected - line_total) > TOLERANCE:
                issues.append(issue(
                    f"lines.{i}.line_total",
                    f"Line {i + 1}: {decimal_text(quantity)} x {format_inr(price)} = {format_inr(expected)}, "
                    f"but the line total says {format_inr(line_total)}.",
                ))

    # 4. The line totals add up to the PO total (only when every line has a total to add).
    calculated = calculated_total(lines)
    if calculated is not None and total is not None and abs(calculated - total) > TOLERANCE:
        issues.append(issue(
            "document_total",
            f"The line totals add up to {format_inr(calculated)}, but the PO total says {format_inr(total)}.",
        ))
    return issues


def calculated_total(lines: list[dict]) -> Decimal | None:
    """Sum of the line totals; None if there are no lines or any line has no total."""
    if not lines or any(line.get("line_total") is None for line in lines):
        return None
    return sum((line["line_total"] for line in lines), Decimal("0"))


def totals_summary(po: dict, lines: list[dict]) -> dict:
    """calculated_total and totals_match, as in the brief's example. totals_match is None ("not checked")
    when there is nothing to compare."""
    calculated, total = calculated_total(lines), po.get("document_total")
    match = None if calculated is None or total is None else abs(calculated - total) <= TOLERANCE
    return {"calculated_total": decimal_text(calculated, 2), "totals_match": match}


def has_errors(issues: list[dict]) -> bool:
    return any(i["level"] == "error" for i in issues)
