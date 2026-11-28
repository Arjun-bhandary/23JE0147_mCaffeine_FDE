# PO approval tool: build plan

Candidate: Arjun Bhandary · Admission number: 23JE0147 · Repo: github.com/Arjun-bhandary/23JE0147_mCaffeine_FDE
Deadline: 28-11-2026, 22:00 IST. Brief: `_brief/brief.pdf` (gitignored, not for the repo).

A creator uploads a PO PDF. The app reads digital PDFs, checks the maths and duplicates, the creator fixes
what is flagged and submits, an approver who is not the creator approves or rejects with a reason, and
every action is logged.

## Stack

- Python 3.12.7 + FastAPI, one service. Every rule lives in the JSON API under `/api`.
- UI: static HTML pages + vanilla JS calling `/api` with `fetch`. No templates, no framework, no build step.
- Postgres on Supabase (free tier, Tokyo), psycopg 3, plain SQL in `db/schema.sql`. No ORM, no migration tool.
  Connections come from a small pool in `app/db.py`: opening one costs 1-3 s at this distance, reusing one ~0.2 s.
  The pool has max 4 connections, opens lazily (the app starts with the DB down), checks each connection
  when it's handed out, and waits at most 5 s, so `/health` answers 503 in about 5 s when the DB is unreachable.
- PDFs in a private Supabase Storage bucket via the `supabase` client, opened through 60 s signed URLs.
- Own login: bcrypt hashes + Starlette `SessionMiddleware` (signed cookie holding the user id and
  `session_version`). Logout bumps `session_version`, so it ends that user's sessions everywhere,
  including copied cookies.
- pdfplumber for the text layer. Dates via `datetime.strptime` over a fixed list of day-first formats.
- Config from `os.environ` (python-dotenv loads `.env` locally only). stdlib logging to stdout.
- Render free tier, native Python runtime (no Docker).
- Approved libraries: fastapi, uvicorn, itsdangerous, python-multipart, psycopg[binary], psycopg-pool, bcrypt,
  supabase, pdfplumber, python-dotenv; pytest and fpdf2 (dev only). Anything else: ask first.

## Layout

```
app/main.py         app, error handling, request logging, /health, static mount
app/config.py       env vars (values never logged)
app/db.py           connect() from a small connection pool
app/auth.py         login / logout / me, bcrypt, current_user -> 401
app/permissions.py  EVERY authorization rule (403 / 404 / 409)
app/pos.py          /api/pos routes: load -> permissions -> SQL + history -> commit
app/parse.py        money and date parsing (pure)
app/checks.py       PO checks (pure)
app/extract.py      pdfplumber -> fields, readable / unreadable (no FastAPI / DB imports)
app/storage.py      Supabase Storage upload + signed URL
static/             login.html, index.html, upload.html, po.html, 404.html, app.js, style.css
db/schema.sql
scripts/init_db.py, scripts/smoke_permissions.py
tests/
```

## 1. Definition of done

### Core A (25)
- [x] **Login (4):** username + password, bcrypt. Seed four users: creator1, creator2 (Creator), approver1
  (Approver), lead1 (Creator + Approver). Logins in the README.
- [x] **Server-side role and own-data checks (9):**
  - No session -> 401.
  - Anyone who isn't an Approver gets 403 on approve/reject.
  - Nobody can approve or reject a PO they created.
  - A Creator can list, open, edit and submit only their own POs. Someone else's PO by id -> 404.
  - Approvers see SUBMITTED POs from all creators and never edit them.
- [x] **Status flow (8):**
  - DRAFT -> SUBMITTED -> APPROVED or REJECTED; REJECTED -> SUBMITTED on resubmit.
  - Edits are allowed only in DRAFT or REJECTED. After a rejection the same PO is fixed and resubmitted,
    not uploaded again. APPROVED is final.
  - A second approve -> 409. A reject needs a non-empty reason.
  - The decision is atomic (row lock).
- [x] **History (4):** one entry per submit, resubmit, approve and reject: who, action, server time, remark.
  Shown on the PO page. Append-only.

