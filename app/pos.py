"""/api/pos routes. Each one: who is calling (auth) -> may they (permissions) -> SQL + history -> commit."""
import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from app import db, permissions, storage
from app.auth import User, current_user

log = logging.getLogger("app.pos")
router = APIRouter(prefix="/api")

STATUSES = ("DRAFT", "SUBMITTED", "APPROVED", "REJECTED")

MAX_PDF_BYTES = 5 * 1024 * 1024                 # 5 MB, from the brief
MAX_BODY_BYTES = MAX_PDF_BYTES + 64 * 1024      # plus room for the multipart wrapping around the file
TOO_LARGE = "The PDF is larger than 5 MB."
NO_FILE = "Choose a PDF file to upload (multipart/form-data, field name 'file')."
NOT_A_PDF = "That file isn't a PDF."

PO_SELECT = """
    SELECT po.*, u.username AS created_by_username
      FROM purchase_orders po JOIN users u ON u.id = po.created_by
"""


# --- JSON shapes (money as strings, dates as ISO) -------------------------------------------------

def po_json(po: dict) -> dict:
    return {
        "id": po["id"],
        "po_number": po["po_number"],
        "po_date": po["po_date"].isoformat() if po["po_date"] else None,
        "vendor_name": po["vendor_name"],
        "document_total": str(po["document_total"]) if po["document_total"] is not None else None,
        "status": po["status"],
        "created_by": po["created_by"],
        "created_by_username": po["created_by_username"],
        "extraction_method": po["extraction_method"],
        "pdf_filename": po["pdf_filename"],
        "created_at": po["created_at"].isoformat(),
        "updated_at": po["updated_at"].isoformat(),
    }


def history_json(entry: dict) -> dict:
    return {
        "action": entry["action"],
        "actor": entry["actor"],
        "from_status": entry["from_status"],
        "to_status": entry["to_status"],
        "remark": entry["remark"],
        "at": entry["created_at"].isoformat(),
    }


def load_po(conn, po_id: int) -> dict | None:
    return conn.execute(PO_SELECT + " WHERE po.id = %s", (po_id,)).fetchone()


# --- Upload ---------------------------------------------------------------------------------------

class BodyTooLarge(Exception):
    pass


async def read_limited(request: Request):
    """The request body chunk by chunk, stopping as soon as it passes MAX_BODY_BYTES. An oversized upload
    is refused while it is being read, before it's fully received or stored anywhere."""
    received = 0
    async for chunk in request.stream():
        received += len(chunk)
        if received > MAX_BODY_BYTES:
            raise BodyTooLarge
        yield chunk


def clean_filename(name: str | None) -> str:
    """Only for display; the stored object gets a random name. Drop any folder part a browser sends."""
    name = (name or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    return name[:200] or "upload.pdf"


@router.post("/pos", status_code=201)
async def upload_po(request: Request, user: User = Depends(current_user)):
    """Order of checks: 401 (current_user) -> 403 -> 413 -> 415 -> 422 -> 502.
    This route is async only so it can read the upload as a stream. The database and storage calls
    block, so they run in a worker thread (run_in_threadpool) instead of stalling the server."""
    permissions.require_creator(user)

    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > MAX_BODY_BYTES:
        raise HTTPException(status_code=413, detail=TOO_LARGE)  # refused without reading the body

    if not request.headers.get("content-type", "").startswith("multipart/form-data"):
        raise HTTPException(status_code=422, detail=NO_FILE)  # the parser would crash without this header
    try:
        form = await MultiPartParser(request.headers, read_limited(request), max_files=1, max_fields=10).parse()
    except BodyTooLarge:
        raise HTTPException(status_code=413, detail=TOO_LARGE)
    except MultiPartException:  # not multipart, or broken multipart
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

    po = await run_in_threadpool(create_draft, user, filename, data)
    return po_json(po)


def create_draft(user: User, filename: str, data: bytes) -> dict:
    """INSERT the PO and its CREATE history entry, upload the PDF, then COMMIT, all in one transaction.
    If the upload fails, the INSERTs are rolled back, so there is never a PO without its PDF."""
    key = storage.new_key()
    uploaded = False
    try:
        with db.connect() as conn:  # the transaction commits when this block ends without an error
            po_id = conn.execute(
                "INSERT INTO purchase_orders (created_by, extraction_method, pdf_path, pdf_filename)"
                " VALUES (%s, 'manual', %s, %s) RETURNING id",
                (user.id, key, filename),
            ).fetchone()["id"]
            conn.execute(
                "INSERT INTO po_actions (po_id, actor_id, action, to_status, remark)"
                " VALUES (%s, %s, 'CREATE', 'DRAFT', %s)",
                (po_id, user.id, f"Uploaded {filename}"),
            )
            storage.upload(key, data)
            uploaded = True
            po = load_po(conn, po_id)
    except storage.StorageError:
        raise HTTPException(status_code=502, detail="We couldn't save the PDF just now, so nothing was "
                                                     "created. Please try again in a minute.")
    except Exception:
        if uploaded:  # the COMMIT failed after the upload: remove the file so it isn't orphaned
            storage.delete_quietly(key)
        raise
    log.info("PO %s created by user %s from %s (%d bytes)", po_id, user.id, filename, len(data))
    return po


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
        history = conn.execute(
            "SELECT a.*, u.username AS actor FROM po_actions a JOIN users u ON u.id = a.actor_id"
            " WHERE a.po_id = %s ORDER BY a.id",
            (po_id,),
        ).fetchall()
    return {**po_json(po), "history": [history_json(entry) for entry in history]}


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
