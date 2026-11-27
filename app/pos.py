"""/api/pos routes. Each one: who is calling (auth) -> may they (permissions) -> read input -> SQL + history.

Every change to a PO runs in one transaction that starts by locking the PO row (SELECT ... FOR UPDATE).
Two people acting on the same PO at once are therefore served one after the other: the second sees what
the first did (e.g. the PO is already APPROVED) and is refused with 409.
"""
import json
import logging

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser
from starlette.requests import ClientDisconnect

from app import checks, db, extract, permissions, storage
from app.auth import User, current_user
from app.parse import ParseError, decimal_text, parse_date, parse_money, parse_number

log = logging.getLogger("app.pos")
router = APIRouter(prefix="/api")

STATUSES = ("DRAFT", "SUBMITTED", "APPROVED", "REJECTED")

MAX_PDF_BYTES = 5 * 1024 * 1024                 # 5 MB, from the brief
MAX_BODY_BYTES = MAX_PDF_BYTES + 64 * 1024      # plus room for the multipart wrapping around the file
MAX_JSON_BYTES = 1024 * 1024                    # a PO edit is a few KB; refuse anything absurd
TOO_LARGE = "The PDF is larger than 5 MB."
NO_FILE = "Choose a PDF file to upload (multipart/form-data, field name 'file')."
NOT_A_PDF = "That file isn't a PDF."

PO_SELECT = """
    SELECT po.*, u.username AS created_by_username
      FROM purchase_orders po JOIN users u ON u.id = po.created_by
"""


class IssuesError(Exception):
    """A 422 listing every problem: {"error": message, "issues": [{"field", "level", "message"}, ...]}.
    Answered by the handler in app/main.py."""

    def __init__(self, message: str, issues: list[dict]):
        super().__init__(message)
        self.message, self.issues = message, issues


# --- Loading and JSON shapes (money as strings, dates as ISO) -------------------------------------

def load_po(conn, po_id: int) -> dict | None:
    return conn.execute(PO_SELECT + " WHERE po.id = %s", (po_id,)).fetchone()


def lock_po(conn, po_id: int) -> dict | None:
    """Load the PO and lock its row until this transaction ends; anyone else changing it waits."""
    return conn.execute(PO_SELECT + " WHERE po.id = %s FOR UPDATE OF po", (po_id,)).fetchone()


def load_lines(conn, po_id: int) -> list[dict]:
    return conn.execute("SELECT * FROM line_items WHERE po_id = %s ORDER BY line_no", (po_id,)).fetchall()


def load_history(conn, po_id: int) -> list[dict]:
    return conn.execute(
        "SELECT a.*, u.username AS actor FROM po_actions a JOIN users u ON u.id = a.actor_id"
        " WHERE a.po_id = %s ORDER BY a.id",
        (po_id,),
    ).fetchall()


def po_json(po: dict) -> dict:
    return {
        "id": po["id"],
        "po_number": po["po_number"],
        "po_date": po["po_date"].isoformat() if po["po_date"] else None,
        "vendor_name": po["vendor_name"],
        "document_total": decimal_text(po["document_total"], 2),
        "status": po["status"],
        "created_by": po["created_by"],
        "created_by_username": po["created_by_username"],
        "extraction_method": po["extraction_method"],
        "pdf_filename": po["pdf_filename"],
        "created_at": po["created_at"].isoformat(),
        "updated_at": po["updated_at"].isoformat(),
    }


def line_json(line: dict) -> dict:
    return {
        "line_no": line["line_no"],
        "sku": line["sku"],
        "description": line["description"],
        "quantity": decimal_text(line["quantity"]),
        "unit_price": decimal_text(line["unit_price"], 2),
        "line_total": decimal_text(line["line_total"], 2),
    }


def history_json(entry: dict) -> dict:
    return {
        "action": entry["action"],
        "actor": entry["actor"],
        "from_status": entry["from_status"],
        "to_status": entry["to_status"],
        "remark": entry["remark"],
        "at": entry["created_at"].isoformat(),  # database server time
    }


def po_detail(conn, po: dict, user: User) -> dict:
    """Everything the PO page shows: header, lines, check results, history, and allowed actions."""
    lines = load_lines(conn, po["id"])
    return {
        **po_json(po),
        "lines": [line_json(line) for line in lines],
        "checks": checks.run_checks(po, lines),
        **checks.totals_summary(po, lines),
        "history": [history_json(entry) for entry in load_history(conn, po["id"])],
        "allowed_actions": permissions.allowed_actions(user, po),
    }


