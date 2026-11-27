"""app/parse.py: money and dates read the same way from a PDF or the form; junk is refused."""
from datetime import date
from decimal import Decimal

import pytest

from app.parse import ParseError, decimal_text, format_inr, parse_date, parse_money, parse_number


@pytest.mark.parametrize("text", [
    "₹1,24,500.00", "Rs. 124500", "INR 1,24,500", "124,500",       # the brief's four
    "₹ 1,24,500", "Rs.124500", "rs 124500", "inr1,24,500.0", "124500", " 124500.00 ", "Rs. 1,24,500/-",
])
def test_money_formats_all_give_the_same_value(text):
    assert parse_money(text) == Decimal("124500.00")
    assert str(parse_money(text)) == "124500.00"


@pytest.mark.parametrize("text", [
    "abc", "12,34", "1,2345", "1,24,50", "₹", "-500", "+500", "1.2.3", ".5", "5.", "1 000",
    "$124500", "124500 INR", "12.345",          # 3 decimals is more than a money amount has
    "१२४५००",                                    # non-ASCII digits are refused, not guessed at
])
def test_junk_money_is_refused(text):
    with pytest.raises(ParseError):
        parse_money(text)


@pytest.mark.parametrize("text", [None, "", "   "])
def test_blank_money_is_none(text):
    assert parse_money(text) is None


def test_unit_price_may_have_four_decimals_but_not_five():
    assert parse_money("0.3550", places=4) == Decimal("0.3550")
    with pytest.raises(ParseError):
        parse_money("0.35501", places=4)


def test_quantity_parses_grouped_numbers():
    assert parse_number("1,200", 3) == Decimal("1200.000")
    assert parse_number("12.5", 3) == Decimal("12.500")


@pytest.mark.parametrize("text", ["15-11-2026", "15/11/2026", "15.11.2026", "15 Nov 2026", "15 November 2026",
                                  "15-Nov-2026", "15 nov 2026", "2026-11-15", " 15  Nov  2026 "])
def test_dates_are_read_day_first(text):
    assert parse_date(text) == date(2026, 11, 15)


def test_day_first_even_when_both_could_be_a_month():
    assert parse_date("05-11-2026") == date(2026, 11, 5)   # 5 November, not 11 May


@pytest.mark.parametrize("text", ["31-02-2026", "32-01-2026", "15-13-2026", "11/15/2026", "15-11-26",
                                  "yesterday", "15 Novv 2026", "2026/11/15"])
def test_impossible_or_unknown_dates_are_refused(text):
    with pytest.raises(ParseError):
        parse_date(text)


def test_decimal_text_never_uses_float():
    assert decimal_text(Decimal("500.000")) == "500"
    assert decimal_text(Decimal("245.5000"), 2) == "245.50"
    assert decimal_text(Decimal("0.3550"), 2) == "0.355"
    assert decimal_text(Decimal("60000.00"), 2) == "60000.00"
    assert decimal_text(None) is None


@pytest.mark.parametrize("value, text", [
    (Decimal("254200"), "₹2,54,200.00"), (Decimal("124500.5"), "₹1,24,500.50"),
    (Decimal("60000"), "₹60,000.00"), (Decimal("500"), "₹500.00"), (Decimal("12345678.9"), "₹1,23,45,678.90"),
])
def test_format_inr_uses_indian_grouping(value, text):
    assert format_inr(value) == text