### Core B (20)
- [x] **Public URL + hosted DB (6):** Render + Supabase Postgres. `UNIQUE (po_number)` in the database.
- [x] **Object storage (4):** PDFs in Supabase Storage, not on the server's disk. The PDF reopens from the
  PO page. Private bucket + signed URLs (bonus).
- [x] **Health, errors, logs (4):** `/health` returns 200 only when the DB answers, 503 otherwise. Users
  never see a stack trace. Errors are logged with a timestamp, message and error id to stdout (Render logs).
- [x] **Secrets (2):** env vars only. `.env.example` has names only. Clean git history.
- [x] **Request journey (4):** README: browser -> API -> storage -> DB -> response, plus a diagram.

### Part 1 (15)
- [x] **L1 (8):**
  - Upload one PDF of up to 5 MB and read the text layer for PO number, date, vendor and PO total.
  - Show an editable form. Save and show `extraction_method`.
  - If the PDF is a scan or has a garbled text layer, show "can't be read automatically" and leave the
    form empty (no garbage).
  - Server checks:
    - Required fields.
    - Quantity and unit price are positive. `₹1,24,500.00`, `Rs. 124500`, `INR 1,24,500` and `124,500` all
      parse to the same value.
    - Line maths: qty x unit price = line total, within ₹1.
    - PO maths: sum of line totals = PO total, within ₹1. With no lines, show "Line items not checked".
    - Duplicates are stopped by the DB unique constraint, with a message that doesn't reveal whose PO it is.
  - Failed fields are highlighted. The checks run again on submit and block it.
  - The extracted PO is created as a DRAFT.
- [x] **L2 (7):** SKU, description, quantity, unit price and line total for every row, in an editable table.
  Wrapped descriptions are joined.
- [ ] Messiness: dates `15-11-2026`, `15/11/2026`, `15.11.2026`, `15 Nov 2026`. Labels `PO Number`,
  `Order No.`, `P.O. #`, `Purchase Order No.`. Everything else goes in the README.
- [x] **Acceptance tests on the samples:**
  - **S1:** PO-2026-001, 15-11-2026, ABC Industries, 5 lines. MC-027's description wraps onto a second line.
    Total ₹2,54,200.00. All checks pass.
  - **S2:** `P.O. #`, `20.11.2026`, `INR` prefix, PO-2026-003. The lines add to 1,24,500 but the printed total
    is 1,42,500, so the total is flagged.
  - **S3:** PO-2026-001 again, dated `15 Nov 2026`, "SIGNED COPY". Returns 409 "already exists".
  - **S4:** the text layer is noise (`×¸÷¿«°...`). Show "can't be read automatically" and fall back to
    manual entry. Real content: PO-2026-005, 22/11/2026, Sr. column, `Rs.`, qty `1,200`,
    Grand Total Rs. 1,91,400.00.
- [ ] OCR (optional): not attempted. The README explains how we would add it.

### README (5)
- [x] Name + admission number at the top.
- [x] Live URL + logins.
- [x] Which Part 1 levels work.
- [x] How to run locally.
- [x] Diagram + request journey.
- [x] How a readable PDF is told from an unreadable one, plus the OCR plan.
- [x] The 401/403/404 choices and where each check lives.
- [x] Key decisions + libraries.
- [x] Known limitations + next steps.

### AI transcript (5)
- [ ] `/export` of both Claude sessions (coordinator + builder) into `ai-session/`, plus share links, with
  one line explaining why there are two sessions.

### Submission
- [ ] Public repo `23JE0147_mCaffeine_FDE`, committed at the end of every phase, before 28-11-2026
  22:00 IST.

## 2. Data model (`db/schema.sql`, safe to re-run)