# --- Reading request bodies -----------------------------------------------------------------------

class BodyTooLarge(Exception):
    pass


async def read_limited(request: Request, limit: int):
    """The request body chunk by chunk, stopping as soon as it passes `limit` bytes. An oversized body
    is refused while it is being read, before it's fully received or stored anywhere."""
    received = 0
    async for chunk in request.stream():
        received += len(chunk)
        if received > limit:
            raise BodyTooLarge
        yield chunk


INVALID_JSON = object()  # marker: the body was not valid JSON


async def json_body(request: Request):
    """The JSON body, for routes that declare it AFTER current_user: FastAPI runs dependencies in order,
    so the login check (401) always comes first. Broken JSON is not refused here; the route refuses it
    (422) only after its permission checks, so it can never hide a 404 or 403."""
    chunks = []
    try:
        async for chunk in read_limited(request, MAX_JSON_BYTES):
            chunks.append(chunk)
    except BodyTooLarge:
        raise HTTPException(status_code=413, detail="That request is too large.")
    raw = b"".join(chunks)
    if not raw.strip():
        return None
    try:
        return json.loads(raw)
    except ValueError:
        return INVALID_JSON


def require_object(body) -> dict:
    if body is None:
        return {}
    if body is INVALID_JSON or not isinstance(body, dict):
        raise IssuesError("Send a JSON object.", [checks.issue("body", "The request body isn't a JSON object.")])
    return body


def optional_text(body, field: str) -> str | None:
    """A free-text field such as a remark: a string or absent, stripped; blank becomes None."""
    value = require_object(body).get(field)
    if value is None:
        return None
    if not isinstance(value, str):
        raise IssuesError(f"{field} must be text.", [checks.issue(field, f"{field} must be text.")])
    return value.strip() or None


# Largest values the database columns can hold (numeric(precision, scale)).
LIMITS = {
    "document_total": 10 ** 12,   # numeric(14,2)
    "line_total": 10 ** 12,       # numeric(14,2)
    "unit_price": 10 ** 10,       # numeric(14,4)
    "quantity": 10 ** 9,          # numeric(12,3)
}
TEXT_LIMITS = {"po_number": 50, "vendor_name": 200, "sku": 50, "description": 500}
MAX_LINES = 200


def read_po_body(body) -> tuple[dict, list[dict]]:
    """Turn a PUT body into database values, or raise IssuesError (422) naming every field that couldn't
    be read. Values must be JSON strings (or null): money and dates go through app/parse.py, so a
    float never enters the system. A missing key means blank, and `lines` replaces all line items."""
    body = require_object(body)
    issues = []

    def text(source: dict, key: str, field: str) -> str | None:
        value = source.get(key)
        if value is not None and not isinstance(value, str):
            issues.append(checks.issue(field, "Must be text (a JSON string)."))
            return None
        value = (value or "").strip()
        if len(value) > TEXT_LIMITS[key]:
            issues.append(checks.issue(field, f"Too long (at most {TEXT_LIMITS[key]} characters)."))
        return value or None

    def parsed(source: dict, key: str, field: str, parse, positive=False):
        value = source.get(key)
        if value is not None and not isinstance(value, str):
            issues.append(checks.issue(field, "Must be text (a JSON string), e.g. \"1,24,500.00\"."))
            return None
        try:
            result = parse(value)
        except ParseError as exc:
            issues.append(checks.issue(field, str(exc)))
            return None
        if result is not None and key in LIMITS and result >= LIMITS[key]:
            issues.append(checks.issue(field, "That number is too large."))
        elif result is not None and positive and result <= 0:
            # The database refuses these too; say so here instead of failing with a 500.
            issues.append(checks.issue(field, "Must be greater than 0."))
        return result

    header = {
        "po_number": (text(body, "po_number", "po_number") or "").upper() or None,
        "po_date": parsed(body, "po_date", "po_date", parse_date),
        "vendor_name": text(body, "vendor_name", "vendor_name"),
        "document_total": parsed(body, "document_total", "document_total", parse_money),
    }

    raw_lines = body.get("lines") or []
    if not isinstance(raw_lines, list) or len(raw_lines) > MAX_LINES:
        issues.append(checks.issue("lines", f"lines must be a list of at most {MAX_LINES} line items."))
        raw_lines = []
    lines = []
    for i, raw in enumerate(raw_lines):
        if not isinstance(raw, dict):
            issues.append(checks.issue(f"lines.{i}", "Each line item must be a JSON object."))
            continue
        line = {
            "sku": text(raw, "sku", f"lines.{i}.sku"),
            "description": text(raw, "description", f"lines.{i}.description"),
            "quantity": parsed(raw, "quantity", f"lines.{i}.quantity", lambda v: parse_number(v, 3), positive=True),
            "unit_price": parsed(raw, "unit_price", f"lines.{i}.unit_price", lambda v: parse_money(v, 4), positive=True),
            "line_total": parsed(raw, "line_total", f"lines.{i}.line_total", parse_money),
        }
        if any(value is not None for value in line.values()):  # skip a completely empty row
            lines.append(line)

    if issues:
        raise IssuesError("Some values couldn't be read. Nothing was saved.", issues)
    return header, lines


