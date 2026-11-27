"""Reading a PO from a PDF's text layer. No web or database code: bytes in, findings out.

It never decides that a PO is valid. Every value goes through app/parse.py here and app/checks.py
afterwards, exactly like something a user types.

Two steps:
1. Is the text layer real text? Scans and garbled layers are "manual": every field is left empty for the
   user to type in, rather than filled with garbage.
2. If it is, find each field by its label, line by line, in pdfplumber's extract_text() output.
   A field we can't find stays blank (and the checks flag it). Nothing is guessed.

Known limit: extract_text() puts side-by-side columns on one line, so a value stops at the next
"Word :" label. A right-hand label of two words ("Payment Terms :") would leave its first word in the
value. Reading word x positions is the next step if real templates need it.
"""
import io
import re
import string
from datetime import date
from decimal import Decimal

import pdfplumber

from app.checks import totals_summary
from app.parse import ParseError, decimal_text, parse_date, parse_money, parse_number

# --- Readability thresholds: every number that decides "real text or not", in one place -----------

MIN_TEXT_CHARS = 50
# Non-space characters needed to count as a text layer at all. Samples 1-3 have 509-636; a scanned page
# may still carry a few stray characters (a page number, a stamp), which is not a text layer.

MIN_SENSIBLE_SHARE = 0.80
# Share of those characters that must be ordinary: ASCII letters, digits, punctuation, or ₹. Samples 1-3
# score 100%; the garbled sample 4 scores 11% (it is mostly symbols such as ¿ ¶ ± ¦). 80% leaves room for
# accented vendor names and odd symbols without letting noise through. This is the "does the text make
# sense" test: how much text there is alone would pass sample 4 (328 non-space characters).

MIN_ANCHOR_WORDS = 2
# Of the three word groups every PO has (PO/Order, Date, Total), at least two must appear. A text layer
# of real characters that isn't a PO, or noise that happens to be ASCII, fails here.

SCAN_IMAGE_COVERAGE = 0.50
# An image covering at least half a page, together with failing the text test, means "scanned page".

MAX_PAGES = 10
# POs are one or two pages; this bounds the work on a 512 MB server for a 5 MB upload.

ORDINARY_CHARS = frozenset(string.ascii_letters + string.digits + string.punctuation + "₹")
ANCHORS = (
    re.compile(r"\bP\.?\s?O\b|\bORDER\b", re.IGNORECASE),
    re.compile(r"\bDATE\b", re.IGNORECASE),
    re.compile(r"\bTOTAL\b", re.IGNORECASE),
)

UNREADABLE_NOTE = "We couldn't read this PDF automatically. Please type the details in."
# Readable text that isn't a PO (a CV, a letter): saying "couldn't read" would be untrue.
NOT_A_PO_NOTE = ("This PDF's text doesn't look like a purchase order. No PO number, date or total was found. "
                 "Check you picked the right file, or type the details in.")
READ_NOTE = "Filled in from the PDF's text layer. Please check every value before submitting."
REASONS = {
    "scanned": "It looks like a scanned page: the PDF is a picture of the PO, so its text can't be read "
               "without OCR.",
    "garbled": "The PDF's text layer is garbled: it doesn't contain real words.",
    "no_text": "The PDF has no text layer.",
}


class UnreadablePDF(Exception):
    """The file can't be opened as a PDF at all (damaged, or password-protected)."""


# --- Patterns ---------------------------------------------------------------------------------------

_I = re.IGNORECASE

# A money or quantity token: optional ₹ / Rs / Rs. / INR (stuck on, or joined from the previous word),
# then digits with optional grouping commas and decimals. Decimals are optional: 'Rs. 124500' is money.
NUMBER_TOKEN = re.compile(r"(?:₹|rs\.?|inr)?\s?[0-9][0-9,]*(?:\.[0-9]+)?(?:/-)?", _I)
CURRENCY_ONLY = re.compile(r"₹|rs\.?|inr", _I)

