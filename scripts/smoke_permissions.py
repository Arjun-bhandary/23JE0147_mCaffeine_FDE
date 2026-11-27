"""Permission and workflow checks over real HTTP, against a local server or the live URL:

    .venv/bin/python scripts/smoke_permissions.py http://127.0.0.1:8000
    .venv/bin/python scripts/smoke_permissions.py https://<service>.onrender.com

Logs in as the four demo users (SEED_PASSWORD from the environment or .env; never printed). It creates its
own POs, uploading SAMPLE and then PUTting PO numbers like SMOKE-<run>-<n>, so it can run again.
Those POs stay in the database (history is append-only) until scripts/init_db.py --reset.

Prints one row per case (case | expected | actual) and exits 1 if any case doesn't match.
Standard library only.
"""
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from smoke_auth import Browser  # same folder; also loads .env

ROOT = Path(__file__).resolve().parent.parent
# sample_4 is unreadable, so it always uploads as a blank manual DRAFT and never collides on a PO number.
SAMPLE = ROOT / "samples" / "sample_4_garbled.pdf"
RUN = time.strftime("%m%d%H%M%S")
NO_SUCH_PO = 999_999_999

rows: list[tuple[str, str, str, bool]] = []


def expect(case: str, expected, actual, ok: bool | None = None) -> None:
    rows.append((case, str(expected), str(actual), actual == expected if ok is None else ok))


# --- HTTP helpers ---------------------------------------------------------------------------------

def send(browser: Browser, method: str, path: str, data: bytes | None, content_type: str | None):
    request = urllib.request.Request(browser.base_url + path, data=data, method=method)
    if content_type:
        request.add_header("Content-Type", content_type)
    try:
        with browser.opener.open(request, timeout=120) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as error:
        status = error.code
        try:
            raw = error.read()
        except ConnectionError:
            # The server refused before reading our upload (e.g. 401) and closed the connection. The status
            # line already arrived; only the rest of the reply was cut off.
            raw = b""
    try:
        return status, json.loads(raw) if raw else None
    except ValueError:
        return status, raw[:200]


def upload(browser: Browser):
    boundary = uuid.uuid4().hex
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{SAMPLE.name}\"\r\n"
            "Content-Type: application/pdf\r\n\r\n").encode() + SAMPLE.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    return send(browser, "POST", "/api/pos", body, f"multipart/form-data; boundary={boundary}")


def po_body(number: str, total: str = "200.00", with_lines: bool = True) -> dict:
    lines = [{"sku": "SM-001", "description": "Smoke test item", "quantity": "2",
              "unit_price": "100.00", "line_total": "200.00"}] if with_lines else []
    return {"po_number": number, "po_date": "15-11-2026", "vendor_name": "Smoke Test Vendor",
            "document_total": total, "lines": lines}


def new_po(browser: Browser, who: str, n: int, **body_options) -> tuple[int, str, dict]:
    """Upload + PUT a valid PO. Returns (id, po_number, detail)."""
    status, po = upload(browser)
    expect(f"{who} uploads a PDF", 201, status)
    if status != 201:
        finish()
    number = f"SMOKE-{RUN}-{n}"
    status, detail = browser.call("PUT", f"/api/pos/{po['id']}", po_body(number, **body_options))
    expect(f"{who} PUTs header + lines ({number})", 200, status)
    return po["id"], number, detail


def status_of(result) -> int:
    return result[0]


def finish() -> None:
    width = max(len(case) for case, *_ in rows)
    print(f"{'':4}  {'case':<{width}}  {'expected':<34}  actual")
    for case, expected, actual, ok in rows:
        print(f"{'PASS' if ok else 'FAIL'}  {case:<{width}}  {expected:<34}  {actual}")
    failed = [r for r in rows if not r[3]]
    print(f"\n{len(rows) - len(failed)} passed, {len(failed)} failed")
    sys.exit(1 if failed else 0)