# --- Upload ---------------------------------------------------------------------------------------

async def discard_body(request: Request) -> None:
    """Read and throw away (at most 5 MB of) an upload we are refusing before looking at it.
    If the server answers while the browser is still sending, it closes the connection with data unread,
    and the browser may report "connection reset" instead of showing our 401/403/413. Bodies over the
    limit still can't be fully drained; the upload page refuses those files before sending them."""
    try:
        async for _ in read_limited(request, MAX_BODY_BYTES):
            pass
    except (BodyTooLarge, ClientDisconnect):
        pass


def clean_filename(name: str | None) -> str:
    """Only for display; the stored object gets a random name. Drop any folder part a browser sends."""
    name = (name or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    return name[:200] or "upload.pdf"


@router.post("/pos", status_code=201)
async def upload_po(request: Request):
    """Order of checks: 401 (current_user) -> 403 -> 413 -> 415 -> 422 -> 502.
    This route is async only so it can read the upload as a stream. The database and storage calls
    block, so they run in a worker thread (run_in_threadpool) instead of stalling the server."""
    try:
        # The same current_user as everywhere else, called here rather than as a dependency so that a
        # 401 also goes through the discard_body() below.
        user = await run_in_threadpool(current_user, request)
        permissions.require_creator(user)
        declared = request.headers.get("content-length", "")
        if declared.isdigit() and int(declared) > MAX_BODY_BYTES:
            raise HTTPException(status_code=413, detail=TOO_LARGE)
        if not request.headers.get("content-type", "").startswith("multipart/form-data"):
            raise HTTPException(status_code=422, detail=NO_FILE)  # the parser would crash without this header
    except HTTPException:
        await discard_body(request)
        raise

    try:
        stream = read_limited(request, MAX_BODY_BYTES)
        form = await MultiPartParser(request.headers, stream, max_files=1, max_fields=10).parse()
    except BodyTooLarge:
        raise HTTPException(status_code=413, detail=TOO_LARGE)
    except MultiPartException:  # broken multipart
        raise HTTPException(status_code=422, detail=NO_FILE)
    try:
        upload = form.get("file")
        if not isinstance(upload, UploadFile):
            raise HTTPException(status_code=422, detail=NO_FILE)
        data = await upload.read()
        filename = clean_filename(upload.filename)
    finally:
        await form.close()  # deletes any temporary file the parser created

    if len(data) > MAX_PDF_BYTES:
        raise HTTPException(status_code=413, detail=TOO_LARGE)
    if not data.startswith(b"%PDF-"):  # every PDF starts with these bytes, whatever its name says
        raise HTTPException(status_code=415, detail=NOT_A_PDF)

    try:
        extraction = await run_in_threadpool(extract.extract_po, data)  # CPU work: keep it off the event loop
    except extract.UnreadablePDF as exc:
        log.info("Upload refused, can't open as a PDF: %s", exc)
        raise HTTPException(status_code=422, detail="This file couldn't be opened as a PDF. "
                                                    "It may be damaged or password-protected.")
    return await run_in_threadpool(create_draft, user, filename, data, extraction)


def fit_for_database(found: dict) -> tuple[dict, list[dict]]:
    """Extracted values the database would refuse become blanks, which the checks then flag: the same
    limits PUT enforces with a 422 (positive quantity and price, sizes that fit the columns)."""
    def number(value, key: str, positive: bool = False):
        if value is None or value >= LIMITS[key] or (positive and value <= 0):
            return None
        return value

    def text(value, key: str):
        return value if value and len(value) <= TEXT_LIMITS[key] else None

    header = {
        "po_number": text(found["po_number"], "po_number"),
        "po_date": found["po_date"],
        "vendor_name": text(found["vendor_name"], "vendor_name"),
        "document_total": number(found["document_total"], "document_total"),
    }
    lines = [{
        "sku": text(line["sku"], "sku"),
        "description": text(line["description"], "description"),
        "quantity": number(line["quantity"], "quantity", positive=True),
        "unit_price": number(line["unit_price"], "unit_price", positive=True),
        "line_total": number(line["line_total"], "line_total"),
    } for line in found["line_items"]]
    return header, lines


def insert_lines(conn, po_id: int, lines: list[dict]) -> None:
    for line_no, line in enumerate(lines, start=1):
        conn.execute(
            "INSERT INTO line_items (po_id, line_no, sku, description, quantity, unit_price, line_total)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (po_id, line_no, line["sku"], line["description"], line["quantity"], line["unit_price"],
             line["line_total"]),
        )