SKU = re.compile(r"[A-Z]{1,6}-?[0-9][A-Z0-9-]*")   # MC-001, HY203, BT-050A: letters, then a digit
SERIAL = re.compile(r"[0-9]{1,3}\.?")              # a leading "Sr." column: 1, 2, 3.
LABEL_COLON = re.compile(r"\b[A-Za-z][\w.#]*\s*:")  # "Word :" somewhere in the line
TOTAL_WORD = re.compile(r"\btotal\b", _I)           # any total line ends the table, Sub Total included
PAGE_FOOTER = re.compile(r"^\s*page\s+[0-9]+", _I)
TABLE_HEADER_WORDS = {"sr", "sr.", "no", "no.", "item", "code", "sku", "description", "qty", "quantity",
                      "unit", "price", "rate", "amount", "uom", "hsn", "(rs.)", "(₹)", "(inr)"}

PO_NUMBER = re.compile(
    r"(?:\bP\.?\s?O\.?\s*(?:Number\b|No\b\.?|#)"     # PO Number, P.O. #, PO No.
    r"|\bPurchase\s+Order\s+(?:Number\b|No\b\.?)"     # Purchase Order No.
    r"|\bOrder\s+(?:Number\b|No\b\.?))"               # Order No.
    r"\s*[:#]?\s*(?P<value>[A-Za-z0-9][A-Za-z0-9/_.-]*)", _I)

DATE_VALUE = (r"(?P<value>[0-9]{4}-[0-9]{2}-[0-9]{2}"           # 2026-11-15
              r"|[0-9]{1,2}[-/.][0-9]{1,2}[-/.][0-9]{4}"         # 15-11-2026, 15/11/2026, 15.11.2026
              r"|[0-9]{1,2}[ -][A-Za-z]{3,9}[ -][0-9]{4})")      # 15 Nov 2026, 15-Nov-2026
PO_DATE = re.compile(
    r"(?:\bPO\s+Date\b|\bOrder\s+Date\b"
    # A bare "Date", but not one of the other dates a PO carries. (Listing them, rather than refusing any
    # word before "Date", matters because merged columns put the left column's text right before it.)
    r"|(?<!Delivery )(?<!Invoice )(?<!Due )(?<!Dispatch )(?<!Expiry )\bDate\b)"
    r"\s*[:\-]?\s*" + DATE_VALUE, _I)

# The value runs to the next "Word :" label (the right-hand column) or the end of the line.
VENDOR = re.compile(r"\b(?:Vendor|Supplier)(?:\s+Name)?\s*:\s*(?P<value>.+?)(?=\s+[A-Za-z][\w.#]*\s*:|$)", _I)

AMOUNT_VALUE = r"\s*[:\-]?\s*(?P<value>(?:₹|rs\.?|inr)?\s?[0-9][0-9,]*(?:\.[0-9]+)?(?:/-)?)"
TOTALS_IN_PRIORITY = (   # the first label found wins; within a label, the last line (footers come last)
    re.compile(r"\bPO\s+Total\b" + AMOUNT_VALUE, _I),
    re.compile(r"\bGrand\s+Total\b" + AMOUNT_VALUE, _I),
    re.compile(r"\bTotal\s+Amount\b" + AMOUNT_VALUE, _I),
    re.compile(r"(?<!Sub )(?<!Sub-)\bTotal\b" + AMOUNT_VALUE, _I),   # never "Sub Total"
)


# --- Step 1: get the text and decide whether it is readable -----------------------------------------

def read_text(data: bytes) -> tuple[str, float]:
    """All pages' text, and the largest share of a page covered by images (0 to 1)."""
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            texts, coverage = [], 0.0
            for page in pdf.pages[:MAX_PAGES]:
                texts.append(page.extract_text() or "")
                area = page.width * page.height
                covered = sum((im["x1"] - im["x0"]) * (im["bottom"] - im["top"]) for im in page.images)
                coverage = max(coverage, min(covered / area, 1.0) if area else 0.0)
    except Exception as exc:  # pdfminer raises many different errors for damaged or encrypted files
        raise UnreadablePDF(f"{type(exc).__name__}: {exc}") from exc
    return "\n".join(texts), coverage


