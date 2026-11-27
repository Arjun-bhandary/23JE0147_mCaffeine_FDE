"""Reading money and dates from text, and writing numbers back as text. Pure functions, no database.

The same rules apply to what a user types in the form and (from Phase 4) to text read from a PDF.
Read what is clearly a value; refuse anything else (ParseError) rather than guess.
"""
import re
from datetime import date, datetime
from decimal import Decimal


class ParseError(ValueError):
    """The text isn't a value we can read with confidence."""


# --- Numbers and money ----------------------------------------------------------------------------

# ASCII digits only: Python's \d would also accept digits from other scripts.
_PLAIN = re.compile(r"[0-9]+")                                # 124500
_INDIAN = re.compile(r"[0-9]{1,2}(?:,[0-9]{2})*,[0-9]{3}")    # 1,24,500   12,34,56,789
_WESTERN = re.compile(r"[0-9]{1,3}(?:,[0-9]{3})+")            # 124,500    1,245,000
_FRACTION = re.compile(r"[0-9]+")
_CURRENCY = re.compile(r"^(?:₹|rs\.?|inr)\s*", re.IGNORECASE)  # ₹, Rs, Rs., INR (any case)


def parse_number(text: str | None, places: int) -> Decimal | None:
    """'1,24,500.5' -> Decimal('124500.50') with places=2. Blank -> None.

    Refused: signs, letters, a comma pattern that is neither Indian nor Western grouping ('12,34'),
    and more decimals than `places` (rounding them away would be guessing)."""
    if text is None or not text.strip():
        return None
    text = text.strip()
    whole, dot, fraction = text.partition(".")
    if not (_PLAIN.fullmatch(whole) or _INDIAN.fullmatch(whole) or _WESTERN.fullmatch(whole)):
        raise ParseError(f"'{text}' is not a number we can read.")
    if dot and not (_FRACTION.fullmatch(fraction) and len(fraction) <= places):
        raise ParseError(f"'{text}' has more than {places} decimal places." if _FRACTION.fullmatch(fraction)
                         else f"'{text}' is not a number we can read.")
    value = Decimal(whole.replace(",", "") + (f".{fraction}" if dot else ""))
    return value.quantize(Decimal(1).scaleb(-places))  # exact: never more decimals than `places`


def parse_money(text: str | None, places: int = 2) -> Decimal | None:
    """'₹1,24,500.00', 'Rs. 124500', 'INR 1,24,500', '124,500' -> Decimal('124500.00'). Blank -> None.
    A trailing '/-' (as in 'Rs. 500/-') is allowed."""
    if text is None or not text.strip():
        return None
    original = text.strip()
    text = _CURRENCY.sub("", original).removesuffix("/-").strip()
    try:
        if not text:  # a currency sign with no amount ('₹') is not the same as leaving it blank
            raise ParseError
        return parse_number(text, places)
    except ParseError:
        raise ParseError(f"'{original}' is not an amount we can read.") from None


# --- Dates ----------------------------------------------------------------------------------------

DATE_FORMATS = (
    "%Y-%m-%d",   # 2026-11-15 (ISO, as the API returns dates)
    "%d-%m-%Y",   # 15-11-2026
    "%d/%m/%Y",   # 15/11/2026
    "%d.%m.%Y",   # 15.11.2026
    "%d %b %Y",   # 15 Nov 2026
    "%d %B %Y",   # 15 November 2026
    "%d-%b-%Y",   # 15-Nov-2026
)


def parse_date(text: str | None) -> date | None:
    """Day first, always: '15-11-2026', '15/11/2026', '15.11.2026', '15 Nov 2026' -> date(2026, 11, 15).
    strptime refuses impossible dates such as 31-02-2026. Blank -> None."""
    if text is None or not text.strip():
        return None
    text = " ".join(text.split())  # '15  Nov 2026' -> '15 Nov 2026'
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ParseError(f"'{text}' is not a date we can read (use DD-MM-YYYY).")


# --- Writing numbers back as text (JSON never carries a float) ------------------------------------

def decimal_text(value: Decimal | None, min_places: int = 0) -> str | None:
    """Decimal('500.000') -> '500'; Decimal('245.5000') with min_places=2 -> '245.50';
    Decimal('0.3550') -> '0.355'."""
    if value is None:
        return None
    whole, _, fraction = format(value.normalize(), "f").partition(".")
    fraction = fraction.ljust(min_places, "0")
    return f"{whole}.{fraction}" if fraction else whole


def format_inr(value: Decimal) -> str:
    """Decimal('254200') -> '₹2,54,200.00': Indian grouping, as on the PO, for messages people read."""
    whole, fraction = f"{value:.2f}".split(".")
    head, tail = whole[:-3], whole[-3:]
    pairs = []
    while head:
        pairs.insert(0, head[-2:])
        head = head[:-2]
    return "₹" + ",".join([*pairs, tail]) + "." + fraction