def duplicate_number(exc: psycopg.errors.UniqueViolation, po_number: str | None) -> HTTPException:
    """409 for a PO number that exists, whoever created it. Only the number: never who has it or what that
    PO contains. Any other unique violation is not ours to explain, so it is re-raised."""
    if exc.diag.constraint_name != "po_number_unique":
        raise exc
    return HTTPException(status_code=409, detail=f"PO number {po_number} already exists.")


def create_draft(user: User, filename: str, data: bytes, extraction: dict) -> dict:
    """INSERT the PO, its line items and its CREATE history entry, upload the PDF, then COMMIT, all in one
    transaction. A duplicate PO number fails at the INSERT, before anything is stored. If the upload
    fails, the INSERTs are rolled back, so there is never a PO without its PDF."""
    header, lines = fit_for_database(extraction)
    method = extraction["extraction_method"]
    if method == "text_layer":
        how = "read from its text layer"
    elif extraction["reason"] == "not_a_po":
        how = "its text doesn't look like a PO, so nothing was filled in"
    else:
        how = f"not readable ({extraction['reason']})"
    key = storage.new_key()
    uploaded = False
    try:
        with db.connect() as conn:  # the transaction commits when this block ends without an error
            try:
                po_id = conn.execute(
                    "INSERT INTO purchase_orders (po_number, po_date, vendor_name, document_total, created_by,"
                    " extraction_method, pdf_path, pdf_filename) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                    (header["po_number"], header["po_date"], header["vendor_name"], header["document_total"],
                     user.id, method, key, filename),
                ).fetchone()["id"]
            except psycopg.errors.UniqueViolation as exc:
                raise duplicate_number(exc, header["po_number"])
            insert_lines(conn, po_id, lines)
            conn.execute(
                "INSERT INTO po_actions (po_id, actor_id, action, to_status, remark)"
                " VALUES (%s, %s, 'CREATE', 'DRAFT', %s)",
                (po_id, user.id, f"Uploaded {filename}, {how}"),
            )
            storage.upload(key, data)
            uploaded = True
            detail = po_detail(conn, load_po(conn, po_id), user)
    except storage.StorageError:
        raise HTTPException(status_code=502, detail="We couldn't save the PDF just now, so nothing was "
                                                     "created. Please try again in a minute.")
    except Exception:
        if uploaded:  # the COMMIT failed after the upload: remove the file so it isn't orphaned
            storage.delete_quietly(key)
        raise
    log.info("PO %s created by user %s from %s (%d bytes, %s, %d lines)", po_id, user.id, filename, len(data),
             how, len(lines))
    return {**detail, "extraction_note": extraction["note"], "extraction_detail": extraction["detail"]}


# --- Reading --------------------------------------------------------------------------------------

@router.get("/pos")
def list_pos(status: str | None = None, user: User = Depends(current_user)):
    if status is not None and status not in STATUSES:
        raise HTTPException(status_code=422, detail=f"status must be one of {', '.join(STATUSES)}.")
    where, params = permissions.visible_sql(user)
    sql = PO_SELECT + f" WHERE {where}"
    if status:
        sql += " AND po.status = %s"
        params += (status,)
    with db.connect() as conn:
        rows = conn.execute(sql + " ORDER BY po.id DESC", params).fetchall()
    return [po_json(row) for row in rows]


@router.get("/pos/{po_id}")
def get_po(po_id: int, user: User = Depends(current_user)):
    with db.connect() as conn:
        po = load_po(conn, po_id)
        permissions.require_view(user, po)
        return po_detail(conn, po, user)