def unreadable_reason(text: str, image_coverage: float) -> str | None:
    """None if the text layer looks like a real PO's text. Otherwise why not:
    'not_a_po' (real text, but not a PO's words), or 'scanned', 'garbled', 'no_text' (no usable text)."""
    visible = [c for c in text if not c.isspace()]
    ordinary_share = sum(c in ORDINARY_CHARS for c in visible) / len(visible) if visible else 0.0
    anchors = sum(1 for pattern in ANCHORS if pattern.search(text))
    if len(visible) >= MIN_TEXT_CHARS and ordinary_share >= MIN_SENSIBLE_SHARE:
        return None if anchors >= MIN_ANCHOR_WORDS else "not_a_po"
    if image_coverage >= SCAN_IMAGE_COVERAGE:
        return "scanned"
    return "no_text" if len(visible) < MIN_TEXT_CHARS else "garbled"


# --- Step 2: find the fields -------------------------------------------------------------------------

def _parsed(text: str | None, parse):
    """Run a parser, turning "can't read this" into a blank instead of a guess."""
    try:
        return parse(text)
    except ParseError:
        return None


def find_po_number(lines: list[str]) -> str | None:
    for line in lines:
        for match in PO_NUMBER.finditer(line):
            value = match.group("value").rstrip(".")
            if any(ch.isdigit() for ch in value):   # "Quote PO number on all invoices" gives "on": not one
                return value.upper()
    return None


def find_date(lines: list[str]) -> date | None:
    for line in lines:
        match = PO_DATE.search(line)
        if match:   # the first labelled date decides; if it can't be read, it stays blank (no fallback)
            return _parsed(match.group("value"), parse_date)
    return None


def find_vendor(lines: list[str]) -> str | None:
    for line in lines:
        match = VENDOR.search(line)
        if match and any(ch.isalpha() for ch in match.group("value")):
            return match.group("value").strip()
    return None


def find_total(lines: list[str]) -> Decimal | None:
    for pattern in TOTALS_IN_PRIORITY:
        matches = [m for line in lines for m in pattern.finditer(line)]
        if matches:
            return _parsed(matches[-1].group("value"), parse_money)
    return None


def tokens_of(line: str) -> list[str]:
    """Split on spaces, joining a lone currency word to the number after it: 'INR', '120.00' -> 'INR 120.00'."""
    tokens: list[str] = []
    for word in line.split():
        if tokens and CURRENCY_ONLY.fullmatch(tokens[-1]) and word[:1].isdigit():
            tokens[-1] = f"{tokens[-1]} {word}"
        else:
            tokens.append(word)
    return tokens


def is_number(token: str) -> bool:
    return bool(NUMBER_TOKEN.fullmatch(token))


def parse_item_row(line: str) -> dict | None:
    """'MC-001 Body Wash 200ml 500 ₹120.00 ₹60,000.00' -> a line item, or None if it isn't one.

    Read from the right: the last three number tokens are amount, unit price and quantity. Everything
    between the SKU and them is the description, so '250g', 'SPF50' and 'Pack of 6' stay in it."""
    tokens = tokens_of(line)
    start = 1 if len(tokens) > 1 and SERIAL.fullmatch(tokens[0]) and SKU.fullmatch(tokens[1]) else 0
    if len(tokens) < start + 4 or not SKU.fullmatch(tokens[start]):
        return None
    quantity, price, amount = tokens[-3:]
    if not (is_number(quantity) and is_number(price) and is_number(amount)):
        return None
    return {
        "sku": tokens[start],
        "description": " ".join(tokens[start + 1:-3]) or None,
        "quantity": _parsed(quantity, lambda t: parse_number(t, 3)),
        "unit_price": _parsed(price, lambda t: parse_money(t, 4)),
        "line_total": _parsed(amount, parse_money),
    }