def main() -> None:
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    base = sys.argv[1]
    password = os.environ.get("SEED_PASSWORD", "")
    if not password:
        sys.exit("SEED_PASSWORD is not set")
    users = {}
    for username in ("creator1", "creator2", "approver1", "lead1"):
        users[username] = Browser(base)
        expect(f"{username} logs in", 200, status_of(users[username].login(username, password)))
    c1, c2, ap, lead = users["creator1"], users["creator2"], users["approver1"], users["lead1"]

    # --- 1. No cookie on every route -> 401 -------------------------------------------------------
    anonymous = Browser(base)
    for method, path in [("GET", "/api/me"), ("GET", "/api/pos"), ("GET", "/api/pos/1"),
                         ("PUT", "/api/pos/1"), ("POST", "/api/pos/1/submit"), ("POST", "/api/pos/1/approve"),
                         ("POST", "/api/pos/1/reject"), ("GET", "/api/pos/1/pdf")]:
        expect(f"no cookie: {method} {path}", 401, status_of(anonymous.call(method, path, {} if method != "GET" else None)))
    expect("no cookie: POST /api/pos (upload)", 401, status_of(upload(anonymous)))

    # --- 2. creator1's PO A: other people can't touch it while it's a DRAFT -------------------------
    a, a_number, a_detail = new_po(c1, "creator1", 1)
    expect("allowed_actions: creator1 on own DRAFT", ["edit", "submit"], a_detail.get("allowed_actions"))
    expect("creator2 GET creator1's PO", 404, status_of(c2.call("GET", f"/api/pos/{a}")))
    expect("creator2 PUT creator1's PO", 404, status_of(c2.call("PUT", f"/api/pos/{a}", po_body("X"))))
    expect("creator2 PUT creator1's PO, broken JSON body", 404,
           status_of(send(c2, "PUT", f"/api/pos/{a}", b"{not json", "application/json")))
    expect("creator2 submits creator1's PO", 404, status_of(c2.call("POST", f"/api/pos/{a}/submit", {})))
    expect("approver1 approves a DRAFT", 404, status_of(ap.call("POST", f"/api/pos/{a}/approve", {})))
    expect("creator1 approves own DRAFT", 403, status_of(c1.call("POST", f"/api/pos/{a}/approve", {})))
    status, body = c1.call("PUT", f"/api/pos/{a}", {**po_body(a_number), "po_date": "31-02-2026",
                                                     "document_total": "12,34,5"})
    expect("creator1 PUT unreadable date + total", (422, ["po_date", "document_total"]),
           (status, [i["field"] for i in (body or {}).get("issues", [])]))

    # --- 3. Submit, and what is locked while SUBMITTED ----------------------------------------------
    status, body = c1.call("POST", f"/api/pos/{a}/submit", {})
    expect("creator1 submits", (200, "SUBMITTED"), (status, (body or {}).get("status")))
    expect("creator1 PUT while SUBMITTED", 409, status_of(c1.call("PUT", f"/api/pos/{a}", po_body(a_number))))
    expect("creator1 PUT while SUBMITTED, broken JSON body", 409,
           status_of(send(c1, "PUT", f"/api/pos/{a}", b"{not json", "application/json")))
    expect("approver1 PUT (edit contents)", 403, status_of(ap.call("PUT", f"/api/pos/{a}", po_body(a_number))))
    expect("creator1 approves own SUBMITTED PO", 403, status_of(c1.call("POST", f"/api/pos/{a}/approve", {})))
    expect("creator2 approves creator1's SUBMITTED PO", 403, status_of(c2.call("POST", f"/api/pos/{a}/approve", {})))
    expect("creator2 rejects creator1's SUBMITTED PO", 403,
           status_of(c2.call("POST", f"/api/pos/{a}/reject", {"reason": "x"})))
    expect("allowed_actions: approver1 on SUBMITTED", ["approve", "reject"],
           ap.call("GET", f"/api/pos/{a}")[1].get("allowed_actions"))

    # --- 4. Reject -> edit -> resubmit -> approve, and history in order -----------------------------
    expect("approver1 rejects with '   '", 422, status_of(ap.call("POST", f"/api/pos/{a}/reject", {"reason": "   "})))
    expect("approver1 rejects with no reason", 422, status_of(ap.call("POST", f"/api/pos/{a}/reject", {})))
    reason = "Rate on line 1 looks wrong; please check with the vendor."
    status, body = ap.call("POST", f"/api/pos/{a}/reject", {"reason": reason})
    expect("approver1 rejects with a reason", (200, "REJECTED"), (status, (body or {}).get("status")))
    fixed = po_body(a_number, total="190.00")
    fixed["lines"][0].update(unit_price="95.00", line_total="190.00")
    status, body = c1.call("PUT", f"/api/pos/{a}", fixed)
    expect("creator1 edits the REJECTED PO", (200, "REJECTED"), (status, (body or {}).get("status")))
    status, body = c1.call("POST", f"/api/pos/{a}/submit", {"remark": "Rate corrected to Rs. 95"})
    expect("creator1 resubmits", (200, "SUBMITTED"), (status, (body or {}).get("status")))
    status, body = ap.call("POST", f"/api/pos/{a}/approve", {"remark": "OK"})
    expect("approver1 approves", (200, "APPROVED"), (status, (body or {}).get("status")))
    expect("approver1 approves again", 409, status_of(ap.call("POST", f"/api/pos/{a}/approve", {})))
    expect("lead1 rejects the APPROVED PO", 409, status_of(lead.call("POST", f"/api/pos/{a}/reject", {"reason": "x"})))
    expect("creator1 PUT on APPROVED", 409, status_of(c1.call("PUT", f"/api/pos/{a}", po_body(a_number))))
    history = c1.call("GET", f"/api/pos/{a}")[1]["history"]
    expect("history: actions in order",
           "CREATE SUBMIT REJECT RESUBMIT APPROVE", " ".join(h["action"] for h in history))
    expect("history: who did each",
           "creator1 creator1 approver1 creator1 approver1", " ".join(h["actor"] for h in history))
    expect("history: the reject reason is kept", reason, next(h["remark"] for h in history if h["action"] == "REJECT"))
    expect("history: every entry has a server time", True, all(h["at"] for h in history))

    # --- 5. lead1 (creator + approver) can't decide their own PO -------------------------------------
    b, _, _ = new_po(lead, "lead1", 2)
    expect("lead1 submits own PO", 200, status_of(lead.call("POST", f"/api/pos/{b}/submit", {})))
    expect("lead1 approves own SUBMITTED PO", 403, status_of(lead.call("POST", f"/api/pos/{b}/approve", {})))
    expect("lead1 rejects own SUBMITTED PO", 403, status_of(lead.call("POST", f"/api/pos/{b}/reject", {"reason": "x"})))
    expect("allowed_actions: lead1 on own SUBMITTED", [], lead.call("GET", f"/api/pos/{b}")[1].get("allowed_actions"))
    expect("approver1 approves lead1's PO", 200, status_of(ap.call("POST", f"/api/pos/{b}/approve", {})))

    # --- 6. Two approves at the same moment: exactly one wins ---------------------------------------
    c, _, _ = new_po(c2, "creator2", 3)
    expect("creator2 submits", 200, status_of(c2.call("POST", f"/api/pos/{c}/submit", {})))
    start = threading.Barrier(2)

    def approve(browser):
        start.wait()  # both requests leave together
        return status_of(browser.call("POST", f"/api/pos/{c}/approve", {}))

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = sorted(pool.map(approve, [ap, lead]))
    expect("approver1 + lead1 approve at once", [200, 409], outcomes)
    history = c2.call("GET", f"/api/pos/{c}")[1]["history"]
    expect("  ...and history has exactly one APPROVE", 1, sum(h["action"] == "APPROVE" for h in history))

    # --- 7. Checks: failing PO maths blocks submit; no lines is a warning ---------------------------
    d, _, detail = new_po(c1, "creator1", 4, total="250.00")
    expect("PUT with PO total 250 vs lines 200 returns the issue as information", ["document_total"],
           [i["field"] for i in detail.get("checks", []) if i["level"] == "error"])
    status, body = c1.call("POST", f"/api/pos/{d}/submit", {})
    expect("submit with failing PO maths", (422, ["document_total"]),
           (status, [i["field"] for i in (body or {}).get("issues", []) if i["level"] == "error"]))
    e, _, detail = new_po(c1, "creator1", 5, with_lines=False)
    status, body = c1.call("POST", f"/api/pos/{e}/submit", {})
    expect("submit with no lines -> 200, warning shown", (200, ["Line items not checked"]),
           (status, [i["message"] for i in (body or {}).get("checks", []) if i["level"] == "warning"]))

    # --- 8. Duplicate PO number from a different creator --------------------------------------------
    status, po = upload(c2)
    expect("creator2 uploads a PDF", 201, status)
    for label, number in [("same number", a_number), ("same number, lower case + spaces", f"  {a_number.lower()} ")]:
        status, body = c2.call("PUT", f"/api/pos/{po['id']}", po_body(number))
        message = (body or {}).get("error", "")
        expect(f"creator2 PUT creator1's PO number ({label})", (409, f"PO number {a_number} already exists."),
               (status, message))
        expect("  ...and the message names no user or contents", True,
               not any(word in message for word in ("creator1", "Smoke Test Vendor", "190.00", "₹")))

    # --- 9. A PO id that doesn't exist: role first for approve ---------------------------------------
    expect("approver1 approves a PO that doesn't exist", 404,
           status_of(ap.call("POST", f"/api/pos/{NO_SUCH_PO}/approve", {})))
    expect("creator1 approves a PO that doesn't exist", 403,
           status_of(c1.call("POST", f"/api/pos/{NO_SUCH_PO}/approve", {})))

    finish()


if __name__ == "__main__":
    main()