@router.get("/pos/{po_id}/pdf")
def open_pdf(po_id: int, user: User = Depends(current_user)):
    """302 to a 60-second signed link. The link is created only after the permission check passes."""
    with db.connect() as conn:
        po = load_po(conn, po_id)
    permissions.require_view(user, po)
    try:
        url = storage.signed_url(po["pdf_path"])
    except storage.StorageError:
        raise HTTPException(status_code=502, detail="We couldn't open the PDF just now. Please try again.")
    log.info("PDF of PO %s opened by user %s", po_id, user.id)
    return RedirectResponse(url, status_code=302, headers={"Cache-Control": "no-store"})


# --- Editing --------------------------------------------------------------------------------------

@router.put("/pos/{po_id}")
def edit_po(po_id: int, user: User = Depends(current_user), body=Depends(json_body)):
    """Replace the header and all line items. 401 -> 404 -> 403 -> 409 locked -> 422 unreadable value
    -> 409 duplicate PO number. The check results come back as information; submit enforces them."""
    with db.connect() as conn:
        po = lock_po(conn, po_id)
        permissions.check("edit", user, po)
        header, lines = read_po_body(body)
        try:
            conn.execute(
                "UPDATE purchase_orders SET po_number = %s, po_date = %s, vendor_name = %s,"
                " document_total = %s, updated_at = now() WHERE id = %s",
                (header["po_number"], header["po_date"], header["vendor_name"], header["document_total"], po_id),
            )
        except psycopg.errors.UniqueViolation as exc:
            raise duplicate_number(exc, header["po_number"])
        conn.execute("DELETE FROM line_items WHERE po_id = %s", (po_id,))
        insert_lines(conn, po_id, lines)
        log.info("PO %s edited by user %s (%d lines)", po_id, user.id, len(lines))
        return po_detail(conn, load_po(conn, po_id), user)


# --- Status changes: submit / resubmit, approve, reject -------------------------------------------

def record_transition(conn, po: dict, user: User, action: str, to_status: str, remark: str | None) -> None:
    """Change the status and write the history entry, in the caller's transaction. The row is already
    locked; `AND status = ...` is a second guard, so the UPDATE can only succeed from the status we
    checked."""
    updated = conn.execute(
        "UPDATE purchase_orders SET status = %s, updated_at = now() WHERE id = %s AND status = %s",
        (to_status, po["id"], po["status"]),
    ).rowcount
    if updated != 1:
        raise permissions.Denied(409, "This PO was changed by someone else just now. Reload and try again.")
    conn.execute(
        "INSERT INTO po_actions (po_id, actor_id, action, from_status, to_status, remark)"
        " VALUES (%s, %s, %s, %s, %s, %s)",
        (po["id"], user.id, action, po["status"], to_status, remark),
    )
    log.info("PO %s %s by user %s (%s -> %s)", po["id"], action, user.id, po["status"], to_status)


@router.post("/pos/{po_id}/submit")
def submit_po(po_id: int, user: User = Depends(current_user), body=Depends(json_body)):
    """DRAFT -> SUBMITTED, or REJECTED -> SUBMITTED (logged as RESUBMIT). The checks run again here, on
    what is stored in the database, whatever the browser showed or sent."""
    with db.connect() as conn:
        po = lock_po(conn, po_id)
        permissions.check("submit", user, po)
        remark = optional_text(body, "remark")
        issues = checks.run_checks(po, load_lines(conn, po_id))
        if checks.has_errors(issues):
            raise IssuesError("This PO can't be submitted until these are fixed.", issues)
        action = "RESUBMIT" if po["status"] == "REJECTED" else "SUBMIT"
        record_transition(conn, po, user, action, "SUBMITTED", remark)
        return po_detail(conn, load_po(conn, po_id), user)


@router.post("/pos/{po_id}/approve")
def approve_po(po_id: int, user: User = Depends(current_user), body=Depends(json_body)):
    with db.connect() as conn:
        po = lock_po(conn, po_id)  # a second approver waits here until the first one commits
        permissions.check("approve", user, po)
        remark = optional_text(body, "remark")
        record_transition(conn, po, user, "APPROVE", "APPROVED", remark)
        return po_detail(conn, load_po(conn, po_id), user)


@router.post("/pos/{po_id}/reject")
def reject_po(po_id: int, user: User = Depends(current_user), body=Depends(json_body)):
    with db.connect() as conn:
        po = lock_po(conn, po_id)
        permissions.check("reject", user, po)
        reason = optional_text(body, "reason")  # stripped; blank or only spaces becomes None
        if reason is None:
            raise IssuesError("A reason is required to reject a PO.",
                              [checks.issue("reason", "Say why the PO is rejected.")])
        record_transition(conn, po, user, "REJECT", "REJECTED", reason)
        return po_detail(conn, load_po(conn, po_id), user)