def is_continuation(line: str) -> bool:
    """A wrapped description line: no SKU, fewer than three numbers, and not a label or a table header."""
    tokens = tokens_of(line)
    if not tokens or SKU.fullmatch(tokens[0]) or LABEL_COLON.search(line) or PAGE_FOOTER.match(line):
        return False
    if all(token.lower() in TABLE_HEADER_WORDS for token in tokens):   # header repeated on a new page
        return False
    return sum(is_number(token) for token in tokens) < 3


def find_line_items(lines: list[str]) -> list[dict]:
    items: list[dict] = []
    for line in lines:
        row = parse_item_row(line)
        if row:
            items.append(row)
        elif not items:
            continue                      # still above the table
        elif TOTAL_WORD.search(line):
            break                         # the footer: PO TOTAL, Sub Total, Grand Total...
        elif is_continuation(line):
            previous = items[-1]["description"]
            items[-1]["description"] = f"{previous} {line.strip()}" if previous else line.strip()
    return items


def parse_po_text(text: str) -> dict:
    lines = text.splitlines()
    return {
        "po_number": find_po_number(lines),
        "po_date": find_date(lines),
        "vendor_name": find_vendor(lines),
        "document_total": find_total(lines),
        "line_items": find_line_items(lines),
    }


# --- Putting it together ---------------------------------------------------------------------------

EMPTY = {"po_number": None, "po_date": None, "vendor_name": None, "document_total": None, "line_items": []}
FIELD_NAMES = (("po_number", "PO number"), ("po_date", "PO date"), ("vendor_name", "vendor"),
               ("document_total", "PO total"))


def extract_po(data: bytes) -> dict:
    """Everything we could read from the PDF, as Python values (str / date / Decimal), plus
    extraction_method ('text_layer' or 'manual'), a note for the user and a detail line.
    Raises UnreadablePDF if the file can't be opened at all."""
    text, image_coverage = read_text(data)
    reason = unreadable_reason(text, image_coverage)
    if reason:
        return manual(reason)

    found = parse_po_text(text)
    if all(found[key] is None for key, _ in FIELD_NAMES) and not found["line_items"]:
        # The PO words were there (a CV has "Date of birth", "Total experience"), but not one field was
        # found: this is not a PO either, and "Filled in from the PDF" would be untrue.
        return manual("not_a_po")
    missing = [label for key, label in FIELD_NAMES if found[key] is None]
    if not found["line_items"]:
        missing.append("line items")
    detail = f"Couldn't find: {', '.join(missing)}." if missing else None
    return {**found, "extraction_method": "text_layer", "reason": None, "note": READ_NOTE, "detail": detail}


def manual(reason: str) -> dict:
    """A blank result for the user to type in, with the note that says why."""
    note = NOT_A_PO_NOTE if reason == "not_a_po" else UNREADABLE_NOTE
    return {**EMPTY, "line_items": [], "extraction_method": "manual", "reason": reason, "note": note,
            "detail": REASONS.get(reason)}


def as_json(result: dict) -> dict:
    """The brief's output shape, with money as strings and the date as ISO (JSON never carries a float)."""
    lines = result["line_items"]
    return {
        "po_number": result["po_number"],
        "po_date": result["po_date"].isoformat() if result["po_date"] else None,
        "vendor_name": result["vendor_name"],
        "line_items": [
            {"sku": line["sku"], "description": line["description"],
             "quantity": decimal_text(line["quantity"]), "unit_price": decimal_text(line["unit_price"], 2),
             "line_total": decimal_text(line["line_total"], 2)}
            for line in lines
        ],
        "document_total": decimal_text(result["document_total"], 2),
        **totals_summary(result, lines),
        "extraction_method": result["extraction_method"],
    }