```
users
  id bigint identity PK
  username text NOT NULL UNIQUE, CHECK (username = lower(btrim(username)) AND username <> '')
  password_hash text NOT NULL                         -- bcrypt
  is_creator bool NOT NULL DEFAULT false
  is_approver bool NOT NULL DEFAULT false
  session_version int NOT NULL DEFAULT 0              -- in the cookie; logout +1 ends every session
  CHECK (is_creator OR is_approver)                   -- lead1 = both true

purchase_orders
  id bigint identity PK
  po_number text UNIQUE                               -- NULL while a manual draft is blank (PG allows many NULLs)
    CHECK (po_number = upper(btrim(po_number)) AND po_number <> '')
  po_date date                                        -- nullable in DRAFT; required at submit
  vendor_name text
  document_total numeric(14,2)
  status text NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT','SUBMITTED','APPROVED','REJECTED'))
  created_by bigint NOT NULL REFERENCES users
  extraction_method text NOT NULL CHECK (extraction_method IN ('text_layer','manual'))
  pdf_path text NOT NULL                              -- storage key pos/<uuid>.pdf
  pdf_filename text NOT NULL
  created_at, updated_at timestamptz NOT NULL DEFAULT now()

line_items
  id bigint identity PK
  po_id bigint NOT NULL REFERENCES purchase_orders ON DELETE CASCADE
  line_no int NOT NULL, UNIQUE (po_id, line_no)
  sku text, description text
  quantity numeric(12,3), unit_price numeric(14,4), line_total numeric(14,2)   -- nullable; checks block submit
  CHECK (quantity IS NULL OR quantity > 0), CHECK (unit_price IS NULL OR unit_price > 0)
    -- so a PUT with qty/price <= 0 must answer 422 itself (Phase 3), not let the DB raise a 500

po_actions                                            -- history
  id bigint identity PK
  po_id bigint NOT NULL REFERENCES purchase_orders    -- no cascade
  actor_id bigint NOT NULL REFERENCES users
  action text NOT NULL CHECK (action IN ('CREATE','SUBMIT','RESUBMIT','APPROVE','REJECT'))
  from_status text, to_status text NOT NULL, remark text
  created_at timestamptz NOT NULL DEFAULT now()       -- DB server time
  CHECK (action <> 'REJECT' OR coalesce(remark, '') ~ '\S')   -- at least one non-whitespace character
  + BEFORE UPDATE OR DELETE (row) and BEFORE TRUNCATE (statement) triggers that raise
    -> append-only in the DB, not just the API
```

- **Row level security:** turned on for all four tables with no policies. That shuts off Supabase's
  auto-generated REST API for `public` tables. Our connection owns the tables, so it isn't affected.
- **Not stored:** `calculated_total`, `totals_match` and check results. They are derived on every read so
  they can't go stale.
- **`unit_price` has 4 decimal places** because packaging prices can be fractions of a rupee (₹0.355).

## 3. Endpoints and status codes

### Precedence (fixed order; first failing rule wins)

| Endpoints | Order |
|---|---|
| approve, reject | **401** not logged in -> **403** not an Approver -> **404** not visible -> **403** own PO -> **409** not SUBMITTED -> **422** empty reason |
| upload | **401** -> **403** not a Creator -> **413** > 5 MB -> **415** not `%PDF-` -> **422** no file / can't open -> **409** PO number exists -> **502** storage failed |
| everything else | **401** -> **404** not visible -> **403** not your action -> **409** wrong status / duplicate -> **422** invalid input |

- **Approve/reject check the role first** because brief rule 2 says "403 for anyone else". So a
  non-approver always gets 403, even for a PO they can't see or that doesn't exist.
- **Visible** means `created_by = me OR (me.is_approver AND status <> 'DRAFT')`.
- **Request bodies are parsed leniently** (all fields optional), and rules like the reject reason are
  checked in our code, in this order. Otherwise FastAPI's body validation could answer 422 before our
  401/403/404.
- **Error bodies:** `{"error": "..."}`, plus `"issues": [...]` for failed checks and `"error_id"` on 500s.
- **JSON bodies are read by a dependency declared after `current_user`.** It never refuses anything itself:
  broken JSON is refused (422) by the route after its permission checks, so it can't hide a 401/404/403/409.
- **PUT values must be JSON strings or null.** Money and dates go through `app/parse.py`, so a float never
  enters. A missing key means blank, `lines` replaces every line item, and an all-blank line is dropped.

