"""Workflow routes without a database: 401 on every protected route, and how PUT bodies are read."""
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app import db, pos
from app.main import app

PROTECTED = [
    ("GET", "/api/me"), ("GET", "/api/pos"), ("POST", "/api/pos"), ("GET", "/api/pos/1"),
    ("PUT", "/api/pos/1"), ("POST", "/api/pos/1/submit"), ("POST", "/api/pos/1/approve"),
    ("POST", "/api/pos/1/reject"), ("GET", "/api/pos/1/pdf"),
]


@pytest.fixture(autouse=True)
def no_database(monkeypatch):
    def must_not_connect():
        raise AssertionError("reached the database")
    monkeypatch.setattr(db, "connect", must_not_connect)


@pytest.mark.parametrize("method, path", PROTECTED)
@pytest.mark.parametrize("body", [None, b"{not json", b'{"po_number": 123}'])
def test_no_cookie_is_401_on_every_route_whatever_the_body(users, method, path, body):
    r = TestClient(app).request(method, path, content=body, headers={"Content-Type": "application/json"})
    assert r.status_code == 401, (method, path, body)
    assert r.json() == {"error": "Please log in."}


# --- read_po_body ---------------------------------------------------------------------------------

def fields(exc):
    return [i["field"] for i in exc.value.issues]


def test_put_body_is_parsed_with_the_same_parsers():
    header, lines = pos.read_po_body({
        "po_number": " po-2026-001 ", "po_date": "15.11.2026", "vendor_name": " ABC Industries ",
        "document_total": "₹1,24,500.00",
        "lines": [{"sku": "MC-001", "description": "Body Wash 200ml", "quantity": "500",
                   "unit_price": "Rs. 120", "line_total": "INR 60,000"},
                  {"sku": "", "description": "", "quantity": "", "unit_price": None, "line_total": ""}],
    })
    assert header == {"po_number": "PO-2026-001", "po_date": date(2026, 11, 15), "vendor_name": "ABC Industries",
                      "document_total": Decimal("124500.00")}
    assert lines == [{"sku": "MC-001", "description": "Body Wash 200ml", "quantity": Decimal("500.000"),
                      "unit_price": Decimal("120.0000"), "line_total": Decimal("60000.00")}]  # empty row dropped


def test_every_unreadable_field_is_named():
    with pytest.raises(pos.IssuesError) as exc:
        pos.read_po_body({"po_date": "31-02-2026", "document_total": "12,34,5",
                          "lines": [{"quantity": "0", "unit_price": "-5", "line_total": "abc"}]})
    assert fields(exc) == ["po_date", "document_total", "lines.0.quantity", "lines.0.unit_price", "lines.0.line_total"]


def test_numbers_must_be_strings_so_no_float_ever_enters():
    with pytest.raises(pos.IssuesError) as exc:
        pos.read_po_body({"document_total": 124500.5, "po_number": 7, "lines": [{"quantity": 500}]})
    assert fields(exc) == ["po_number", "document_total", "lines.0.quantity"]


def test_values_too_large_for_the_database_are_refused_not_crashed_on():
    with pytest.raises(pos.IssuesError) as exc:
        pos.read_po_body({"document_total": "1000000000000", "lines": [{"quantity": "1000000000"}]})
    assert fields(exc) == ["document_total", "lines.0.quantity"]


@pytest.mark.parametrize("body", [pos.INVALID_JSON, [], "text", 5])
def test_body_must_be_a_json_object(body):
    with pytest.raises(pos.IssuesError):
        pos.read_po_body(body)


def test_missing_keys_mean_blank_and_no_lines():
    assert pos.read_po_body({}) == ({"po_number": None, "po_date": None, "vendor_name": None,
                                     "document_total": None}, [])
