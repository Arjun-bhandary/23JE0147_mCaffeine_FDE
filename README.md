# PEP Brands Purchase Order tool

**Admission number:** 23JE0147 · **Name:** Arjun Bhandary · **Repo:** github.com/Arjun-bhandary/23JE0147_mCaffeine_FDE

This replaces the email-and-spreadsheet PO process. A creator uploads a PO PDF, and the app reads it and
checks the maths and duplicates. The creator fixes what is flagged and submits. An approver who didn't create
the PO approves it, or rejects it with a reason. Every action is recorded.

## 1. Live app and test logins

**Live URL:** https://two3je0147-mcaffeine-fde.onrender.com. This is Render's free tier, so the first request after idle
can take 30–60 s.

Measured from India against the awake live app: `/health` 0.8 s, PO list 1.2 s, opening a PO 1.4 s, login 2.4 s
(bcrypt on Render's small shared CPU), and upload with PDF reading 2.3–3.1 s. The database is in Tokyo.

| Username | Role | Password |
|---|---|---|
| creator1 | Creator | PoDemo2026 |
| creator2 | Creator | PoDemo2026 |
| approver1 | Approver | PoDemo2026 |
| lead1 | Creator + Approver | PoDemo2026 |

The password is a demo password, public on purpose: the brief asks for the logins.

## 2. What works

- **Core A and Core B** are complete.
- **Part 1:** **L1** and **L2** both work. **OCR was not attempted**, so `sample_4` is recognised as
  unreadable and typed in by hand.
- **The sample POs are not preloaded.** Upload them yourself. If `PO-2026-001` already exists because another
  reviewer uploaded it, that 409 is the duplicate check working.
- **Our own test POs** are in [`tests/fixtures/`](tests/fixtures) (made by `scripts/make_fixtures.py`). They
  cover `Order No.` and `Purchase Order No.` labels, `15/11/2026` and `05.11.2026`, `Rs. 124500` and
  `124,500`, `Total Amount`, a wrapped description, a line-maths error, no line items, a `Sr.` column, and a
  CV (a readable PDF that isn't a PO).
- **Tests:**
  - 403 pytest tests, including a 96-case user × status × action matrix;
  - `scripts/smoke_permissions.py`: 70 cases over real HTTP, including two approvals at the same moment. All 70
    pass against the live URL too;
  - a click-by-click browser test in [`docs/UI_TEST.md`](docs/UI_TEST.md).

## 3. Run it locally

```
python3.12 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
cp .env.example .env                       # fill in the Supabase and secret values (names only in the example)
.venv/bin/python scripts/init_db.py        # tables + the four users; safe to re-run
.venv/bin/uvicorn app.main:app --reload    # http://127.0.0.1:8000
.venv/bin/pytest && .venv/bin/python scripts/smoke_permissions.py http://127.0.0.1:8000
```
Render and Supabase setup: [`docs/DEPLOY.md`](docs/DEPLOY.md).

## 4. Architecture and the upload journey

```mermaid
flowchart LR
  B["Browser: static HTML + app.js"] -- "fetch /api, signed session cookie" --> F["FastAPI on Render"]
  F -- "SQL, connection pool" --> P[("Supabase Postgres")]
  F -- "upload, signed URL" --> S[("Supabase Storage, private")]
  B -. "302 to a 60 s signed URL" .-> S
```

**Upload** (`POST /api/pos`, `app/pos.py:278`):
1. **FastAPI checks, in order:**
   - logged in (401);
   - a creator (403);
   - ≤ 5 MB, by header and while streaming (413);
   - starts with `%PDF-` (415);
   - opens as a PDF (422).
   A refusal made before the body is read first discards up to 5 MB of it, so the browser gets the reply.
2. **Reading:** pdfplumber reads the text layer, and the **readability gate** (section 5) decides whether it
   is real text. If it is, labels and line items are found and parsed by `app/parse.py`.
3. **One transaction** INSERTs the PO, its lines and a CREATE history entry. A **duplicate PO number fails
   here**, at the `UNIQUE` constraint: 409 "PO number X already exists.", rollback, and nothing is stored.
4. **Storage:** the PDF is uploaded under a random name. If that fails, it's a 502 and the INSERT rolls back.
5. **COMMIT**, then 201 with the PO, its check results and a note for the page.

**An unreadable PDF** still becomes a DRAFT with `extraction_method = manual`, empty fields, and the PDF
stored. The page says "We couldn't read this PDF automatically. Please type the details in." The red
required-field checks block submit until the details are typed in.

## 5. Readable or not, and how OCR would fit

The thresholds are in one place: `app/extract.py:29-43`. A text layer is readable only if it passes all three:

| Test | Threshold | Samples 1–3 | sample_4 |
|---|---|---|---|
| Non-space characters | ≥ 50 | 509–636 | 328 (passes) |
| Ordinary chars (ASCII letters, digits, punctuation, ₹) | ≥ 80% | 100% | **11%** (`¿ ¶ ± ¦ «`…) |
| Anchor words: PO/Order, Date, Total | ≥ 2 of 3 | 3 | **0** |

sample_4 has enough text to pass a "how much?" test. It fails because its text doesn't make sense. Its page is
a full-page image (1653×2338 px), so the reason recorded is "scanned".

Text that is readable but isn't a PO (a CV, a letter) gets a different note: "This PDF's text doesn't look like
a purchase order…". It gets that note when it has fewer than 2 anchor words, or when no PO field at all can be
found. A CV can contain "Date of birth" and "Total experience". Either way the result is a manual DRAFT to type
into.

**How OCR would be added:** only when the gate fails. It needs a Docker deploy with Tesseract, since
Render's native runtime can't install it. Render each page at 300 dpi (pypdfium2 comes with pdfplumber),
deskew, OCR, then pass the text through the same gate, parser and checks, marked `extraction_method = ocr`.

| OCR mistake | What catches it |
|---|---|
| `O`/`0`, `l`/`1` inside an amount | `parse_money` refuses it, so the field is left blank and flagged |
| The same inside a PO number or SKU | Nothing automatic. The person compares with the PDF |
| Bad comma grouping (`12,34`) | Refused by the parser |
| A dropped decimal point (`12000` for `120.00`), a misread digit | Line maths (qty × price) or PO maths |
| Skew that splits or merges rows | The lost row makes the PO maths fail |

## 6. Status codes, and where each check lives

Precedence (the first failing rule wins):
- **approve / reject:** 401 → 403 not an approver → 404 → 403 own PO → 409 → 422.
- **Everything else:** 401 → 404 → 403 → 409 → 422.

| Code | When | Where |
|---|---|---|
| 401 | Not logged in, expired, or logged out (copied cookies too) | `app/auth.py:102` `current_user`, the only 401 |
| 403 | You can see the PO but the action isn't yours: a non-approver deciding, your own PO, an approver editing, a non-creator uploading | `app/permissions.py:66`, `:70`, `:78`, `:54` |
| 404 | You may not see the PO, or it doesn't exist (the same message) | `app/permissions.py:47` |
| 409 | Wrong status (edit while SUBMITTED, a second approve); duplicate PO number | `app/permissions.py:72`, `:82`; `app/pos.py:363`; `db/schema.sql:36` |
| 422 | Unreadable value (each field named), failing checks on submit, blank reject reason | `app/pos.py:253`, `:509`, `:532` |

- **All authorization rules are in `app/permissions.py`**: `check()` at `:61`, and the brief's status table
  as `TRANSITIONS` at `:22`.
- **Routes** lock the PO row, then call `check()`.
- **The UI's buttons** come from `allowed_actions()`, which calls the same `check()`.
- **Why 404 rather than 403** for someone else's PO: ids are sequential, so a 403 would confirm which POs
  exist.
- **Why a non-approver gets 403 before 404** on approve/reject: brief rule 2 says "403 for anyone else". The
  refusal is about who you are, not the PO, so it is the same for any id.

## 7. Key decisions and libraries

No starter template. **Libraries:** FastAPI, uvicorn, Starlette `SessionMiddleware` (with itsdangerous),
python-multipart, psycopg 3 with psycopg_pool, bcrypt, supabase (Storage only), pdfplumber and python-dotenv.
Tests only: pytest and fpdf2.

- **No self sign-up, by design.** Accounts are created by an admin (`scripts/init_db.py`), as an internal
  tool would do. Open sign-up would let anyone on the internet upload files, or, with a role picker, give
  themselves approval rights: the very control gap the brief is about.
- **Real logout.** The signed cookie holds only the user id and `session_version`. Logout increments the
  version (`app/auth.py:75`), so every earlier cookie dies, copies included, on every device.
- **Atomic decisions.** `SELECT … FOR UPDATE`, then `check()`, then `UPDATE … WHERE status = <checked
  status>` (`app/pos.py:486`), with the history row in the same transaction. Two simultaneous approves give
  one 200 and one 409.
- **Money.** `Decimal` / `NUMERIC`, and strings in JSON both ways (FastAPI would send floats). The page only
  formats text (₹1,24,500.00). "Within ₹1" includes ₹1.00.
- **Dates.** Stored ISO, shown DD-MM-YYYY, parsed day-first with `strptime`. The form uses a text box, since a
  date picker can show MM/DD.
- **Append-only history.** Database triggers refuse UPDATE, DELETE and TRUNCATE (`db/schema.sql:88`).
- **RLS on, with no policies** (`db/schema.sql:98`). Supabase exposes `public` over its REST API, and this
  makes that API see nothing (checked by `scripts/check_db.py`). The app connects as the table owner.
- **Render's health check is deliberately unset.** Render would use it to gate deploys and restart the app,
  so a database outage would become a restart loop showing Render's error page. `/health` (200 only if the
  database answers) is for us and an uptime monitor.
- **Connection pool** (`app/db.py:18`). A new connection to Tokyo takes 1–3 s. The pool holds at most 4
  connections and opens lazily, so the app starts even with the database down. Each connection is checked on
  checkout. With the database down, calls answer 503 within 5 s.
- **Errors and logs.** Users see a sentence, never a trace. A 500 carries an error id matching its logged
  traceback. Each request logs one line (`POST /api/pos/12/approve 409 812ms user=3`).
- **Page security.** The CSP is `default-src 'self'`, and PDF and user text is inserted as text, never HTML.

## 8. Known limitations and next steps

- **No OCR:** scans are typed in by hand (section 5).
- **Extraction is regex over text lines.** A two-word right-hand label (`Payment Terms :`) leaves a word in
  the vendor name, and SKUs must start with letters and contain a digit. Next: word x positions
  (`scripts/inspect_pdf.py --words`).
- **Totals with tax, freight or discounts** fail the PO maths. Next: read Sub Total, GST and discount lines.
- **A signed copy can't replace an unsigned draft** (409). Next: an "attach signed copy" action.
- **History** records the upload and transitions, not field-level edits.
- **"Open original PDF" after the session expires** shows `{"error":"Please log in."}` in the new tab.
- **No rate limiting on login** (bcrypt only slows guessing). Next: per-IP and per-user limits.
- **Only 5 MB of a refused upload is drained.** A bigger one may still see a connection reset; the page never
  sends one.
- **Free tiers.**
  - Render sleeps when idle (30–60 s first request).
  - **Supabase pauses a project after about a week idle.** Resume it in the Supabase dashboard → the project →
    **Restore**, then wait for `/health` to return 200.
- **Shared demo data:** each sample's PO number can be used once on the live app.

## 9. Operations

- **When something breaks:** [`docs/RUNBOOK.md`](docs/RUNBOOK.md), for "Approve is failing on Monday". It
  goes `/health`, then Render logs by error id, env vars, Supabase paused or out of connections, then
  rollback.
- **Checks you can run:** `scripts/check_db.py`, `scripts/smoke_auth.py`, `scripts/smoke_permissions.py`.
- **The plan and definition-of-done status:** [`docs/PLAN.md`](docs/PLAN.md).

## 10. AI usage

- The project was built in one Claude Code session. Its unedited export is in [`/ai-session/`](ai-session).
- That session's prompts were written by a separate coordinating Claude session acting on Arjun's direction,
  which also reviewed each phase and pushed to GitHub. Arjun made the account, secret and scope decisions. The
  build session's first message says this.
- Claude Code has no share link.
- Inline autocomplete: No