| Endpoint | Who | OK | Failures |
|---|---|---|---|
| `GET /health` | public | 200 `{status: ok, database: ok}` | 503 DB not configured / unreachable (5 s connect timeout) |
| `POST /api/login` | public | 200 user | 422 missing fields · 401 bad username/password (same message for both; dummy bcrypt run when the user doesn't exist; passwords > 72 bytes -> 401, not a crash) |
| `POST /api/logout` | anyone | 204 | none |
| `GET /api/me` | logged in | 200 | 401 |
| `GET /api/pos?status=` | logged in | 200, visible POs only | 401 · 422 bad status |
| `POST /api/pos` (multipart `file`) | is_creator | 201 DRAFT + checks + extraction note | see upload precedence |
| `GET /api/pos/{id}` | visible | 200 PO + lines + checks + history + `allowed_actions` | 401 · 404 |
| `PUT /api/pos/{id}` (full header + lines) | owner | 200 PO + checks (as information) | 401 · 404 · 403 not owner · 409 locked (SUBMITTED/APPROVED) · 422 unparseable value (every bad field named) · 409 PO number exists (found by the UPDATE, so after the values are read) |
| `POST /api/pos/{id}/submit` `{remark?}` | owner | 200 SUBMITTED (logs SUBMIT or RESUBMIT) | 401 · 404 · 403 not owner · 409 not DRAFT/REJECTED · 422 failing checks + `issues` |
| `POST /api/pos/{id}/approve` `{remark?}` | approver, not the creator | 200 APPROVED | 401 · 403 not approver · 404 · 403 own PO · 409 not SUBMITTED |
| `POST /api/pos/{id}/reject` `{reason}` | approver, not the creator | 200 REJECTED | as approve, then 422 empty / whitespace reason |
| `GET /api/pos/{id}/pdf` | visible | 302 to a signed URL (60 s) | 401 · 404 · 502 |

Worked cases (all in `scripts/smoke_permissions.py`):

| Who | Does | Gets |
|---|---|---|
| creator2 | opens creator1's PO | 404 |
| creator2 | approves creator1's SUBMITTED PO | 403 (not an approver) |
| creator1 | approves their own PO | 403 (not an approver) |
| lead1 | approves their own SUBMITTED PO | 403 (own PO) |
| approver1 | approves a DRAFT | 404 (approvers can't see drafts) |
| approver1 | edits a SUBMITTED PO | 403 |
| anyone | approves a second time | 409 |
| approver1 + lead1 | approve at the same moment | exactly one 200 and one 409 |

**Upload order:** validate -> parse -> INSERT (a duplicate fails here, before anything is stored) ->
upload to storage -> COMMIT. If storage fails, the INSERT is rolled back.

## 4. Where permission checks live

- **`app/permissions.py`** holds every authorization rule. It's pure functions with no DB or HTTP calls, so
  it can be unit-tested:
  - `TRANSITIONS`: the brief's status table as data (action -> allowed from-statuses -> to-status).
  - `visible_sql(user)` and `can_view(user, po)`: the visibility rule, once in SQL and once in Python,
    side by side.
  - `check(action, user, po)`: raises `Denied(status, message)` in the precedence order above. `po` may be
    `None` (not found or not visible), so the approve/reject role check can come first.
  - `allowed_actions(user, po)`: drives which buttons the UI shows, so the UI can't drift from the server.
- **`app/auth.py`** handles authentication only: the session and `current_user` -> 401.
- **Every write route** does: `SELECT ... FOR UPDATE` -> `permissions.check` -> UPDATE + history INSERT
  in one transaction -> COMMIT. Two simultaneous approves are safe: the second waits for the lock, then sees
  APPROVED and gets 409.
- **DB backstops:** unique `po_number`, the status CHECK, the reject-reason CHECK and the append-only trigger.

## 5. Phases

At the start of every phase, re-read `CLAUDE.md` and this file. Commit at the end of every phase.

**Change from the first draft:** storage/upload (now Phase 2) comes before workflow (now Phase 3). Upload is
the only way a PO gets created, so the workflow routes and the smoke script need it first. The swap avoids
a fake-data seed with placeholder PDF paths.

| # | Phase | Done when | ~h |
|---|---|---|---|
| 0 | **Skeleton:** pinned `requirements.txt`, `.env.example`, `app/main.py` (`/`, `/health`), stdout logging with timestamps, catch-all error handler (error id in the response, traceback in the log only), `docs/DEPLOY.md`. Render service with **no health check path**. | Local: install OK; `/health` 503 without `DATABASE_URL`; a raised error gives the friendly body and the logged traceback. Render: `/health` 503 before `DATABASE_URL` is set, 200 after. | 1.5 |
| 1 | **Auth:** `db/schema.sql` (all tables), `scripts/init_db.py`, `app/auth.py`, `SessionMiddleware` (the app refuses to start without `SESSION_SECRET`), friendly 422 handler. | curl: login -> `/api/me` 200; no cookie 401; wrong password 401. `init_db.py` re-run is a no-op. `--reset` without the matching `--confirm` refuses. | 2 |
| 2 | **Upload + storage:** `app/storage.py`; `POST /api/pos` (all `manual` for now); `GET /api/pos`, `GET /api/pos/{id}`, `/pdf`; `permissions.py` begins (creator check, visibility). | Creator uploads -> DRAFT -> PDF opens via signed URL. approver1 upload 403. > 5 MB 413. Non-PDF 415. creator2 opening creator1's PO 404. Storage failure 502 with no row left. | 1.5 |
| 3 | **Workflow:** `permissions.check` / `TRANSITIONS` / `allowed_actions`, `parse.py`, `checks.py`, PUT / submit / approve / reject with `FOR UPDATE` + history; pytest for every user x status x action, the checks and the parsers; `scripts/smoke_permissions.py`. | pytest green. Smoke script passes locally and against the live URL, including concurrent approves (one 200, one 409, one APPROVE row in history). | 4 |
| 4 | **PDF reading:** `app/extract.py`: readability test, L1 header + total, then L2 lines with wrapped descriptions joined; tests on the 4 samples. | S1-S4 behave as in section 1. | 3 |
| 5 | **UI:** login, list + upload, PO page (form, lines table, highlighted fields, history, PDF link, buttons from `allowed_actions`), shared `app.js` fetch wrapper (401 -> login). DD-MM-YYYY display, IST timestamps. | Happy path and reject -> resubmit work by clicking only, as each of the four users. | 3 |
| 6 | **Hardening:** `psycopg.OperationalError` -> friendly 503 "database unavailable" (not a 500), consider reading (up to 5 MB) and discarding the body of a refused upload so large-upload clients get the 401/403 instead of a connection reset, one log line per request (method, path, status, ms, user id), early 413 on `Content-Length`, cookie `https_only` + `SameSite=Lax`, RLS verified, rebuild from an empty DB, `git log -p` secret scan, then `init_db.py --reset --confirm <ref>` on live so it holds only the four users. | "Approve is failing on Monday" drill: remove `DATABASE_URL` on Render -> `/health` 503 + a readable log line; no traceback reachable from the UI. | 2 |
| 7 | **README + transcripts.** | Every README item in section 1 ticked. | 1.5 |

### Scripts

- **`scripts/init_db.py`**:
  - Applies `db/schema.sql` (safe to re-run) and seeds the four users, with passwords from `SEED_PASSWORD`.
    Re-running changes nothing.
  - `--reset` drops every table first (and, from Phase 2, empties the bucket). It only runs if also given
    `--confirm <supabase-project-ref>`, and that ref must match the one in `DATABASE_URL` (pooler user
    `postgres.<ref>`).
- **`scripts/check_db.py`**: RLS, bcrypt hashes, append-only history and the reject-reason rule (on rolled-back
  throwaway rows), plus a fingerprint of the users table and schema.
- **`scripts/smoke_auth.py BASE_URL`**: login / logout / tamper / replay checks over real HTTP.
- **`scripts/smoke_permissions.py BASE_URL`**:
  - Stdlib only (`urllib`, `http.cookiejar`, `concurrent.futures`). Logs in as the four users with
    `SEED_PASSWORD`.
  - Creates its own POs by uploading `SAMPLE`, then PUTs valid data with numbers like `SMOKE-<run>-<n>`, so
    it can run again against live. `SAMPLE` is sample_1 for now. **Phase 4 must switch it to sample_4**:
    that file is unreadable, so it never gets a PO number, while sample_1 will get PO-2026-001 and collide.
  - Asserts the exact status code for every worked case in section 3.
  - Fires two approves (approver1, lead1) at one SUBMITTED PO at the same moment and expects exactly one
    200 and one 409.
  - Smoke POs stay (history is append-only) until the Phase 6 reset.

### PDF reading (Phase 4, app/extract.py)

- **Readability gate first.** Every threshold is in one block at the top of `extract.py`, with the reason
  for its value. Text passes when it has:
  - at least 50 non-space characters,
  - at least 80% of them ordinary (ASCII letters, digits, punctuation, or ₹),
  - at least 2 of the PO/Order, Date and Total word groups.
  Otherwise the result is `manual` with every field empty. If an image also covers at least half the page,
  the reason is "scanned". The user sees the simple note: "We couldn't read this PDF automatically. Please
  type the details in."
- **Readable but not a PO** (e.g. a CV) has its own note: "This PDF's text doesn't look like a purchase
  order…". This applies when there are fewer than 2 anchor words, or none of the fields is found. It is still
  a manual DRAFT. The reason isn't stored, so a later visit to a manual PO shows a neutral note
  (`static/app.js`).
- **Header fields** are found by label regexes over `extract_text()` lines:
  - PO number: `PO Number`, `P.O. #`, `PO No.`, `Order No.`, `Purchase Order No.`. The value is one
    token containing a digit.
  - Date: `PO Date`, `Order Date`, a bare `Date` (but not Delivery / Invoice / Due / Dispatch / Expiry Date).
    The first labelled date decides; there is no fallback.
  - Vendor: `Vendor`, `Supplier`, optionally followed by `Name`. Same line only, up to the next `Word :` label.
  - Total, in priority order: `PO TOTAL`, `Grand Total`, `Total Amount`, `Total`. Never `Sub Total`. Within
    a label the last match wins, since footers come last.
  - A field that isn't found stays blank, and the checks flag it.
- **Line items** are read from the right: the last three number tokens are amount, unit price and qty.
  - A number token may carry ₹ / Rs. / INR, stuck on or space-separated, and decimals are optional.
  - Everything between the SKU (and an optional `Sr.` number) and those three is the description.
  - A wrapped line is a continuation: no SKU, fewer than three numbers, no `Word :` label, and not a table
    header or page footer.
  - The first total line ends the table.
- **Values** go through `parse.py`. On upload, anything the DB would refuse becomes blank
  (`fit_for_database`). A duplicate PO number is 409 at the INSERT, before the PDF is stored.
- **Known limits (for the README):**
  - A two-word right-hand label (`Payment Terms :`) would leave its first word in the vendor value.
  - SKUs must start with letters and contain a digit.
  - Totals that include tax or discounts will fail the PO maths check against the line totals.
  - Reading word x positions is the next step for all of these.
- **Fixtures:** `scripts/make_fixtures.py` writes four of our own POs to `tests/fixtures/`, and
  `tests/test_extract.py` holds their expected values. Regenerated files are byte-identical.

### Web pages (Phase 5, static/)

- **What is served:** only `static/` is served, mounted after every route. An unknown `/api/...` address
  answers with a JSON 404; any other unknown address gets `404.html`.
- **One `app.js`** for all pages, picked by `<body data-page>`. It holds:
  - the fetch wrapper: 401 goes to login, and any error becomes the server's sentence, never JSON or a trace;
  - the formatters, which work on text only: Indian grouping, DD-MM-YYYY, IST;
  - the four pages.
  Buttons and editability come only from `allowed_actions`.
- **Every API value is inserted with `textContent` or `.value`.** `tests/test_ui_static.py` fails if
  `innerHTML`, `eval` or `parseFloat` appears in the code, or if a page has an inline script, a style or an
  `on…=` handler.
- **Headers:** every response carries `Content-Security-Policy: default-src 'self'; frame-ancestors 'none'`
  and `X-Content-Type-Options: nosniff`.
- **`docs/UI_TEST.md`** is the click-by-click browser test for all four users, all samples and the fixtures.

### Local vs Render

- **Local:** `uvicorn app.main:app --reload`, which binds 127.0.0.1 (uvicorn's default). Never bind 0.0.0.0
  locally.
- **Render:** the start command is the only place that binds `0.0.0.0:$PORT` (see `docs/DEPLOY.md`).
- **Render's Health Check Path stays unset.** Render uses it to gate deploys and restart instances. With
  the DB down that means failed deploys and a restart loop, so users see Render's error page instead of our
  friendly message and logs. `/health` is for us and an uptime monitor.

## 6. Assumptions (also go in the README)

1. **404 for any PO you can't see.** Ids are sequential, so a 403 would confirm the PO exists. 403 is for a
   PO you can see but whose action isn't yours. Approve/reject by a non-approver is always 403 (rule 2).
2. **Approvers see every non-DRAFT PO.** The SUBMITTED queue is the default view; APPROVED/REJECTED are
   read-only for audit. Drafts are private to their creator. lead1 sees their own POs plus others' non-DRAFT
   POs.
3. **Duplicates:**
   - Upload -> 409 and nothing is saved, no row and no file.
   - The same goes for a PUT that changes the PO number to one that exists.
   - PO numbers are trimmed and uppercased before the constraint.
   - A signed copy does not replace the unsigned one (README: next step).
4. **"Line items not checked"** is a warning, not a blocker (a header-only PO is valid at L1). The approver
   sees it too.
5. **"Within ₹1"** means a difference of ₹1.00 or less. The PO total must be > 0. Each line needs quantity,
   unit price and line total. SKU and description are free text.
6. **Unreadable PDFs** still create a DRAFT with `extraction_method = manual`, empty fields and the PDF
   stored. A partly readable PDF is `text_layer`, with its blanks flagged by the required-field check.
7. **OCR is skipped.** Tesseract is a system program, the native Render runtime can't install it without
   Docker, and RAM is 512 MB.
8. **History** records CREATE plus the four transitions, not field-level edits. Resubmitting without
   changes is allowed if the checks pass.
9. **Remarks** are optional on submit and approve. The reject reason is required (non-empty after trimming)
   and enforced in the route and in the DB.
10. **Dates:**
    - The API uses ISO dates; the UI shows DD-MM-YYYY.
    - Timestamps are shown in IST.
    - The date field is a text box, not `<input type=date>` (browsers may show MM/DD).
    - The server parses typed dates with the same day-first parser as PDFs.
11. **Money in JSON** is a string in both directions. FastAPI turns `Decimal` into float in plain dicts,
    so we serialise explicitly.
12. **Test passwords** must be in the README (the brief asks for logins). They are demo credentials: read
    from `SEED_PASSWORD` by the seed script, never in code.
13. **Live DB at handover:**
    - It holds only the four users.
    - The first reviewer's sample 1 upload uses up PO-2026-001, so later reviewers get 409. Arjun adds 2-3
      self-made test POs with fresh numbers.
    - The README explains this.
14. **Missing env vars:**
    - Without `DATABASE_URL` the app still starts, and `/health` reports 503 (that's the point).
    - Without `SESSION_SECRET` it refuses to start. A random fallback would silently log everyone out on
      every restart.

## 7. Status at the end of Phase 6 (local; Render not deployed yet)

Done = built and verified locally. Partial = some of it still waits for Render or the README. Missing = not
started. "smoke:" means a case in `scripts/smoke_permissions.py` (70/70 on a fresh DB).

| Item | Status | Evidence |
|---|---|---|
| A Login (4) | Done | bcrypt `app/auth.py:47`; same 401 for unknown user and wrong password `app/auth.py:22` and `:30`; 4 users `scripts/init_db.py:24`; `$2b$12$` in `check_db.py`; `test_auth.py` (22 tests); `smoke_auth.py` 12/12. Logins in `README.md` §1; `PoDemo2026` verified on all four live accounts. |
| A Role / own-data checks (9) | Done | `app/permissions.py:61` `check()`, approver first `:66`, own PO `:69`, visibility `:37`/`:42`; `test_permissions.py::test_matrix` (96 cases); smoke: creator2 GET/PUT/submit 404, creator2 approves 403, lead1 own 403, approver1 approves DRAFT 404 |
| A Status flow (8) | Done | `TRANSITIONS` `app/permissions.py:22`, `EDITABLE` `:27`; row lock `app/pos.py:57`, status guard `app/pos.py:481`; smoke: approve again 409, approver1 + lead1 approve at once [200, 409], PUT on SUBMITTED/APPROVED 409, reject `'   '` 422; DB CHECK `db/schema.sql:72` |
| A History (4) | Done | `record_transition` `app/pos.py:476`; append-only trigger `db/schema.sql:88` (check_db: UPDATE/DELETE/TRUNCATE refused); shown on the PO page `static/app.js:459`; smoke: "history: actions in order / who did each / reject reason kept" |
| B Public URL + hosted DB (6) | Done | https://two3je0147-mcaffeine-fde.onrender.com on Render + Supabase Postgres (check_db 16/16), `UNIQUE (po_number)` `db/schema.sql:36`; live: smoke_auth 12/12, smoke_permissions 70/70, 11/11 upload and PDF checks |
| B Object storage (4) | Done | private bucket, random keys `app/storage.py:47`, 60 s signed URLs `:16`/`:56`, link after the permission check `app/pos.py:437`; Phase 2 evidence: public URL denied, expired link refused, storage failure leaves no row |
| B Health, errors, logs (4) | Done | `/health` `app/main.py:139` (503 in 5.0 s with the DB down); friendly 500 + error id `:79`; DB-down 503 `:106`; timestamped stdout `:24`; one line per request `:90`; `test_phase0.py`, `test_hardening.py`. Live `/health` 200 in 0.8 s. The Render log viewer was checked by the coordinator, not by this session. |
| B Secrets (2) | Done | env only (`app/config.py`); names only `.env.example:8`; `.gitignore:2`; full-history audit: no `.env`, no real key or connection string. Render env vars set (the live app works end to end). |
| B Request journey in README (4) | Done | `README.md` §4: Mermaid diagram + the upload journey, including duplicate and unreadable cases |
| P1 L1 (8) | Done | `app/extract.py` (gate `:29`/`:132`, labels `:154`); DRAFT + method `app/pos.py:371`; checks `app/checks.py:30` (tolerance `:15`, warning `:16`); money `app/parse.py:43`; field highlights `static/app.js:495`; submit re-checks `app/pos.py:495`; duplicate 409 `app/pos.py:363` |
| P1 L2 (7) | Done | `find_line_items` `app/extract.py:233`, continuation `:223`; editable table `static/po.html:39`; `test_extract.py::test_extracted_values` (MC-027 joined) |
| P1 Messiness | Done | `DATE_FORMATS` `app/parse.py:60`; `test_extract.py::test_po_number_labels` / `test_date_labels` / `test_total_labels`; 4 fixtures |
| P1 Acceptance S1-S4 | Done | `test_extract.py::test_extracted_values` + `test_checks_on_extracted_values`; Phase 4 HTTP: S3 409, nothing stored |
| P1 OCR (optional) | Not attempted, by decision | `README.md` §5: how it would be added + which checks catch OCR errors |
| README (5) | Done | `README.md` §1-§10 in the brief's order; live URL, password and autocomplete filled in |
| AI transcript (5) | Missing | export both sessions + share links |
| Submission | Partial | repo `23JE0147_mCaffeine_FDE`, live URL, commits after every phase; **transcript export pending** |
| UI in a real browser | Open | `docs/UI_TEST.md` (A-M) for Arjun; the HTTP walkthrough passed 47/47 |

### Known limitations to list in the README (collected so far)

- **PDF link after the session expires.** "Open original PDF" is a plain link. If the session has expired, the
  new tab shows `{"error":"Please log in."}` instead of the login page.
- **Extraction:**
  - A two-word right-hand label (`Payment Terms :`) leaves its first word in the vendor value.
  - SKUs must start with letters and contain a digit.
  - Totals that include tax or discounts fail the PO-maths check.
  - x positions are the next step for all of these.
- **No OCR:** scanned PDFs are typed in by hand.
- **Draining refused uploads:** up to 5 MB of a refused upload is read and discarded. A client that sends more
  than that can still see a connection reset (the upload page refuses files over 5 MB before sending).
- **Free tiers:** Render sleeps when idle, so the first request takes about 60 s. Supabase pauses after a week
  idle. The database is in Tokyo, so the first connection is slow.
- **Shared PO numbers:** the first reviewer to upload sample 1 uses up PO-2026-001, so later reviewers get 409.
