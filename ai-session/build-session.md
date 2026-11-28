❯ How this session works: I'm a separate Claude session coordinating this build 
  on behalf of the candidate, Arjun Bhandary. I send you the prompts, check     
  your output and push to GitHub; Arjun handles accounts and secrets. You can't 
  push — that's intentional.                                                    
                                                                                
  The task is a take-home for an FDE role at PEP Brands. The full brief is in   
  _brief/brief.pdf (gitignored, not for the repo) and the four sample POs are   
  in samples/. Read the whole brief and open all four samples before you        
  answer.                                                                       
                                                                                
  Short version: replace an email + spreadsheet Purchase Order process with a   
  small live web app. A creator uploads a PO PDF, the app reads digital PDFs,   
  checks the maths and duplicates, the creator fixes what's flagged and         
  submits, an approver who is not the creator approves or rejects with a        
  reason, and every action is logged. Marks: Core A (login, roles,              
  server-enforced workflow, history) 25, Core B (live deploy, hosted DB, object 
  storage, /health, errors and logs, secrets) 20, PDF reading 15, README 5.     
  They say a small tool that works and that the candidate can explain beats a   
  big one.                                                                      
                                                                                
  Stack. We want the simplest thing that meets each requirement, because Arjun  
  has to explain every line in the interview. Push back only if something will  
  actually hurt us:                                                             
  - Python 3.12 + FastAPI, one service. Every rule lives in the JSON API under  
  /api.                                                                         
  - UI: plain HTML pages served as static files + vanilla JS calling /api with  
  fetch. No Jinja, no framework, no build step.                                 
  - Postgres on Supabase free tier, psycopg 3, plain SQL in db/schema.sql. No   
  ORM, no migration tool.                                                       
  - PDFs in a private Supabase Storage bucket via the official supabase Python  
  client, opened through short-lived signed URLs                                
  - Own login: bcrypt hashes + Starlette's built-in SessionMiddleware (signed   
  cookie holding the user id). No sessions table, no JWT.                       
  - pdfplumber for the text layer. Dates parsed with datetime.strptime over a   
  fixed list of day-first formats (no dateutil).                                
  - Config from os.environ (python-dotenv for local only), stdlib logging       
  - Render free tier, native Python runtime (no Docker)                         
                                                                                
  Non-negotiables:                                                              
  - Every rule is enforced on the server. Assume someone calls the API with     
  curl.                                                                         
  - Money is Decimal / NUMERIC, never float. Dates stored ISO, shown            
  DD-MM-YYYY, parsed day-first.                                                 
  - No secrets in code, git history, or this chat. Never open, cat or print     
  .env — Arjun manages it.                                                      
  - No libraries beyond this list without asking first.                         
                                                                                
  Environment: a venv with Python 3.12.7 already exists at .venv — use          
  .venv/bin/python and .venv/bin/pip. There is no .env yet (the Supabase        
  project is being created), so this phase is planning only.                    
                                                                                
  No code yet. Give me:                                                         
  1. A requirements checklist from the brief, grouped by part with marks. This  
  is our definition of done.                                                    
  2. Data model: tables, key columns, constraints.                              
  3. Endpoints: for each, who may call it and the exact status code for each    
  failure.                                                                      
  4. Where the permission checks live — one module we can point to in the       
  README.                                                                       
  5. A phased plan: hello world + /health live on Render first, then auth,      
  workflow, storage, PDF reading, UI, hardening, README.                        
  6. Anything ambiguous in the brief and the assumption you'd make.             
     Keep it tight.                                                             

  Read 5 files, ran 2 shell commands (ctrl+o to expand)

⏺ I read all 9 pages of the brief and opened the four samples. The venv only has
  pip installed so far. The plan is below; two things need a decision before
  Phase 0.

  Needs your OK: libraries the stack needs that aren't on the list
  - uvicorn: the server that runs FastAPI on Render.
  - itsdangerous: Starlette's SessionMiddleware imports it and won't start
    without it.
  - python-multipart: FastAPI needs it to accept file uploads.
  - psycopg[binary]: the binary extra bundles libpq, so Render doesn't need a
    system library.
  - pytest (dev only): for tests on the permission and check rules, which the
    brief counts as a plus. httpx is already pulled in by supabase.

  For the Supabase project Arjun is creating now
  - Put Supabase in Singapore (ap-southeast-1) and pick Render's Singapore
    region too, so the DB is close.
  - Use the Session pooler connection string (port 5432) as DATABASE_URL. The
    direct db.<ref>.supabase.co host is IPv6-only and Render can't reach it.
  - Create a private bucket named po-pdfs. The service_role key stays on the
    server only.
  - Env var names: DATABASE_URL, SESSION_SECRET, SUPABASE_URL, 
    SUPABASE_SERVICE_ROLE_KEY, STORAGE_BUCKET, APP_ENV, SEED_PASSWORD.

  ---

  1. Definition of done

  Core A (25)
  - [ ] Login (4): username + password, hashed with bcrypt. Four seeded users:
    creator1, creator2, approver1 and lead1 (both roles). Their logins go in the
    README.
  - [ ] Server-side role and own-data checks (9):
    - No session → 401.
    - Anyone who isn't an Approver gets 403 on approve/reject.
    - Nobody can decide a PO they created.
    - A Creator can list, open, edit and submit only their own POs. Opening
      someone else's PO by ID returns 404.
    - Approvers see SUBMITTED POs from all creators and never edit them.
  - [ ] Status flow (8):
    - DRAFT→SUBMITTED→APPROVED or REJECTED; REJECTED→SUBMITTED on resubmit.
    - Edits are allowed only in DRAFT or REJECTED. A rejected PO is fixed and
      resubmitted, not uploaded again. APPROVED is final.
    - A second approve returns 409. A reject needs a reason.
    - The decision is atomic (the brief's good-to-have).
  - [ ] History (4): one entry per submit, resubmit, approve and reject, holding
    who, what, server time and remark. Shown on the PO page. Append-only.

  Core B (20)
  - [ ] Public URL + hosted DB (6): Render + Supabase Postgres, with
    UNIQUE(po_number) in the DB itself.
  - [ ] Object storage (4): PDFs live in Supabase Storage, not on the server's
    disk. The PDF reopens from the PO page through a private bucket and a signed
    URL (the bonus).
  - [ ] Health, errors, logs (4): /health returns 200 only when the DB is
    reachable, 503 otherwise. Users never see a stack trace. Errors are logged
    with a timestamp and message to Render's log viewer.
  - [ ] Secrets (2): env vars only, .env.example with names only, clean git
    history.
  - [ ] Request journey (4): a README section covering browser → API → storage →
    DB → response, plus a diagram.

  Part 1 (15)
  - [ ] L1 (8):
    - Upload one PDF of up to 5 MB and read its text layer for PO number, date,
      vendor and total.
    - Show an editable form. Save and show the extraction method.
    - If the PDF is a scan or garbled, say it can't be read automatically and
      leave the form empty.
    - Server checks: required fields; quantities and prices positive, with
      ₹1,24,500.00, Rs. 124500, INR 1,24,500 and 124,500 all parsed to the same
      value; line maths within ₹1; PO maths within ₹1, or "Line items not
      checked" when there are no lines; duplicates caught by the DB constraint
      with a neutral message.
    - Failed fields are highlighted. The checks run again on submit and block
      it.
  - [ ] L2 (7): SKU, description, quantity, unit price and line total for every
    row, in an editable table. Wrapped descriptions are joined.
  - [ ] Acceptance tests on the samples:
    - S1: PO-2026-001, 15-11-2026, 5 lines. MC-027's description wraps onto a
      second line. Total ₹2,54,200.00, passes every check.
    - S2: label P.O. #, date 20.11.2026, INR prefix, PO-2026-003. The lines add
      to 1,24,500 but the printed total is 1,42,500, so the total must be
      flagged.
    - S3: PO-2026-001 again, dated 15 Nov 2026, stamped "SIGNED COPY". Must
      return 409.
    - S4: the text layer is noise like ×¸÷¿«°. Must show "can't be read" and
      fall back to manual entry. Its real content: PO-2026-005, 22/11/2026, Sr.
      column, Rs. amounts, quantities like 1,200, Grand Total Rs. 1,91,400.00.

  README (5):
  - Name and admission number at the top.
  - Live URL and test logins.
  - Which Part 1 levels work.
  - How to run locally.
  - Diagram and request journey.
  - How a readable PDF is told from an unreadable one, plus an OCR plan.
  - The 401/403/404 choices and where each check lives.
  - Key decisions and libraries.
  - Known limitations and next steps.

  AI transcript (5, compulsory): an /export into ai-session/ plus share links
  (see §6).
  Submission: public repo <AdmissionNumber>_mCaffeine_FDE, committed as we go,
  by 28-11-2026 22:00 IST.

  2. Data model (db/schema.sql)

  users
    id bigint identity PK
    username text NOT NULL UNIQUE
    password_hash text NOT NULL                         -- bcrypt
    is_creator bool NOT NULL DEFAULT false
    is_approver bool NOT NULL DEFAULT false
    CHECK (is_creator OR is_approver)                   -- lead1 = both true

  purchase_orders
    id bigint identity PK
    po_number text UNIQUE                               -- NULL while a manual 
  draft is blank (PG allows many NULLs)
      CHECK (po_number = upper(btrim(po_number)) AND po_number <> '')
    po_date date                                        -- nullable in DRAFT; 
  required at submit
    vendor_name text
    document_total numeric(14,2)
    status text NOT NULL DEFAULT 'DRAFT' CHECK (status IN 
  ('DRAFT','SUBMITTED','APPROVED','REJECTED'))
    created_by bigint NOT NULL REFERENCES users
    extraction_method text NOT NULL CHECK (extraction_method IN 
  ('text_layer','manual'))
    pdf_path text NOT NULL                              -- storage key 
  pos/<uuid>.pdf
    pdf_filename text NOT NULL
    created_at, updated_at timestamptz NOT NULL DEFAULT now()

  line_items
    id bigint identity PK
    po_id bigint NOT NULL REFERENCES purchase_orders ON DELETE CASCADE
    line_no int NOT NULL, UNIQUE (po_id, line_no)
    sku text, description text
    quantity numeric(12,3), unit_price numeric(14,4), line_total numeric(14,2)  
  -- nullable; checks block submit

  po_actions                                            -- history
    id bigint identity PK
    po_id bigint NOT NULL REFERENCES purchase_orders    -- no cascade
    actor_id bigint NOT NULL REFERENCES users
    action text NOT NULL CHECK (action IN 
  ('CREATE','SUBMIT','RESUBMIT','APPROVE','REJECT'))
    from_status text, to_status text NOT NULL, remark text
    created_at timestamptz NOT NULL DEFAULT now()       -- DB server time
    CHECK (action <> 'REJECT' OR btrim(coalesce(remark,'')) <> '')
    + BEFORE UPDATE OR DELETE trigger that raises → append-only in the DB, not 
  just the API
  - Row level security: turned on for all four tables with no policies. Supabase
    automatically exposes tables in public through its REST API, and this
    blocks that. Our connection owns the tables, so it isn't affected.
  - Not stored: calculated_total, totals_match and check results. They're worked
    out on every read so they can't go stale.
  - unit_price has 4 decimal places because label and packaging prices can be
    fractions of a rupee (e.g. ₹0.355).

  3. Endpoints

  Checks always run in this order: 401 → 404 → 403 → 409 → 422 (logged in → can
  see it → is it your action → right status → valid input).

  "Visible" means created_by = me OR (me.is_approver AND status <> 'DRAFT').

  Request bodies are parsed loosely, and rules like the reject reason are
  checked inside our code. Otherwise FastAPI's own body validation could return
  422 before our 401. Error bodies are always {"error": "...", "issues"?: 
  [...]}.

  Endpoint: GET /health
  Who: public
  OK: 200 {status:"ok"}
  Failures: 503 DB unreachable (3 s timeout)
  ────────────────────────────────────────
  Endpoint: POST /api/login
  Who: public
  OK: 200 user
  Failures: 422 missing fields · 401 bad username/password (same message for
    both; dummy bcrypt run when the user doesn't exist; passwords over 72
    bytes → 401, not a crash)
  ────────────────────────────────────────
  Endpoint: POST /api/logout
  Who: anyone
  OK: 204
  Failures: —
  ────────────────────────────────────────
  Endpoint: GET /api/me
  Who: logged in
  OK: 200
  Failures: 401
  ────────────────────────────────────────
  Endpoint: GET /api/pos?status=
  Who: logged in
  OK: 200, visible POs only
  Failures: 401 · 422 bad status
  ────────────────────────────────────────
  Endpoint: POST /api/pos (multipart file)
  Who: is_creator
  OK: 201 DRAFT + checks + extraction note
  Failures: 401 · 403 not a creator · 413 >5 MB · 415 not %PDF- · 422 no file
    / unopenable · 409 "PO number X already exists" · 502 storage failed
  ────────────────────────────────────────
  Endpoint: GET /api/pos/{id}
  Who: visible
  OK: 200 PO + lines + checks + history + allowed_actions
  Failures: 401 · 404
  ────────────────────────────────────────
  Endpoint: PUT /api/pos/{id} (full header + lines)
  Who: owner
  OK: 200 PO + checks
  Failures: 401 · 404 · 403 not owner · 409 locked (SUBMITTED/APPROVED) · 409
    PO number exists · 422 unparseable value
  ────────────────────────────────────────
  Endpoint: POST /api/pos/{id}/submit {remark?}
  Who: owner
  OK: 200 SUBMITTED (logs SUBMIT or RESUBMIT)
  Failures: 401 · 404 · 403 · 409 not DRAFT/REJECTED · 422 failing checks +
    issues
  ────────────────────────────────────────
  Endpoint: POST /api/pos/{id}/approve {remark?}
  Who: approver, not the creator
  OK: 200 APPROVED
  Failures: 401 · 404 · 403 not approver · 403 own PO · 409 not SUBMITTED
  ────────────────────────────────────────
  Endpoint: POST /api/pos/{id}/reject {reason}
  Who: approver, not the creator
  OK: 200 REJECTED
  Failures: as approve, plus 422 empty or whitespace reason
  ────────────────────────────────────────
  Endpoint: GET /api/pos/{id}/pdf
  Who: visible
  OK: 302 to a signed URL (60 s)
  Failures: 401 · 404 · 502

  Some concrete cases:
  - creator2 opening creator1's PO → 404.
  - approver1 trying to approve a DRAFT → 404 (approvers can't see drafts).
  - creator1 approving their own PO → 403 (not an approver).
  - lead1 approving their own PO → 403.
  - approver1 editing a submitted PO → 403.
  - A second approve → 409.

  Upload order: validate → parse → INSERT (a duplicate fails here, before
  anything is stored) → upload to storage → COMMIT. If storage fails, the insert
  is rolled back.

  4. Where permission checks live

  app/permissions.py is the only module with authorization rules. It's pure
  functions with no DB or HTTP calls, so it's easy to unit-test:
  - TRANSITIONS: the brief's table as a dict of action → allowed from-statuses →
    to-status.
  - visible_sql(user) and can_view(user, po): the visibility rule, written once
    in SQL and once in Python, side by side.
  - check(action, user, po): raises Denied(404|403|409, message).
  - allowed_actions(user, po): drives which buttons the UI shows, so the UI
    can't drift from the server.

  app/auth.py only handles who you are (the session and current_user → 401).

  Every write route does the same thing: SELECT … FOR UPDATE → permissions.check
  → UPDATE + history INSERT in one transaction → COMMIT. The row lock makes two
  simultaneous approves safe: the second one waits, then sees APPROVED and gets
  409.

  The DB backs these rules up: unique po_number, the status CHECK, the
  reject-reason CHECK and the append-only trigger.

  5. Phased plan (~19 h of work, ~10 h buffer)

  #: 0
  Phase: requirements.txt (pinned), .env.example, app/main.py with / and
    /health, logging to stdout. Render web service, health check path set to
    /health.
  Done when: Public URL: /health gives 503 before DATABASE_URL is set and 200
    after
  h: 1.5
  ────────────────────────────────────────
  #: 1
  Phase: schema.sql, scripts/init_db.py, scripts/seed_users.py (passwords from
    env), auth.py (login, logout, me)
  Done when: curl: login → cookie → /api/me 200; no cookie → 401; wrong
    password → 401
  h: 2
  ────────────────────────────────────────
  #: 2
  Phase: permissions.py, checks.py, parse.py (money and day-first dates),
    pos.py (list, get, put, submit, approve, reject). pytest for every user ×
    status × action, and for the checks. Test POs come from a dev seed for
    now.
  Done when: pytest passes; curl script for all 4 users returns exactly the §3
    codes
  h: 4
  ────────────────────────────────────────
  #: 3
  Phase: storage.py, POST /api/pos (method = manual for now), /pdf signed
    redirect
  Done when: Upload → DRAFT → PDF opens; a duplicate upload leaves no file in
    the bucket
  h: 1.5
  ────────────────────────────────────────
  #: 4
  Phase: extract.py: readability test (enough text, ≥80% normal characters, at
    least one PO keyword), L1 header and total, then L2 lines with wrapped
    descriptions joined
  Done when: All four samples behave as listed in §1
  h: 3
  ────────────────────────────────────────
  #: 5
  Phase: static/: login, list + upload, PO page (form, lines table, red
    fields, history, PDF link, buttons from allowed_actions), shared app.js
    fetch wrapper that sends 401s to login
  Done when: Happy path and reject → resubmit work by clicking only, as each
    of the four users
  h: 3
  ────────────────────────────────────────
  #: 6
  Phase: Hardening: error handlers (friendly JSON with a reference ID, full
    traceback to the log), one log line per request (method, path, status, ms,
    user), an early 413 check on Content-Length, cookies set https_only and
    SameSite=Lax, RLS on, rebuild from a fresh DB, git log -p secret scan,
    reset the live DB to the four users
  Done when: Removing DATABASE_URL on Render gives a 503 and a readable log
    line, which is the "Approve is failing on Monday" drill
  h: 2
  ────────────────────────────────────────
  #: 7
  Phase: README and transcript exports
  Done when: Every README item from §1 ticked
  h: 1.5

  6. Ambiguities and assumptions

  1. 403 vs 404: a PO you can't see returns 404, because IDs are sequential and
     a 403 would confirm the PO exists. 403 is only for a PO you can see where
     the action isn't yours.
  2. What approvers see: every non-DRAFT PO, with the SUBMITTED queue as the
     default view. APPROVED and REJECTED POs are read-only for audit. Drafts are
     private to their creator.
  3. Duplicates: a duplicate upload returns 409 and saves nothing. An edit that
     changes the PO number to one that exists also returns 409. PO numbers are
     trimmed and uppercased first. A signed copy does not replace the unsigned
     one; that goes in the README as a next step.
  4. "Line items not checked" is a warning, not a blocker, since a header-only
     PO is valid at L1. The approver sees it too.
  5. "Within ₹1" means a difference of ₹1.00 or less. The total must also be
     above 0, and each line needs a quantity, unit price and line total.
  6. Unreadable PDFs still create a DRAFT with method manual, empty fields and
     the PDF stored. A partly readable PDF is marked text_layer, and its blank
     fields are flagged.
  7. OCR: skip it. Tesseract is a system program, Render's native Python runtime
     can't install it without Docker, and RAM is 512 MB. The README will
     explain how we'd add it.
  8. History records the upload (CREATE) and the four transitions, but not
     field-by-field edits. Resubmitting without changes is allowed if the checks
     pass.
  9. Remarks are optional on submit and approve. A reject reason is required and
     enforced in both the route and the DB.
  10. Dates:
      - The API uses ISO dates and the UI shows DD-MM-YYYY.
      - Timestamps are shown in IST.
      - The date field is a text box, not <input type=date>, because browsers
        may display that as MM/DD.
      - The server reads typed dates with the same day-first parser as PDFs.
  11. Money in JSON is sent as strings in both directions. FastAPI turns Decimal
      into float when it returns plain dicts, so we convert explicitly.
  12. Test passwords have to appear in the README because the brief requires the
      logins. They're demo credentials, read from env by the seed script, never
      in code.
  13. Live DB at handover: it will hold only the four users. The first
      reviewer's sample 1 upload uses up PO-2026-001, so the next reviewer
      gets 409. Arjun should make 2–3 extra test POs (e.g. Google Docs → PDF,
      with different labels and numbers); this also covers "POs you make
      yourself".
  14. Transcript: the brief asks for one session, but this build uses two (yours
      and mine). Export both into ai-session/ with one line explaining the
      split. Arjun's own review decisions should be visible in yours, because
      that's what the 5 marks judge.
  15. Admission number: I need it for the repo name and the README header.

❯ Good plan. I checked it against the brief; mostly agreed, including FOR       
  UPDATE for atomic decisions, money as strings in JSON, and RLS. Libraries     
  approved: uvicorn, itsdangerous, python-multipart, psycopg[binary], pytest    
  (dev). Corrections before we lock it:                                         
                                                                                
  1. Approve/reject precedence is wrong for non-approvers. Brief rule 2 says    
  "Only Approvers can approve or reject (403 for anyone else)". With your       
  order, creator2 approving creator1's SUBMITTED PO gets 404, and a grader      
  testing exactly that will mark it wrong. For approve/reject the order is: 401 
  → 403 not an approver → 404 not visible → 403 own PO → 409 not SUBMITTED →    
  422 empty reason. Everything else keeps 401 → 404 → 403 → 409 → 422.          
  2. Don't set Render's health check path to /health. Render uses it to decide  
  whether a deploy succeeded and whether to restart the instance. If the DB is  
  down, deploys fail and the app restart-loops, so users get Render's error     
  page instead of our friendly message and logs. /health stays exactly as the   
  brief describes (200 only when the DB answers, 503 otherwise) and is what we  
  and an uptime monitor call. Render's health check stays unset. That also      
  makes your "503 before DATABASE_URL is set" demo actually work on Render.     
  3. Merge seed_users.py into scripts/init_db.py: apply schema.sql (safe to     
  re-run) and seed the four users. With --reset it drops everything first, but  
  only if also given --confirm <supabase-project-ref>.                          
  4. The curl smoke script (scripts/smoke_permissions.py BASE_URL) must also    
  fire two approves concurrently and expect exactly one 200 and one 409.        
  5. Local dev binds 127.0.0.1 (uvicorn's default). Only the Render start       
  command uses 0.0.0.0:$PORT.                                                   
  6. This session runs in a mode where CLAUDE.md is not auto-loaded. At the     
  start of every phase, re-read CLAUDE.md and docs/PLAN.md yourself.            
                                                                                
  Admission number: Arjun will give it to me; leave a placeholder.              
                                                                                
  Then:                                                                         
  a) Write the final plan, with these corrections, to docs/PLAN.md. Create      
  CLAUDE.md with the stack, the non-negotiables, the never-read-.env rule, the  
  status-code precedence, and "commit at the end of every phase".               
  b) Do Phase 0 locally: pinned requirements.txt, .env.example (names only),    
  app/main.py with / and /health, stdout logging with timestamps, the global    
  error handler (error id in the response, traceback in the log only), and the  
  Render build/start commands written down in docs/DEPLOY.md.                   
  c) Show me: pip install succeeds; /health returns 503 with no DATABASE_URL    
  (there's no .env yet); a deliberately raised error returns the friendly body  
  with an error id and no trace, while the log has the traceback.               
  d) Commit (two commits: plan docs, then Phase 0 code).                        

⏺ I'll install the approved packages first so I can pin exact versions.

  Ran 1 shell command (ctrl+o to expand)

⏺ While pip runs, I'll write the plan docs.

⏺ Write(docs/PLAN.md)
  ⎿  Wrote 322 lines to docs/PLAN.md
       1 # PO approval tool: build plan
       2 
       3 Candidate: Arjun Bhandary · Admission number: `<ADMISSION_NUMBER
         >` · Repo: `<ADMISSION_NUMBER>_mCaffeine_FDE`
       4 Deadline: 28-11-2026, 22:00 IST. Brief: `_brief/brief.pdf` (giti
         gnored, not for the repo).
       5 
       6 A creator uploads a PO PDF. The app reads digital PDFs, checks t
         he maths and duplicates, the creator fixes
       7 what is flagged and submits, an approver who is not the creator 
     … +316 lines (~21 KB) (ctrl+o to expand)

⏺ Write(CLAUDE.md)
  ⎿  Wrote 59 lines to CLAUDE.md
       1 # CLAUDE.md
       2 
       3 PO approval tool for the PEP Brands FDE take-home. The full plan
          is in `docs/PLAN.md` and deploy notes are in
       4 `docs/DEPLOY.md`. The brief is `_brief/brief.pdf` (gitignored, n
         ever commit it).
       5 
       6 ## How we work
       7 
       8 - **At the start of every phase, re-read this file and `docs/PLA
     … +52 lines (~3 KB) (ctrl+o to expand)

  Ran 1 shell command (ctrl+o to expand)

⏺ Still installing. Writing the Phase 0 code in the meantime.

⏺ Write(app/__init__.py)
  ⎿  Wrote 1 line to app/__init__.py
      1 (No content)

⏺ Write(app/config.py)
  ⎿  Wrote 18 lines to app/config.py
      1 """Settings, read from environment variables.
      2 
      3 Locally, python-dotenv fills them from .env in the project root. 
        On Render there is no .env file;
      4 the values come from the service's Environment tab. Values are ne
        ver logged, only whether they are set.
      5 """
      6 import os
      7 from pathlib import Path
      8 
     … +10 lines (ctrl+o to expand)

⏺ Write(app/db.py)
  ⎿  Wrote 9 lines to app/db.py
      1 """Database connections: one short-lived psycopg connection per u
        se."""
      2 import psycopg
      3 
      4 from app import config
      5 
      6 
      7 def connect() -> psycopg.Connection:
      8     # Fail after 5 s instead of hanging when the database can't b
        e reached.
     … +1 line (ctrl+o to expand)

⏺ Write(app/main.py)
  ⎿  Wrote 83 lines to app/main.py
      1 """FastAPI app: logging, error handling and the health check."""
      2 import logging
      3 import sys
      4 import uuid
      5 
      6 import psycopg
      7 from fastapi import FastAPI, Request
      8 from fastapi.responses import JSONResponse
      9 from starlette.exceptions import HTTPException as StarletteHTTPEx
        ception
     … +74 lines (ctrl+o to expand)

⏺ Write(tests/test_phase0.py)
  ⎿  Wrote 46 lines to tests/test_phase0.py
       1 """Phase 0: health check and error handling."""
       2 import logging
       3 
       4 from fastapi.testclient import TestClient
       5 
       6 from app import config
       7 from app.main import app
       8 
       9 
      10 @app.get("/_test/boom")  # test-only route: exists only while th
     … +37 lines (~1 KB) (ctrl+o to expand)

⏺ Write(pytest.ini)
  ⎿  Wrote 3 lines to pytest.ini
      1 [pytest]
      2 pythonpath = .
      3 testpaths = tests

⏺ Write(.env.example)
  ⎿  Wrote 19 lines to .env.example
       1 # Names only. Copy to .env for local development (never commit .
         env).
       2 # On Render, set the same names in the service's Environment tab
         .
       3 
       4 # development locally, production on Render
       5 APP_ENV=
       6 
       7 # Supabase > Connect > Session pooler URI (port 5432), with ?ssl
         mode=require appended
     … +12 lines (ctrl+o to expand)

⏺ Write(docs/DEPLOY.md)
  ⎿  Wrote 59 lines to docs/DEPLOY.md
       1 # Deploy: Render + Supabase
       2 
       3 ## Supabase (Arjun)
       4 
       5 - **Region:** Singapore (ap-southeast-1), the same region as the
          Render service.
       6 - **`DATABASE_URL`:** Project > Connect > **Session pooler** URI
          (port 5432), with `?sslmode=require` appended.
       7   - Not the direct `db.<ref>.supabase.co` host: it is IPv6-only 
         and Render can't reach it.
     … +52 lines (ctrl+o to expand)

  Ran 2 shell commands (ctrl+o to expand)

⏺ Nothing has installed after several minutes, which looks like a network stall.
  Stopping it to diagnose.

⏺ Stop Task
  ⎿  test -e .env && echo ".env exists" || echo "no .env"; .venv/bin/pip
     install --quiet fastapi uvicorn itsdangerous python-multipart
     "psycopg[binary]" bcrypt supab… · stopped

  Ran 1 shell command (ctrl+o to expand)

⏺ PyPI is reachable from curl. Retrying pip with progress output and a timeout
  so a stall shows up.

  Ran 1 shell command (ctrl+o to expand)

⏺ fastapi installed fine on its own. Installing the rest the same way.
  Ran 3 shell commands (ctrl+o to expand)

⏺ All approved packages are installed; the earlier stall didn't recur. Pinning
  them now.

⏺ Write(requirements.txt)
  ⎿  Wrote 10 lines to requirements.txt
       1 # Runtime dependencies (what Render installs). Top-level package
         s only, pinned exactly.
       2 fastapi==0.165.0          # web framework (brings Starlette + Py
         dantic)
       3 uvicorn==0.54.0           # server that runs the FastAPI app
       4 itsdangerous==2.2.0       # signs the session cookie (needed by 
         Starlette's SessionMiddleware)
       5 python-multipart==0.0.34  # lets FastAPI read file uploads
       6 psycopg[binary]==3.3.9    # Postgres driver; the binary extra bu
         ndles libpq
     … +4 lines (ctrl+o to expand)

⏺ Write(requirements-dev.txt)
  ⎿  Wrote 3 lines to requirements-dev.txt
      1 # Local development and tests. FastAPI's TestClient uses httpx, w
        hich supabase already installs.
      2 -r requirements.txt
      3 pytest==9.2.0

⏺ Proving the pinned file installs cleanly from scratch (the way Render will run
  it) in a throwaway venv outside the repo, and in the project venv:

  Ran 1 shell command (ctrl+o to expand)

⏺ Install works. Running the tests:

  Ran 4 shell commands (ctrl+o to expand)

⏺ Stop Task
  ⎿  env -u DATABASE_URL PYTHONPATH=/Users/arjbhan/mcaffeine_fde
     .venv/bin/uvicorn demo_app:app --app-dir /tmp/phase0demo.wklW --port
     8765 > /tmp/phase0demo.wklW/ser… · stopped

  Ran 2 shell commands (ctrl+o to expand)

⏺ Stop Task
  ⎿  env -u DATABASE_URL PYTHONPATH=/Users/arjbhan/mcaffeine_fde
     .venv/bin/uvicorn demo_app:app --app-dir /tmp/phase0demo.wklW --port
     8765 > /tmp/phase0demo.wklW/ser… · stopped

⏺ Write(app/db.py)
  ⎿  Added 10 lines, removed 2 lines
       5  
       6  
       7  def connect() -> psycopg.Connection:
       8 -    # Fail after 5 s instead of hanging when the database can't
         - be reached.                                                   
       9 -    return psycopg.connect(config.DATABASE_URL, connect_timeout
         -=5)                                                            
       8 +    try:                                                       
       9 +        # Fail after 5 s instead of hanging when the database c
         +an't be reached.                                               
      10 +        return psycopg.connect(config.DATABASE_URL, connect_tim
         +eout=5)                                                        
      11 +    except psycopg.ProgrammingError:                           
      12 +        # A malformed URL makes libpq quote part of it in the e
         +rror message, and that part can be                             
      13 +        # the password. Replace the message so the URL never re
         +aches the logs ("from None" also                               
      14 +        # drops the original exception from the traceback).    
      15 +        raise psycopg.ProgrammingError(                        
      16 +            "DATABASE_URL is malformed (expected postgresql://u
         +ser:password@host:port/dbname)"                                
      17 +        ) from None                                            

⏺ Update(tests/test_phase0.py)
  ⎿  Added 10 lines
      29      assert r.status_code == 503
      30  
      31  
      32 +def test_malformed_database_url_never_reaches_the_log(monkeypat
         +ch, caplog):                                                   
      33 +    # No postgresql:// scheme, so libpq would normally quote th
         +is text back in its error.                                     
      34 +    monkeypatch.setattr(config, "DATABASE_URL", "user:hunter2@d
         +b.example.com?sslmode=require")                                
      35 +    with caplog.at_level(logging.ERROR, logger="app"):         
      36 +        r = client.get("/health")                              
      37 +    assert r.status_code == 503                                
      38 +    assert "DATABASE_URL is malformed" in caplog.text          
      39 +    assert "hunter2" not in caplog.text                        
      40 +                                                               
      41 +                                                               
      42  def test_unhandled_error_is_friendly_and_traceback_is_logged(ca
          plog):
      43      with caplog.at_level(logging.ERROR, logger="app"):
      44          r = client.get("/_test/boom")

⏺ Confirming the test would catch the leak without the fix, then running the
  suite:

  Ran 3 shell commands (ctrl+o to expand)

⏺ Demo done. Cleaning up, then adding one rule to CLAUDE.md about the leak path
  before committing.

⏺ Stop Task
  ⎿  DATABASE_URL= PYTHONPATH=/Users/arjbhan/mcaffeine_fde
     .venv/bin/uvicorn demo_app:app --app-dir /tmp/phase0demo.wklW --port
     8765 > /tmp/phase0demo.wklW/server.lo… · stopped

⏺ Update(CLAUDE.md)
  ⎿  Added 2 lines, removed 1 line
      32    `Decimal` as float in plain dicts, so serialise money explici
          tly.
      33  - **Dates:** stored ISO, shown DD-MM-YYYY, parsed day-first.
      34  - **Secrets:** none in code, git history, logs or chat. `.env.e
          xample` has names only. Log whether a setting
      35 -  is set, never its value.                                     
      35 +  is set, never its value. Always connect through `app/db.conne
         +ct()`: a malformed `DATABASE_URL` makes psycopg                
      36 +  quote part of the URL (possibly the password) in its error, a
         +nd `connect()` replaces that message.                          
      37  - **NEVER open, cat, print, grep, source, diff or otherwise rea
          d `.env`.** Arjun manages it. Only check that it
      38    exists (`test -e .env`). Never print `os.environ` or config v
          alues.
      39  - **Users never see a stack trace.** Unhandled errors return `{
          "error", "error_id"}`, and the traceback goes to

  Ran 1 shell command (ctrl+o to expand)

⏺ .env is ignored and untracked. Committing the plan docs first, after a quick
  secret-pattern scan of everything about to be committed:

  Ran 1 shell command (ctrl+o to expand)

⏺ The only match is the format hint in db.py's error message, not a secret.
  Committing:

  Ran 1 shell command (ctrl+o to expand)

⏺ Phase 0 is done and committed in two commits on main: 15aff9d (plan docs) and
  3e32ee7 (Phase 0 code). I committed straight to main because Render deploys
  from it and you push.

  Results
  - pip install works. The pinned requirements.txt installed cleanly into a
    fresh Python 3.12.7 venv, the way Render will build it, and pip check found
    no conflicts.
  - /health returns 503 with no DATABASE_URL: body
    {"status":"error","database":"unreachable"}, and the log says Health check 
    failed: DATABASE_URL is not set.
  - The deliberate error returns a friendly body: {"error":"Something went wrong
    on our side…","error_id":"40acf118"} with no trace. The log has ERROR app: 
    Unhandled error 40acf118 on GET /boom followed by the full traceback ending
    in RuntimeError: deliberate test error. That route lived in a throwaway file
    outside the repo, now deleted.
  - pytest: 5 passed. The tests cover the missing URL, an unreachable DB, a
    malformed URL, the error handler and the 404 error shape.

  Problem found and fixed
  - A .env appeared mid-session, so the app loaded it and my first "no
    DATABASE_URL" run actually used a URL. I didn't open the file.
  - psycopg quotes part of a malformed URL in its error message. The value in
    that .env isn't a valid URL yet: the log showed the placeholder text
    PASTE_SESSION_POOLER_URI_HERE?sslmode. With a real URL pasted without
    postgresql://, the password would have gone into Render's logs. I checked
    that raw psycopg does this with a test password.
  - Fix: db.connect() now replaces that message, a test checks the password
    never reaches the log, and CLAUDE.md now says to always connect through
    db.connect().
  - For Arjun: the DATABASE_URL in .env still needs the real Session pooler URI.

  One change to the plan, yours to veto: I swapped phases 2 and 3, so upload +
  storage now comes before workflow. Upload is the only way a PO is created, so
  the workflow routes and the smoke script need it first. The swap avoids a
  fake-data seed. It's written in docs/PLAN.md §5.

  Minor
  - TestClient warns that Starlette wants httpx2 instead of httpx. It still
    works; switching would mean adding a library.
  - Uvicorn's own startup and access lines have no timestamps. Our app's lines
    do, and Render adds its own. The Phase 6 request log will replace uvicorn's
    access log.

  Next (Arjun): push, then create the Render service as in docs/DEPLOY.md,
  leaving the health check path empty. Check /health returns 503, then add
  DATABASE_URL and check it returns 200. After that I'll start Phase 1.

❯ Reviewed Phase 0 and pushed it to GitHub. Good catch on the malformed-URL     
  leak, and the phase swap (upload/storage before workflow) is approved.        
                                                                                
  Arjun is filling in .env right now. Start by calling /health locally. If it   
  returns 503, write the code and unit tests for this phase but don't touch the 
  database; tell me, and I'll re-run the DB steps once it's ready.              
                                                                                
  Phase 1: schema and login. Re-read CLAUDE.md and docs/PLAN.md first.          
  - db/schema.sql per the plan:                                                 
    - CHECK constraints for status and action values.                           
    - Positive qty and price where present.                                     
    - po_number unique and normalized (upper/trim, non-empty).                  
    - The reject-needs-reason CHECK.                                            
    - A trigger that makes po_actions append-only (UPDATE/DELETE raise).        
    - RLS enabled on every table with no policies.                              
  - scripts/init_db.py:                                                         
    - Applies schema.sql; safe to re-run.                                       
    - Seeds creator1, creator2 (creator), approver1 (approver), lead1 (creator  
  + approver) with SEED_PASSWORD; idempotent.                                   
    - --reset drops everything first, and only runs if also given --confirm     
  <project-ref>, where the ref is checked against the one in DATABASE_URL's     
  host or user. Never print the URL.                                            
  - app/auth.py:                                                                
    - POST /api/login, POST /api/logout, GET /api/me.                           
    - bcrypt directly.                                                          
    - SessionMiddleware with SESSION_SECRET (fail fast at startup if it's       
  missing), max_age 8h, https_only when APP_ENV=production, same_site lax.      
    - The cookie holds only the user id. Roles are re-read from the DB on every 
  request; a deleted user gets 401.                                             
    - The same 401 message for an unknown user and a wrong password.            
    - current_user dependency → 401.                                            
                                                                                
  Show me evidence, with real HTTP calls against a local server on 127.0.0.1:   
  - login as each of the four users → 200, with the right roles from /me        
  - wrong password → 401; unknown user → 401 with the same message              
  - /me without cookie → 401                                                    
  - /me with a tampered cookie → 401                                            
  - logout, then /me → 401                                                      
  - an UPDATE and a DELETE on po_actions fail at the DB level (insert one       
  throwaway action row via SQL first if you need one, and note the brief allows 
  it)                                                                           
  - password_hash starts with $2b$                                              
  - init_db.py run twice is a no-op the second time                             
                                                                                
  Then pytest and commit. Keep the reply short: the evidence table and anything 
  I need to decide.                                                             

  Read 2 files (ctrl+o to expand)

⏺ Both re-read. Checking /health against the real app locally:

  Listed 1 directory, ran 1 shell command (ctrl+o to expand)

⏺ No local Postgres, so the schema gets its first real run once Supabase is
  ready. Writing Phase 1:

⏺ Write(db/schema.sql)
  ⎿  Wrote 98 lines to db/schema.sql
       1 -- PO approval tool: database schema (Postgres on Supabase).
       2 -- Safe to re-run: every statement is IF NOT EXISTS / OR REPLACE
         , so a second run changes nothing.
       3 -- There is no migration tool: to change an existing table, run 
         scripts/init_db.py --reset (wipes all data).
       4 
       5 -- People who can log in. Roles are two flags; lead1 has both.
       6 CREATE TABLE IF NOT EXISTS users (
       7     id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KE
         Y,
     … +91 lines (ctrl+o to expand)

⏺ Write(app/config.py)  ⎿  Added 3 lines
      16  
      17  # Not required at startup: without it the app still runs and /h
          ealth reports 503.
      18  DATABASE_URL = os.environ.get("DATABASE_URL", "")
      19 +                                                               
      20 +# Required: signs the session cookie. app/main.py refuses to st
         +art without it.                                                
      21 +SESSION_SECRET = os.environ.get("SESSION_SECRET", "")          

⏺ Write(app/db.py)
  ⎿  Added 10 lines, removed 1 line
       1  """Database connections: one short-lived psycopg connection per
           use."""
       2  import psycopg
       3 +from psycopg.rows import dict_row                              
       4  
       5  from app import config
       6  
       7  
       8  def connect() -> psycopg.Connection:
       9 +    """Open a connection whose queries return rows as dicts.   
      10 +                                                               
      11 +    Use it as `with db.connect() as conn:`. That block is one t
         +ransaction: it commits when the block                          
      12 +    ends normally and rolls back if an exception escapes.      
      13 +    """                                                        
      14 +    if not config.DATABASE_URL:                                
      15 +        # Without this, psycopg would quietly try a local Postg
         +res socket instead.                                            
      16 +        raise psycopg.OperationalError("DATABASE_URL is not set
         +")                                                             
      17      try:
      18          # Fail after 5 s instead of hanging when the database c
          an't be reached.
      10 -        return psycopg.connect(config.DATABASE_URL, connect_tim
         -eout=5)                                                        
      19 +        return psycopg.connect(config.DATABASE_URL, connect_tim
         +eout=5, row_factory=dict_row)                                  
      20      except psycopg.ProgrammingError:
      21          # A malformed URL makes libpq quote part of it in the e
          rror message, and that part can be
      22          # the password. Replace the message so the URL never re
          aches the logs ("from None" also

⏺ Write(app/auth.py)
  ⎿  Wrote 133 lines to app/auth.py
       1 """Authentication: who is calling? Login, logout, /api/me, and t
         he current_user dependency (401).
       2 
       3 What a logged-in user may do (authorization) is decided in app/p
         ermissions.py, not here.
       4 
       5 The session is Starlette's SessionMiddleware: a cookie signed wi
         th SESSION_SECRET that holds only the
       6 user id. Nothing else is trusted from the cookie. The user's row
         , including roles, is read from the
     … +127 lines (ctrl+o to expand)

⏺ Update(db/schema.sql)
  ⎿  Added 1 line, removed 1 line
      54  -- Action history: who did what to which PO, and when (database
           server time). Append-only.
      55  CREATE TABLE IF NOT EXISTS po_actions (
      56      id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY
          ,
      57 -    po_id       bigint NOT NULL REFERENCES purchase_orders (id)
         -,   -- no cascade: history outlives nothing                    
      57 +    po_id       bigint NOT NULL REFERENCES purchase_orders (id)
         +,   -- no cascade: a PO with history can't be deleted          
      58      actor_id    bigint NOT NULL REFERENCES users (id),
      59      action      text NOT NULL,
      60      from_status text,                                          
          -- NULL for CREATE

⏺ Write(app/main.py)
  ⎿  Added 39 lines, removed 14 lines
       1 -"""FastAPI app: logging, error handling and the health check.""
         -"                                                              
       1 +"""FastAPI app: logging, sessions, error handling, the health c
         +heck and the API routers."""                                   
       2  import logging
       3  import sys
       4  import uuid
       5  
       6  import psycopg
       7  from fastapi import FastAPI, Request
       8 +from fastapi.exceptions import RequestValidationError          
       9  from fastapi.responses import JSONResponse
      10  from starlette.exceptions import HTTPException as StarletteHTTP
          Exception
      11 +from starlette.middleware.sessions import SessionMiddleware    
      12  
      11 -from app import config, db                                     
      13 +from app import auth, config, db                               
      14  
      15  # Everything the app logs goes to stdout (what Render's log vie
          wer shows) with a timestamp.
      16  logging.basicConfig(
     ...
      21  )
      22  log = logging.getLogger("app")
      23  
      24 +# Fail fast: without a stable secret every restart would silent
         +ly log everyone out, and a short one                           
      25 +# could be guessed, letting someone forge a cookie for any user
         + id.                                                           
      26 +if len(config.SESSION_SECRET) < 32:                            
      27 +    raise RuntimeError("SESSION_SECRET must be set to a random 
         +string of at least 32 characters. Not starting.")              
      28 +                                                               
      29  app = FastAPI(title="PEP Brands PO tool")
      30  
      31  log.info(
     ...
      35  )
      36  
      37  
      31 -# --- Error handling ------------------------------------------
         --------------------------------------                          
      38 +# --- Middleware (the last one registered runs first) ---------
         +-------------------------------------                          
      39  
      40 +app.add_middleware(                                            
      41 +    SessionMiddleware,                                         
      42 +    secret_key=config.SESSION_SECRET,                          
      43 +    max_age=8 * 60 * 60,                        # 8 h; older co
         +okies are rejected even if replayed                            
      44 +    same_site="lax",                            # not sent on c
         +ross-site POSTs, which blocks CSRF                             
      45 +    https_only=config.APP_ENV == "production",  # Secure flag o
         +n Render; plain http works locally                             
      46 +)                                                              
      47 +                                                               
      48 +                                                               
      49  @app.middleware("http")
      50  async def catch_unhandled_errors(request: Request, call_next):
      51      """Last line of defence: an exception no route handled beco
          mes a friendly 500 with an error id.
      52      The traceback goes to the log only, under the same id, so a
           user's report can be matched to it.
      37 -    Keep this the outermost middleware (register any other midd
         -leware above it in this file)."""                              
      53 +    Registered last, so it wraps every other middleware."""    
      54      try:
      55          return await call_next(request)
      56      except Exception:
     ...
      66          )
      67  
      68  
      69 +# --- Expected errors: always {"error": "..."} ----------------
         +-------------------------------------                          
      70 +                                                               
      71  @app.exception_handler(StarletteHTTPException)
      72  async def http_error(request: Request, exc: StarletteHTTPExcept
          ion):
      55 -    """Expected errors (404, 405, and our own 401/403/409 later
         -) all use the shape {"error": "..."}."""                       
      73 +    """404, 405 and our own 401/403/409/422 all use the shape {
         +"error": "..."}."""                                            
      74      return JSONResponse(status_code=exc.status_code, content={"
          error": exc.detail}, headers=exc.headers)
      75  
      76  
      77 +@app.exception_handler(RequestValidationError)                 
      78 +async def validation_error(request: Request, exc: RequestValida
         +tionError):                                                    
      79 +    """Body FastAPI couldn't parse (bad JSON, wrong types). Fas
         +tAPI's own reply echoes the input back,                        
      80 +    which could include a password, so we list only the field a
         +nd the problem."""                                             
      81 +    issues = [                                                 
      82 +        {"field": ".".join(str(part) for part in err["loc"] if 
         +part != "body"), "message": err["msg"]}                        
      83 +        for err in exc.errors()                                
      84 +    ]                                                          
      85 +    return JSONResponse(status_code=422, content={"error": "Som
         +e fields are missing or invalid.", "issues": issues})          
      86 +                                                               
      87 +                                                               
      88  # --- Routes --------------------------------------------------
          -------------------------------------
      89  
      90 +app.include_router(auth.router)                                
      91 +                                                               
      92 +                                                               
      93  @app.get("/")
      94  def hello():
      95      return {"message": "PEP Brands PO tool is running"}
     ...
       99  def health():
      100      """200 only if the database answers a query, 503 otherwise
           . Meant for us and uptime monitors;
      101      deliberately NOT set as Render's health check path (see do
           cs/DEPLOY.md)."""
       70 -    if not config.DATABASE_URL:                               
       71 -        log.error("Health check failed: DATABASE_URL is not se
          -t")                                                           
       72 -        return unhealthy()                                    
      102      try:
      103          with db.connect() as conn:
      104              conn.execute("SELECT 1")
      105      except psycopg.Error as exc:
       77 -        log.error("Health check failed: database unreachable: 
          -%s", exc)                                                     
       78 -        return unhealthy()                                    
      106 +        log.error("Health check failed: %s", exc)             
      107 +        return JSONResponse(status_code=503, content={"status"
          +: "error", "database": "unreachable"})                        
      108      return {"status": "ok", "database": "ok"}
       80 -                                                              
       81 -                                                              
       82 -def unhealthy() -> JSONResponse:                              
       83 -    return JSONResponse(status_code=503, content={"status": "e
          -rror", "database": "unreachable"})                            

⏺ Write(scripts/init_db.py)
  ⎿  Wrote 95 lines to scripts/init_db.py
       1 """Create the tables and the four demo users. Safe to re-run: th
         e second run changes nothing.
       2 
       3 Run from the project root:
       4     .venv/bin/python scripts/init_db.py
       5     .venv/bin/python scripts/init_db.py --reset --confirm <supab
         ase-project-ref>   # DELETES ALL DATA first
       6 
       7 Reads DATABASE_URL and SEED_PASSWORD from the environment (.env 
         locally) and never prints either.
     … +88 lines (ctrl+o to expand)

⏺ Now the tests. A conftest pins the env so unit tests can never reach a real DB
  or use real secrets:

⏺ Write(tests/conftest.py)
  ⎿  Wrote 11 lines to tests/conftest.py
       1 """Runs before any test module imports the app.
       2 
       3 Unit tests must never touch a real database or use real secrets.
          These values are set before app.config
       4 loads .env, and python-dotenv never overrides a variable that is
          already set, so whatever is in .env is
       5 ignored for these three.
       6 """
       7 import os
       8 
     … +3 lines (ctrl+o to expand)

⏺ Write(tests/test_auth.py)
  ⎿  Wrote 163 lines to tests/test_auth.py
       1 """Login, logout, /api/me and current_user.
       2 
       3 The two database lookups in app.auth are swapped for an in-memor
         y user table, so these tests never
       4 touch a database. Everything else (bcrypt, the signed cookie, th
         e routes) is the real code.
       5 """
       6 import base64
       7 import json
       8 import os
     … +155 lines (ctrl+o to expand)

⏺ Write(tests/test_init_db.py)
  ⎿  Wrote 54 lines to tests/test_init_db.py
       1 """scripts/init_db.py: the --reset safety checks. None of these 
         may reach the database."""
       2 import sys
       3 
       4 import pytest
       5 
       6 from app import config, db
       7 from scripts import init_db
       8 
       9 POOLER_URL = "postgresql://postgres.abcdefghij:pw@aws-0-ap-south
     … +46 lines (~2 KB) (ctrl+o to expand)

  Ran 1 shell command (ctrl+o to expand)

⏺ One test bug: the app's startup log line also goes to stdout. The test should
  read only the last line.

⏺ Update(tests/test_auth.py)
  ⎿  Added 3 lines, removed 2 lines
      159  
      160  
      161  def test_cookie_is_https_only_in_production_only():
      162 -    assert import_app(APP_ENV="production").stdout.strip() == 
          -"True"                                                        
      163 -    assert import_app(APP_ENV="development").stdout.strip() ==
          - "False"                                                      
      162 +    # The last line is our print; the app's startup log line c
          +omes before it.                                               
      163 +    assert import_app(APP_ENV="production").stdout.splitlines(
          +)[-1] == "True"                                               
      164 +    assert import_app(APP_ENV="development").stdout.splitlines
          +()[-1] == "False"                                             

  Ran 1 shell command (ctrl+o to expand)

⏺ 33 tests pass. Before reporting, I'm checking one behaviour I suspect: whether
  a cookie copied before logout still works afterwards, since the session is
  stateless.

  Ran 2 shell commands (ctrl+o to expand)

⏺ Everything I can show without the DB works. Updating the docs for the new
  constraints and commands, then committing:

⏺ Update(docs/PLAN.md)
  ⎿  Added 1 line, removed 1 line
      122  ```
      123  users
      124    id bigint identity PK
      125 -  username text NOT NULL UNIQUE                               
      125 +  username text NOT NULL UNIQUE, CHECK (username = lower(btrim
          +(username)) AND username <> '')                               
      126    password_hash text NOT NULL                         -- bcryp
           t
      127    is_creator bool NOT NULL DEFAULT false
      128    is_approver bool NOT NULL DEFAULT false

⏺ Update(docs/PLAN.md)
  ⎿  Added 2 lines
      148    line_no int NOT NULL, UNIQUE (po_id, line_no)
      149    sku text, description text
      150    quantity numeric(12,3), unit_price numeric(14,4), line_total
            numeric(14,2)   -- nullable; checks block submit
      151 +  CHECK (quantity IS NULL OR quantity > 0), CHECK (unit_price 
          +IS NULL OR unit_price > 0)                                    
      152 +    -- so a PUT with qty/price <= 0 must answer 422 itself (Ph
          +ase 3), not let the DB raise a 500                            
      153  
      154  po_actions                                            -- histo
           ry
      155    id bigint identity PK

⏺ Update(docs/PLAN.md)
  ⎿  Added 3 lines, removed 2 lines
      158    action text NOT NULL CHECK (action IN ('CREATE','SUBMIT','RE
           SUBMIT','APPROVE','REJECT'))
      159    from_status text, to_status text NOT NULL, remark text
      160    created_at timestamptz NOT NULL DEFAULT now()       -- DB se
           rver time
      161 -  CHECK (action <> 'REJECT' OR btrim(coalesce(remark, '')) <> 
          -'')                                                           
      162 -  + BEFORE UPDATE OR DELETE trigger that raises -> append-only
          - in the DB, not just the API                                  
      161 +  CHECK (action <> 'REJECT' OR coalesce(remark, '') ~ '\S')   
          +-- at least one non-whitespace character                      
      162 +  + BEFORE UPDATE OR DELETE (row) and BEFORE TRUNCATE (stateme
          +nt) triggers that raise                                       
      163 +    -> append-only in the DB, not just the API                
      164  ```
      165  
      166  - **Row level security:** turned on for all four tables with n
           o policies. That shuts off Supabase's

⏺ Update(docs/PLAN.md)
  ⎿  Added 1 line, removed 1 line
      250  | 3 | **Workflow:** `permissions.check` / `TRANSITIONS` / `all
           owed_actions`, `parse.py`, `checks.py`, PUT / submit / approve
            / reject with `FOR UPDATE` + history; pytest for every user x
            status x action, the checks and the parsers; `scripts/smoke_p
           ermissions.py`. | pytest green. Smoke script passes locally an
           d against the live URL, including concurrent approves (one 200
           , one 409, one APPROVE row in history). | 4 |
      251  | 4 | **PDF reading:** `app/extract.py`: readability test, L1 
           header + total, then L2 lines with wrapped descriptions joined
           ; tests on the 4 samples. | S1-S4 behave as in section 1. | 3 
           |
      252  | 5 | **UI:** login, list + upload, PO page (form, lines table
           , highlighted fields, history, PDF link, buttons from `allowed
           _actions`), shared `app.js` fetch wrapper (401 -> login). DD-M
           M-YYYY display, IST timestamps. | Happy path and reject -> res
           ubmit work by clicking only, as each of the four users. | 3 |
      253 -| 6 | **Hardening:** one log line per request (method, path, s
          -tatus, ms, user id), early 413 on `Content-Length`, cookie `ht
          -tps_only` + `SameSite=Lax`, RLS verified, rebuild from an empt
          -y DB, `git log -p` secret scan, then `init_db.py --reset --con
          -firm <ref>` on live so it holds only the four users. | "Approv
          -e is failing on Monday" drill: remove `DATABASE_URL` on Render
          - -> `/health` 503 + a readable log line; no traceback reachabl
          -e from the UI. | 2 |                                          
      253 +| 6 | **Hardening:** `psycopg.OperationalError` -> friendly 50
          +3 "database unavailable" (not a 500), one log line per request
          + (method, path, status, ms, user id), early 413 on `Content-Le
          +ngth`, cookie `https_only` + `SameSite=Lax`, RLS verified, reb
          +uild from an empty DB, `git log -p` secret scan, then `init_db
          +.py --reset --confirm <ref>` on live so it holds only the four
          + users. | "Approve is failing on Monday" drill: remove `DATABA
          +SE_URL` on Render -> `/health` 503 + a readable log line; no t
          +raceback reachable from the UI. | 2 |                         
      254  | 7 | **README + transcripts.** | Every README item in section
            1 ticked. | 1.5 |
      255  
      256  ### Scripts

⏺ Update(.env.example)
  ⎿  Added 3 lines, removed 1 line
       7  # Supabase > Connect > Session pooler URI (port 5432), with ?ss
          lmode=require appended
       8  DATABASE_URL=
       9  
      10 -# Phase 1: long random string that signs the session cookie    
      10 +# Signs the session cookie. At least 32 characters or the app w
         +on't start. Generate one with:                                 
      11 +#   .venv/bin/python -c "import secrets; print(secrets.token_ur
         +lsafe(48))"                                                    
      12 +# Changing it logs everyone out.                               
      13  SESSION_SECRET=
      14  
      15  # Phase 2: Supabase project URL, server-only service_role key, 
          private bucket name

⏺ Update(.env.example)
  ⎿  Added 1 line, removed 1 line
      17  SUPABASE_SERVICE_ROLE_KEY=
      18  STORAGE_BUCKET=
      19  
      20 -# Phase 1: password for the four demo users (used only by scrip
         -ts/init_db.py and the smoke script)                            
      20 +# Password for the four demo users (used only by scripts/init_d
         +b.py and the smoke script; max 72 bytes)                       
      21  SEED_PASSWORD=

⏺ Update(docs/DEPLOY.md)
  ⎿  Added 14 lines, removed 1 line
      49     `Health check failed: DATABASE_URL is not set`.
      50  2. Add `DATABASE_URL`; Render redeploys. `GET /health` returns 
          **200** `{"status": "ok", "database": "ok"}`.
      51  
      52 +## Database setup (run from a laptop with `.env` filled in; Ren
         +der never runs it)                                             
      53 +                                                               
      54 +```                                                            
      55 +.venv/bin/python scripts/init_db.py               # tables + fo
         +ur demo users; safe to re-run                                  
      56 +.venv/bin/python scripts/init_db.py --reset --confirm <project-
         +ref>   # DELETES ALL DATA, then the same                       
      57 +```                                                            
      58 +                                                               
      59 +- The project ref is the `<ref>` in `postgres.<ref>` (the poole
         +r user) or in `db.<ref>.supabase.co`. A wrong                  
      60 +  or missing `--confirm` is refused before anything connects.  
      61 +- `SESSION_SECRET` must be at least 32 characters or the app re
         +fuses to start. Generate one with                              
      62 +  `.venv/bin/python -c "import secrets; print(secrets.token_url
         +safe(48))"`. Use a different value on Render                   
      63 +  than locally.                                                
      64 +                                                               
      65  ## Local
      66  
      67  ```
      68  cp .env.example .env                              # Arjun fills
           in the values
      69  .venv/bin/pip install -r requirements-dev.txt
      70  .venv/bin/uvicorn app.main:app --reload           # http://127.
          0.0.1:8000
      58 -.venv/bin/pytest                                               
      71 +.venv/bin/pytest                                  # unit tests;
         + never touch the database                                      
      72  ```
  Ran 2 shell commands (ctrl+o to expand)

⏺ Phase 1 is written and committed as 68a9853, and all 33 unit tests pass. Local
  /health returns 503: the app reports DATABASE_URL as malformed. So nothing
  has touched the database yet, and schema.sql has never run against Postgres
  (there's no local one). Its first real run may need a syntax fix.

  Evidence: Login as each of the four users → 200, right roles from /me
  Result: pass (unit test) · real HTTP pending DB
  How: in-memory users stand in for the DB
  ────────────────────────────────────────
  Evidence: Wrong password → 401; unknown user → 401, same message
  Result: pass (unit test) · real HTTP pending DB
  How: both return {"error":"Wrong username or password."}
  ────────────────────────────────────────
  Evidence: /me without cookie → 401
  Result: pass, real HTTP
  How: {"error":"Please log in."}
  ────────────────────────────────────────
  Evidence: /me with tampered cookie → 401
  Result: pass, real HTTP (garbage cookie, cookie signed with the wrong key)
    and unit test (forged user id, flipped signature)
  How:
  ────────────────────────────────────────
  Evidence: Logout, then /me → 401
  Result: pass (unit test) · real HTTP pending DB
  How: the cookie copied before logout still works, see decision 1
  ────────────────────────────────────────
  Evidence: Deleted user → 401; roles re-read on every request
  Result: pass (unit test)
  How:
  ────────────────────────────────────────
  Evidence: App won't start without SESSION_SECRET
  Result: pass, real uvicorn (exit code 1)
  How: also refuses secrets under 32 characters
  ────────────────────────────────────────
  Evidence: 422 never echoes input
  Result: pass, real HTTP
  How: a numeric password isn't sent back in the error
  ────────────────────────────────────────
  Evidence: UPDATE / DELETE on po_actions fail in the DB
  Result: pending DB
  How: I'll insert a throwaway PO and action, try UPDATE and DELETE, then roll
    everything back so nothing is left
  ────────────────────────────────────────
  Evidence: password_hash starts with $2b$
  Result: unit test pass · DB check pending
  How:
  ────────────────────────────────────────
  Evidence: init_db.py twice → second run changes nothing
  Result: pending DB
  How: wrong or missing --confirm is refused before connecting (unit tested,
    URL never printed)

  Decisions for you
  1. A cookie copied before logout still works. Logout deletes the cookie in the
     browser, but because there's no sessions table, a copied cookie stays
     valid until its 8-hour expiry (I checked: replaying it gives 200). Someone
     testing with curl could find this.
     - My recommendation: add users.session_version. The cookie would hold the
       user id plus that version, and logout increments it. That's about 6 lines
       and still no sessions table.
     - Trade-off: logging out ends that user's sessions on every device.
     - Otherwise: keep it as it is and list it as a known limitation in the
       README.
     - Your spec said the cookie holds only the user id, so I haven't made this
       change.
  2. Before you push: set SESSION_SECRET (32+ characters) on Render, or the new
     deploy won't start. Render should keep the previous version serving. .env
     needs one too.

  Once Arjun's .env is ready, tell me and I'll run the pending rows: init_db.py
  twice, the four real logins, logout, the $2b$ check and the po_actions
  UPDATE/DELETE test.

❯ .env is ready now. I fixed a few values in it, and a connection test from the 
  venv succeeds. The project is in Tokyo (ap-northeast-1), not Singapore;       
  we'll live with the latency.                                                  
                                                                                
  Decision 1: yes, add users.session_version. Logout incrementing it (and so    
  ending that user's sessions everywhere) is the right trade-off for a finance  
  tool, and it gives us a real answer to "does logout actually log you out?".   
  Add the replay case to the evidence: a cookie copied before logout → 401      
  after logout.                                                                 
                                                                                
  Now run every pending row against the real DB over real HTTP on 127.0.0.1:    
  - init_db.py twice: the second run is a no-op                                 
  - the four logins and roles from /me                                          
  - wrong vs unknown user give the same 401                                     
  - logout, then /me → 401, and the copied cookie replayed → 401                
  - password_hash starts with $2b$                                              
  - UPDATE and DELETE on po_actions fail at the DB level (throwaway rows,       
  rolled back)                                                                  
  - confirm that RLS is enabled on all tables (query pg_tables / pg_class)      
                                                                                
  Fix anything that schema.sql's first real run trips on. Then pytest, commit,  
  and give me the same evidence table with real results.                        

⏺ Implementing session_version first, then running everything against the real
  DB.

⏺ Update(db/schema.sql)
  ⎿  Added 3 lines
       9      password_hash text NOT NULL,                               
          -- bcrypt, starts with $2b$
      10      is_creator    boolean NOT NULL DEFAULT false,
      11      is_approver   boolean NOT NULL DEFAULT false,
      12 +    -- Copied into the session cookie at login. Logout adds 1, 
         +which invalidates every cookie                                 
      13 +    -- issued before, on every device, even copies of the cooki
         +e.                                                             
      14 +    session_version integer NOT NULL DEFAULT 0,                
      15      created_at    timestamptz NOT NULL DEFAULT now(),
      16      CONSTRAINT username_unique     UNIQUE (username),
      17      CONSTRAINT username_normalized CHECK (username = lower(btri
          m(username)) AND username <> ''),

⏺ Write(app/auth.py)
  ⎿  Added 38 lines, removed 11 lines
       3  What a logged-in user may do (authorization) is decided in app/
          permissions.py, not here.
       4  
       5  The session is Starlette's SessionMiddleware: a cookie signed w
          ith SESSION_SECRET that holds only the
       6 -user id. Nothing else is trusted from the cookie. The user's ro
         -w, including roles, is read from the                           
       7 -database on every request, so a role change applies at once and
         - a deleted user is logged out.                                 
       6 +user id and the user's session_version. The user's row, includi
         +ng roles, is read from the database on                         
       7 +every request, so a role change applies at once and a deleted u
         +ser is logged out. Logout adds 1 to                            
       8 +session_version, so every cookie issued before (on any device, 
         +including copies) stops working.                               
       9  """
      10  import logging
      11  from dataclasses import dataclass
     ...
      53      return bcrypt.checkpw(password.encode(), password_hash.enco
          de())
      54  
      55  
      55 -# --- Database lookups (tests replace these two with an in-memo
         -ry table) ---------------------------                          
      56 +# --- Database access (tests replace these three with an in-mem
         +ory table) --------------------------                          
      57  
      58  def load_user_by_username(username: str) -> dict | None:
      59      with db.connect() as conn:
      60          return conn.execute(
      60 -            "SELECT id, username, password_hash, is_creator, is
         -_approver FROM users WHERE username = %s",                     
      61 +            "SELECT id, username, password_hash, is_creator, is
         +_approver, session_version"                                    
      62 +            " FROM users WHERE username = %s",                 
      63              (username,),
      64          ).fetchone()
      65  
     ...
       67  def load_user_by_id(user_id: int) -> dict | None:
       68      with db.connect() as conn:
       69          return conn.execute(
       68 -            "SELECT id, username, is_creator, is_approver FROM
          - users WHERE id = %s",                                        
       70 +            "SELECT id, username, is_creator, is_approver, ses
          +sion_version FROM users WHERE id = %s",                       
       71              (user_id,),
       72          ).fetchone()
       73  
       74  
       75 +def end_all_sessions(user_id: int, session_version: int) -> No
          +ne:                                                           
       76 +    """Invalidate every cookie this user has. The version cond
          +ition means a stale cookie (already                           
       77 +    logged out) can't be used to log the user out of their new
          +er sessions."""                                               
       78 +    with db.connect() as conn:                                
       79 +        conn.execute(                                         
       80 +            "UPDATE users SET session_version = session_versio
          +n + 1 WHERE id = %s AND session_version = %s",                
       81 +            (user_id, session_version),                       
       82 +        )                                                     
       83 +                                                              
       84 +                                                              
       85  def user_from_row(row: dict) -> User:
       86      return User(row["id"], row["username"], row["is_creator"],
            row["is_approver"])
       87  
       88  
       89 +def session_ids(request: Request) -> tuple[int, int] | None:  
       90 +    """(user_id, session_version) from the cookie, or None. A 
          +missing, expired or tampered cookie all                       
       91 +    arrive here as an empty session: SessionMiddleware drops a
          +ny cookie whose signature or age fails."""                    
       92 +    user_id = request.session.get("user_id")                  
       93 +    version = request.session.get("session_version")          
       94 +    if isinstance(user_id, int) and isinstance(version, int): 
       95 +        return user_id, version                               
       96 +    return None                                               
       97 +                                                              
       98 +                                                              
       99  # --- The dependency every protected route uses --------------
           --------------------------------------
      100  
      101  def current_user(request: Request) -> User:
       80 -    """The logged-in user, or 401. A missing, expired or tampe
          -red cookie all arrive here as an empty                        
       81 -    session: SessionMiddleware drops any cookie whose signatur
          -e or age doesn't check out."""                                
       82 -    user_id = request.session.get("user_id")                  
       83 -    if not isinstance(user_id, int):                          
      102 +    """The logged-in user, or 401."""                         
      103 +    ids = session_ids(request)                                
      104 +    if ids is None:                                           
      105          raise HTTPException(status_code=401, detail=NOT_LOGGED
           _IN)
      106 +    user_id, version = ids                                    
      107      row = load_user_by_id(user_id)
       86 -    if row is None:  # the user was deleted after logging in  
      108 +    if row is None or row["session_version"] != version:  # us
          +er deleted, or logged out since                               
      109          request.session.clear()
      110          raise HTTPException(status_code=401, detail=NOT_LOGGED
           _IN)
      111      return user_from_row(row)
     ...
      139          raise HTTPException(status_code=401, detail=BAD_LOGIN)
      140  
      141      request.session.clear()
      120 -    request.session["user_id"] = row["id"]  # the only thing t
          -he cookie holds                                               
      142 +    request.session["user_id"] = row["id"]  # the cookie holds
          + these two numbers and nothing else                           
      143 +    request.session["session_version"] = row["session_version"
          +]                                                             
      144      log.info("Login: user %s", row["id"])
      145      return user_from_row(row).to_json()
      146  
      147  
      148  @router.post("/logout", status_code=204)
      149  def logout(request: Request):
      150 +    ids = session_ids(request)                                
      151 +    if ids is not None:                                       
      152 +        end_all_sessions(*ids)                                
      153 +        log.info("Logout: user %s, all sessions ended", ids[0]
          +)                                                             
      154      request.session.clear()  # SessionMiddleware then tells th
           e browser to delete the cookie
      155      return Response(status_code=204)
      156  

⏺ Updating the unit tests for session_version:

⏺ Update(tests/test_auth.py)
  ⎿  Added 12 lines, removed 3 lines
      25      # rounds=4 keeps the tests fast; checkpw works with any cos
          t.
      26      password_hash = bcrypt.hashpw(PASSWORD.encode(), bcrypt.gen
          salt(rounds=4)).decode()
      27      return {"id": user_id, "username": username, "password_hash
          ": password_hash,
      28 -            "is_creator": is_creator, "is_approver": is_approve
         -r}                                                             
      28 +            "is_creator": is_creator, "is_approver": is_approve
         +r, "session_version": 0}                                       
      29  
      30  
      31  @pytest.fixture
     ...
      36          make_row(3, "approver1", False, True),
      37          make_row(4, "lead1", True, True),
      38      ]}
      39 +                                                               
      40 +    def by_id(user_id):                                        
      41 +        return next((r for r in table.values() if r["id"] == us
         +er_id), None)                                                  
      42 +                                                               
      43 +    def end_all_sessions(user_id, session_version):  # same rul
         +e as the SQL UPDATE                                            
      44 +        row = by_id(user_id)                                   
      45 +        if row and row["session_version"] == session_version:  
      46 +            row["session_version"] += 1                        
      47 +                                                               
      48      monkeypatch.setattr(auth, "load_user_by_username", lambda n
          ame: table.get(name))
      40 -    monkeypatch.setattr(auth, "load_user_by_id",               
      41 -                        lambda uid: next((r for r in table.valu
         -es() if r["id"] == uid), None))                                
      49 +    monkeypatch.setattr(auth, "load_user_by_id", by_id)        
      50 +    monkeypatch.setattr(auth, "end_all_sessions", end_all_sessi
         +ons)                                                           
      51      return table
      52  
      53  

⏺ Update(tests/test_auth.py)
  ⎿  Added 2 lines, removed 1 line
      111  def test_tampered_cookies_are_401(client, users):
      112      login(client, "creator1")
      113      payload, timestamp, signature = client.cookies["session"].
           split(".")  # itsdangerous: data.time.sig
      114 -    forged_payload = base64.b64encode(json.dumps({"user_id": 4
          -}).encode()).decode()  # pretend to be lead1                  
      114 +    forged = {"user_id": 4, "session_version": 0}  # pretend t
          +o be lead1                                                    
      115 +    forged_payload = base64.b64encode(json.dumps(forged).encod
          +e()).decode()                                                 
      116      flipped_signature = signature[:-1] + ("A" if signature[-1]
            != "A" else "B")
      117      for value in [f"{forged_payload}.{timestamp}.{signature}",
      118                    f"{payload}.{timestamp}.{flipped_signature}"
           ,

⏺ Update(tests/test_auth.py)
  ⎿  Added 30 lines, removed 1 line
      121          assert r.status_code == 401, value
      122  
      123  
      124 -def test_logout_then_me_is_401(client, users):                
      124 +def me_with_cookie(value):                                    
      125 +    return TestClient(app).get("/api/me", headers={"Cookie": f
          +"session={value}"})                                           
      126 +                                                              
      127 +                                                              
      128 +def test_logout_then_me_is_401_even_replaying_a_copied_cookie(
          +client, users):                                               
      129      login(client, "creator1")
      130 +    copied = client.cookies["session"]                        
      131      assert client.get("/api/me").status_code == 200
      132      assert client.post("/api/logout").status_code == 204
      133      assert client.get("/api/me").status_code == 401
      134 +    assert me_with_cookie(copied).status_code == 401          
      135  
      136  
      137 +def test_logout_ends_the_users_sessions_on_every_device(users)
          +:                                                             
      138 +    laptop, phone = TestClient(app), TestClient(app)          
      139 +    login(laptop, "creator1")                                 
      140 +    login(phone, "creator1")                                  
      141 +    assert laptop.post("/api/logout").status_code == 204      
      142 +    assert phone.get("/api/me").status_code == 401            
      143 +                                                              
      144 +                                                              
      145 +def test_a_stale_cookie_cannot_log_the_user_out_of_newer_sessi
          +ons(users):                                                   
      146 +    old, new = TestClient(app), TestClient(app)               
      147 +    login(old, "creator1")                                    
      148 +    stale = old.cookies["session"]                            
      149 +    old.post("/api/logout")                                   
      150 +    login(new, "creator1")                                    
      151 +    replay = TestClient(app).post("/api/logout", headers={"Coo
          +kie": f"session={stale}"})                                    
      152 +    assert replay.status_code == 204                          
      153 +    assert new.get("/api/me").status_code == 200              
      154 +                                                              
      155 +                                                              
      156 +def test_logout_without_a_session_is_harmless(client, users): 
      157 +    assert client.post("/api/logout").status_code == 204      
      158 +                                                              
      159 +                                                              
      160  def test_deleted_user_is_logged_out(client, users):
      161      login(client, "creator2")
      162      del users["creator2"]

⏺ Update(tests/test_auth.py)
  ⎿  Added 2 lines, removed 2 lines
      169      assert client.get("/api/me").json()["roles"] == ["creator"
           , "approver"]
      170  
      171  
      172 -def test_cookie_holds_only_the_user_id_and_has_safe_flags(clie
          -nt, users):                                                   
      172 +def test_cookie_holds_only_user_id_and_session_version_and_has
          +_safe_flags(client, users):                                   
      173      r = login(client, "lead1")
      174      payload = client.cookies["session"].split(".")[0]
      175 -    assert json.loads(base64.b64decode(payload)) == {"user_id"
          -: 4}                                                          
      175 +    assert json.loads(base64.b64decode(payload)) == {"user_id"
          +: 4, "session_version": 0}                                    
      176      set_cookie = r.headers["set-cookie"].lower()
      177      assert "httponly" in set_cookie and "samesite=lax" in set_
           cookie and "max-age=28800" in set_cookie
      178  

  Ran 1 shell command (ctrl+o to expand)

⏺ 36 pass. Now the two evidence scripts. Both are committed so they can be
  re-run later, including against Render, and neither prints secrets.

⏺ Write(scripts/check_db.py)
  ⎿  Wrote 139 lines to scripts/check_db.py
       1 """Database self-check, run against whatever DATABASE_URL points
          at:
       2 
       3     .venv/bin/python scripts/check_db.py
       4 
       5 - Row level security is on for every table and has no policies (
         and the anon role, which Supabase's
       6   REST API uses, sees no rows).
       7 - Every password hash is bcrypt ($2b$).
       8 - po_actions is append-only: UPDATE, DELETE and TRUNCATE fail in
     … +132 lines (~7 KB) (ctrl+o to expand)

⏺ Write(scripts/smoke_auth.py)
  ⎿  Wrote 139 lines to scripts/smoke_auth.py
       1 """Login / logout checks over real HTTP, against a local server 
         or the live URL:
       2 
       3     .venv/bin/python scripts/smoke_auth.py http://127.0.0.1:8000
       4     .venv/bin/python scripts/smoke_auth.py https://<service>.onr
         ender.com
       5 
       6 Logs in as the four demo users with SEED_PASSWORD (from the envi
         ronment or .env; never printed).
       7 Cookie values are never printed either. Exits 1 if any check fai
     … +133 lines (~6 KB) (ctrl+o to expand)

⏺ Running against the real DB. First, init_db.py, starting with a refused
  --reset that never connects:

  Ran 1 shell command (ctrl+o to expand)

⏺ The schema applied cleanly on its first real run. Now the DB checks, then run
  2 and the same checks again to compare fingerprints:

  Ran 5 shell commands (ctrl+o to expand)

⏺ My synthetic check was wrong: XOR on the ASCII code doesn't flip a base64 bit.
  Redoing it on the base64 alphabet values, the way the smoke test's swap
  behaves:

  Ran 1 shell command (ctrl+o to expand)

⏺ Update(scripts/smoke_auth.py)
  ⎿  Added 3 lines, removed 1 line
      101      payload, timestamp, signature = b.session_cookie().split("
           .")
      102      lead1_id = Browser(base_url).login("lead1", password)[1]["
           id"]
      103      forged = base64.b64encode(json.dumps({"user_id": lead1_id,
            "session_version": 0}).encode()).decode()
      104 -    flipped = signature[:-1] + ("A" if signature[-1] != "A" el
          -se "B")                                                       
      104 +    # Change the FIRST character: the last one's 2 lowest bits
          + are base64 padding (27 chars carry a                         
      105 +    # 20-byte HMAC), so some last-character edits decode to th
          +e very same signature.                                        
      106 +    flipped = ("B" if signature[0] == "A" else "A") + signatur
          +e[1:]                                                         
      107      for label, value in [("payload swapped to lead1's id, orig
           inal signature", f"{forged}.{timestamp}.{signature}"),
      108                           ("one signature character changed", f
           "{payload}.{timestamp}.{flipped}")]:
      109          status, body = Browser(base_url).call("GET", "/api/me"
           , cookie=value)

⏺ Update(tests/test_auth.py)
  ⎿  Added 3 lines, removed 1 line
      113      payload, timestamp, signature = client.cookies["session"].
           split(".")  # itsdangerous: data.time.sig
      114      forged = {"user_id": 4, "session_version": 0}  # pretend t
           o be lead1
      115      forged_payload = base64.b64encode(json.dumps(forged).encod
           e()).decode()
      116 -    flipped_signature = signature[:-1] + ("A" if signature[-1]
          - != "A" else "B")                                             
      116 +    # Change the FIRST character: the last one's 2 lowest bits
          + are base64 padding (27 chars carry a                         
      117 +    # 20-byte HMAC), so some last-character edits decode to th
          +e very same signature.                                        
      118 +    flipped_signature = ("B" if signature[0] == "A" else "A") 
          ++ signature[1:]                                               
      119      for value in [f"{forged_payload}.{timestamp}.{signature}",
      120                    f"{payload}.{timestamp}.{flipped_signature}"
           ,
      121                    "garbage"]:

  Ran 1 shell command (ctrl+o to expand)

⏺ All 12 pass. Each run took ~55 s, though, and /health takes ~2.3 s. Measuring
  whether the time goes into opening connections or into queries, since that
  decides whether we need a pool:

  Ran 1 shell command (ctrl+o to expand)

⏺ Opening a connection costs 1.3–3 s; a query on an open one costs 0.2 s (one
  round trip from here to Tokyo). Stopping the server and checking its log for
  errors:

⏺ Stop Task
  ⎿  APP_ENV=development .venv/bin/uvicorn app.main:app --port 8000 >
     /tmp/claude_p1_server.log 2>&1 · stopped

  Ran 1 shell command (ctrl+o to expand)
⏺ No errors in the log. One problem it shows: the stale-cookie logout also
  logged "all sessions ended", although its UPDATE matched no rows. Fixing that
  message, then the docs:

⏺ Update(app/auth.py)
  ⎿  Added 5 lines, removed 4 lines
      72          ).fetchone()
      73  
      74  
      75 -def end_all_sessions(user_id: int, session_version: int) -> Non
         -e:                                                             
      76 -    """Invalidate every cookie this user has. The version condi
         -tion means a stale cookie (already                             
      77 -    logged out) can't be used to log the user out of their newe
         -r sessions."""                                                 
      75 +def end_all_sessions(user_id: int, session_version: int) -> boo
         +l:                                                             
      76 +    """Invalidate every cookie this user has; False if the cook
         +ie was already stale. The version                              
      77 +    condition means a stale cookie can't be used to log the use
         +r out of their newer sessions."""                              
      78      with db.connect() as conn:
      79 -        conn.execute(                                          
      79 +        cur = conn.execute(                                    
      80              "UPDATE users SET session_version = session_version
           + 1 WHERE id = %s AND session_version = %s",
      81              (user_id, session_version),
      82          )
      83 +        return cur.rowcount == 1                               
      84  
      85  
      86  def user_from_row(row: dict) -> User:

⏺ Update(app/auth.py)
  ⎿  Added 4 lines, removed 2 lines
      150  def logout(request: Request):
      151      ids = session_ids(request)
      152      if ids is not None:
      153 -        end_all_sessions(*ids)                                
      154 -        log.info("Logout: user %s, all sessions ended", ids[0]
          -)                                                             
      153 +        if end_all_sessions(*ids):                            
      154 +            log.info("Logout: user %s, all sessions ended", id
          +s[0])                                                         
      155 +        else:                                                 
      156 +            log.info("Logout with an already-ended session for
          + user %s; nothing changed", ids[0])                           
      157      request.session.clear()  # SessionMiddleware then tells th
           e browser to delete the cookie
      158      return Response(status_code=204)
      159  

⏺ Update(tests/test_auth.py)
  ⎿  Added 2 lines
      44          row = by_id(user_id)
      45          if row and row["session_version"] == session_version:
      46              row["session_version"] += 1
      47 +            return True                                        
      48 +        return False                                           
      49  
      50      monkeypatch.setattr(auth, "load_user_by_username", lambda n
          ame: table.get(name))
      51      monkeypatch.setattr(auth, "load_user_by_id", by_id)

⏺ Update(docs/PLAN.md)
  ⎿  Added 1 line
      126    password_hash text NOT NULL                         -- bcryp
           t
      127    is_creator bool NOT NULL DEFAULT false
      128    is_approver bool NOT NULL DEFAULT false
      129 +  session_version int NOT NULL DEFAULT 0              -- in th
          +e cookie; logout +1 ends every session                        
      130    CHECK (is_creator OR is_approver)                   -- lead1
            = both true
      131  
      132  purchase_orders

⏺ Update(docs/PLAN.md)
  ⎿  Added 3 lines, removed 1 line
      13  - UI: static HTML pages + vanilla JS calling `/api` with `fetch
          `. No templates, no framework, no build step.
      14  - Postgres on Supabase (free tier), psycopg 3, plain SQL in `db
          /schema.sql`. No ORM, no migration tool.
      15  - PDFs in a private Supabase Storage bucket via the `supabase` 
          client, opened through 60 s signed URLs.
      16 -- Own login: bcrypt hashes + Starlette `SessionMiddleware` (sig
         -ned cookie holding the user id).                               
      16 +- Own login: bcrypt hashes + Starlette `SessionMiddleware` (sig
         +ned cookie holding the user id and                             
      17 +  `session_version`). Logout bumps `session_version`, so it end
         +s that user's sessions everywhere,                             
      18 +  including copied cookies.                                    
      19  - pdfplumber for the text layer. Dates via `datetime.strptime` 
          over a fixed list of day-first formats.
      20  - Config from `os.environ` (python-dotenv loads `.env` locally 
          only). stdlib logging to stdout.
      21  - Render free tier, native Python runtime (no Docker).

⏺ Update(CLAUDE.md)
  ⎿  Added 2 lines, removed 1 line
      17  - UI: static HTML + vanilla JS calling `/api` with `fetch`. No 
          Jinja, no framework, no build step.
      18  - Postgres on Supabase, psycopg 3, plain SQL in `db/schema.sql`
          . No ORM, no migration tool.
      19  - PDFs in a private Supabase Storage bucket via the `supabase` 
          client, opened through short-lived signed URLs.
      20 -- Own login: bcrypt + Starlette `SessionMiddleware` (signed coo
         -kie with the user id). No sessions table, no JWT.              
      20 +- Own login: bcrypt + Starlette `SessionMiddleware` (signed coo
         +kie with the user id + `session_version`;                      
      21 +  logout bumps the version, ending that user's sessions everywh
         +ere). No sessions table, no JWT.                               
      22  - pdfplumber for the text layer. Dates via `datetime.strptime` 
          over a fixed list of day-first formats (no dateutil).
      23  - Config from `os.environ` (python-dotenv for local only). stdl
          ib logging to stdout.
      24  - Render free tier, native Python runtime (no Docker).

⏺ Update(docs/DEPLOY.md)
  ⎿  Added 2 lines, removed 1 line
      2  
      3  ## Supabase (Arjun)
      4  
      5 -- **Region:** Singapore (ap-southeast-1), the same region as the
        - Render service.                                                
      5 +- **Region:** Tokyo (ap-northeast-1). The Render service is in S
        +ingapore, its closest region. Opening a                         
      6 +  connection is slow at this distance (1-3 s measured from India
        +), which is why connections should be reused.                   
      7  - **`DATABASE_URL`:** Project > Connect > **Session pooler** URI
          (port 5432), with `?sslmode=require` appended.
      8    - Not the direct `db.<ref>.supabase.co` host: it is IPv6-only 
         and Render can't reach it.
      9    - Not the transaction pooler (port 6543): it breaks psycopg's 
         prepared statements.

⏺ The logout code changed after the evidence run, so I'm re-running the HTTP
  smoke against the real DB and checking the new log lines:

  Ran 2 shell commands (ctrl+o to expand)

⏺ Stop Task
  ⎿  APP_ENV=development .venv/bin/uvicorn app.main:app --port 8000 >
     /tmp/claude_p1_server.log 2>&1 · stopped

  Ran 2 shell commands (ctrl+o to expand)

⏺ Phase 1 checks out against the real Supabase DB over real HTTP on 127.0.0.1.
  It's committed as 68a9853 and 7f86a46, and pytest passes (36 tests).
  schema.sql applied on its first real run with no fixes needed.

  Evidence: init_db.py run twice
  Result: run 1: all four users created. Run 2: "already exists, left
    unchanged" ×4. The fingerprint of the users table and schema is the same
    both times (d51bac16…)
  ────────────────────────────────────────
  Evidence: --reset with no --confirm or a wrong ref
  Result: refused (exit 2) before connecting, URL never printed
  ────────────────────────────────────────
  Evidence: Four logins and roles from /me
  Result: creator1 [creator], creator2 [creator], approver1 [approver], lead1
    [creator, approver], all 200
  ────────────────────────────────────────
  Evidence: Wrong password vs unknown user
  Result: both 401 {"error":"Wrong username or password."}, identical bodies
  ────────────────────────────────────────
  Evidence: /me without a cookie
  Result: 401 {"error":"Please log in."}
  ────────────────────────────────────────
  Evidence: /me with a tampered cookie (another user's id with the old
    signature; one signature character changed)
  Result: 401, 401
  ────────────────────────────────────────
  Evidence: Logout, then /me
  Result: logout 204, then 401
  ────────────────────────────────────────
  Evidence: Copied cookie replayed after logout
  Result: 401
  ────────────────────────────────────────
  Evidence: Same user's second browser after logout
  Result: 401 (logout ends the user's sessions everywhere)
  ────────────────────────────────────────
  Evidence: Logout with an already-stale cookie
  Result: 204; the user's newer session still gets 200
  ────────────────────────────────────────
  Evidence: password_hash
  Result: all four start $2b$12$
  ────────────────────────────────────────
  Evidence: UPDATE / DELETE on po_actions
  Result: both refused by the trigger ("po_actions is append-only:
    UPDATE/DELETE is not allowed"). TRUNCATE is refused too
  ────────────────────────────────────────
  Evidence: Reject with a blank reason
  Result: refused by the reject_needs_reason CHECK
  ────────────────────────────────────────
  Evidence: Throwaway rows
  Result: 0 left after the rollback
  ────────────────────────────────────────
  Evidence: RLS
  Result: on for all four tables, 0 policies. As the anon role (what
    Supabase's REST API uses), users shows 0 rows

  Two things I fixed along the way
  - My tamper test was wrong, not the app. The first run had one failure: a
    cookie with its last signature character changed still got 200. That
    character's 2 lowest bits are base64 padding, so the edit decoded to the
    same HMAC and nothing was forged. Both tests now change the first character.
  - A misleading log line. A stale-cookie logout said "all sessions ended"
    although nothing changed. It now logs that nothing changed. I re-ran the
    HTTP checks after this fix: 12 of 12 pass.

  Decision for you: Tokyo latency.
  - Opening a DB connection takes 1.3–3 s from here; a query on an open
    connection takes 0.2 s. Every request currently opens a connection, and
    logged-in requests will open two (one for auth, one for the route), so
    /health takes ~2.3 s.
  - Render in Singapore will be faster, but probably still around a second per
    click.
  - I recommend approving psycopg_pool (same maintainers as psycopg). It keeps a
    few connections open and reuses them. The change stays inside db.py, and
    routes keep using with db.connect() as conn:.
  - The alternative is to measure on Render after this push and decide then.

  Before pushing: Render needs a SESSION_SECRET of 32+ characters, or the new
  deploy won't start. You can also point scripts/smoke_auth.py at the Render URL
  to run the same login checks against the live app. It logs creator1 out
  everywhere as a side effect.

❯ Reviewed and pushed Phase 1. Nice catch on the base64 padding bit in the      
  tamper test.                                                                  
                                                                                
  psycopg_pool: approved, kept inside db.py.                                    
  - A small pool (max 4; Supabase's session pooler has a low connection limit   
  on free).                                                                     
  - Opened lazily, so the app still starts when the DB is down.                 
  - Connections checked on checkout, so a connection that went stale while      
  Render slept is replaced, not handed to a route.                              
  - /health must still return 503 within a few seconds when the DB is           
  unreachable.                                                                  
  - Show me /health timing before and after.                                    
                                                                                
  Phase 2: upload + storage. Re-read CLAUDE.md and docs/PLAN.md first.          
  - storage.py with the supabase client:                                        
    - Upload uses the service key from env.                                     
    - Signed URLs last 60 s.                                                    
    - The key in .env is the new sb_secret_ format. If the client rejects it,   
  tell me and Arjun will switch to the legacy service_role key. Don't work      
  around it.                                                                    
  - POST /api/pos (multipart file):                                             
    - Creators only.                                                            
    - Over 5 MB → 413, enforced while reading.                                  
    - Not %PDF- → 415.                                                          
    - Creates a DRAFT with extraction_method 'manual' for now, and a CREATE     
  history entry.                                                                
    - Ordering as planned: INSERT, then upload, then COMMIT. A storage failure  
  rolls back the insert.                                                        
  - GET /api/pos/{id}/pdf: the visibility rule, then a 302 to the signed URL.   
  The signed URL is only created after the check passes.                        
  - Evidence over real HTTP on 127.0.0.1:                                       
    - Upload sample_1 as creator1 → 201, and the object exists in the bucket.   
    - creator1 opens the PDF link → 302 → the signed URL serves the PDF.        
    - creator2 asks for that PDF → 404.                                         
    - approver1 asks for it while it's a DRAFT → 404.                           
    - approver1 uploading → 403.                                                
    - A 6 MB file → 413; a .txt renamed to .pdf → 415.                          
    - Fetching the object anonymously (its public URL, no token) is denied.     
    - The signed URL stops working after it expires (use a short expiry in that 
  one test).                                                                    
    - A simulated storage failure leaves no PO row.                             
  - Delete any test rows and objects you create when you're done. The live DB   
  should only hold the four users at this point.                                
  - pytest, commit, short evidence table.                                       

⏺ Re-reading both files first, as the phase start requires:

  Read 1 file (ctrl+o to expand)

⏺ Re-read. Baseline /health timing on the current code (a new connection every
  time), before adding the pool:

  Ran 2 shell commands (ctrl+o to expand)

⏺ psycopg-pool 3.3.3 installed. Its PoolTimeout subclasses
  psycopg.OperationalError, so /health's existing except psycopg.Error already
  covers it. Writing the pooled db.py:

⏺ Write(app/db.py)
  ⎿  Added 60 lines, removed 19 lines
       1 -"""Database connections: one short-lived psycopg connection per
         - use."""                                                       
       1 +"""Database connections, reused through a small pool.          
       2 +                                                               
       3 +Opening a connection to Supabase costs 1-3 s (TLS + login, meas
         +ured), while a query on an open one costs                      
       4 +~0.2 s. So a few connections are kept open and handed out to re
         +quests instead of opening one each time.                       
       5 +                                                               
       6 +    with db.connect() as conn:   # one transaction: commits at 
         +the end, rolls back on an exception                            
       7 +        conn.execute(...)                                      
       8 +"""                                                            
       9 +import threading                                               
      10 +                                                               
      11  import psycopg
      12 +from psycopg.conninfo import conninfo_to_dict                  
      13  from psycopg.rows import dict_row
      14 +from psycopg_pool import ConnectionPool                        
      15  
      16  from app import config
      17  
      18 +POOL_MAX_SIZE = 4         # Supabase's free session pooler allo
         +ws only a few connections                                      
      19 +WAIT_FOR_CONNECTION = 5   # seconds; after that PoolTimeout, so
         + /health answers 503 instead of hanging                        
      20  
       8 -def connect() -> psycopg.Connection:                           
       9 -    """Open a connection whose queries return rows as dicts.   
      21 +_pool: ConnectionPool | None = None                            
      22 +_pool_lock = threading.Lock()  # requests run in several thread
         +s; only one may create the pool                                
      23  
      11 -    Use it as `with db.connect() as conn:`. That block is one t
         -ransaction: it commits when the block                          
      12 -    ends normally and rolls back if an exception escapes.      
      13 -    """                                                        
      14 -    if not config.DATABASE_URL:                                
      15 -        # Without this, psycopg would quietly try a local Postg
         -res socket instead.                                            
      16 -        raise psycopg.OperationalError("DATABASE_URL is not set
         -")                                                             
      17 -    try:                                                       
      18 -        # Fail after 5 s instead of hanging when the database c
         -an't be reached.                                               
      19 -        return psycopg.connect(config.DATABASE_URL, connect_tim
         -eout=5, row_factory=dict_row)                                  
      20 -    except psycopg.ProgrammingError:                           
      21 -        # A malformed URL makes libpq quote part of it in the e
         -rror message, and that part can be                             
      22 -        # the password. Replace the message so the URL never re
         -aches the logs ("from None" also                               
      23 -        # drops the original exception from the traceback).    
      24 -        raise psycopg.ProgrammingError(                        
      25 -            "DATABASE_URL is malformed (expected postgresql://u
         -ser:password@host:port/dbname)"                                
      26 -        ) from None                                            
      24 +                                                               
      25 +def _get_pool() -> ConnectionPool:                             
      26 +    """Create the pool on first use, not at import, so the app 
         +starts even when the database is down."""                      
      27 +    global _pool                                               
      28 +    with _pool_lock:                                           
      29 +        if _pool is None:                                      
      30 +            if not config.DATABASE_URL:                        
      31 +                raise psycopg.OperationalError("DATABASE_URL is
         + not set")                                                     
      32 +            try:                                               
      33 +                # Parse the URL here first. If it's malformed, 
         +libpq's error quotes part of it (possibly the                  
      34 +                # password), and the pool's background threads 
         +would write that message to the log.                           
      35 +                conninfo_to_dict(config.DATABASE_URL)          
      36 +            except psycopg.ProgrammingError:                   
      37 +                raise psycopg.ProgrammingError(                
      38 +                    "DATABASE_URL is malformed (expected postgr
         +esql://user:password@host:port/dbname)"                        
      39 +                ) from None  # "from None" drops libpq's messag
         +e from the traceback too                                       
      40 +            _pool = ConnectionPool(                            
      41 +                config.DATABASE_URL,                           
      42 +                min_size=1,                                    
      43 +                max_size=POOL_MAX_SIZE,                        
      44 +                kwargs={"row_factory": dict_row, "connect_timeo
         +ut": 5},                                                       
      45 +                # Test each connection as it is handed out. One
         + that died while idle (e.g. while Render                       
      46 +                # slept) is thrown away and replaced, never giv
         +en to a route.                                                 
      47 +                check=ConnectionPool.check_connection,         
      48 +                timeout=WAIT_FOR_CONNECTION,                   
      49 +                name="app",                                    
      50 +                open=False,                                    
      51 +            )                                                  
      52 +            _pool.open(wait=False)  # connect in the background
         +; don't block on the first connection                          
      53 +    return _pool                                               
      54 +                                                               
      55 +                                                               
      56 +def connect():                                                 
      57 +    """A pooled connection as a context manager; it goes back t
         +o the pool when the block ends."""                             
      58 +    return _get_pool().connection()                            
      59 +                                                               
      60 +                                                               
      61 +def close_pool() -> None:                                      
      62 +    """Close every connection (on app shutdown, and between tes
         +ts)."""                                                        
      63 +    global _pool                                               
      64 +    with _pool_lock:                                           
      65 +        if _pool is not None:                                  
      66 +            _pool.close()                                      
      67 +            _pool = None                                       

⏺ Update(tests/conftest.py)
  ⎿  Added 13 lines
       6  """
       7  import os
       8  
       9 +import pytest                                                  
      10 +                                                               
      11  os.environ["DATABASE_URL"] = ""
      12  os.environ["SESSION_SECRET"] = "test-only-session-secret-" + "x
          " * 32
      13  os.environ["APP_ENV"] = "development"
      14 +os.environ["SUPABASE_URL"] = ""                                
      15 +os.environ["SUPABASE_SERVICE_ROLE_KEY"] = ""                   
      16 +os.environ["STORAGE_BUCKET"] = ""                              
      17 +                                                               
      18 +                                                               
      19 +@pytest.fixture(autouse=True)                                  
      20 +def close_db_pool_after_each_test():                           
      21 +    """Tests point DATABASE_URL at different places; don't let 
         +one test's pool leak into the next."""                         
      22 +    yield                                                      
      23 +    from app import db                                         
      24 +    db.close_pool()                                            

⏺ Closing the pool on shutdown, then running the tests:

⏺ Update(app/main.py)
  ⎿  Added 7 lines, removed 1 line
      26  if len(config.SESSION_SECRET) < 32:
      27      raise RuntimeError("SESSION_SECRET must be set to a random 
          string of at least 32 characters. Not starting.")
      28  
      29 -app = FastAPI(title="PEP Brands PO tool")                      
      29 +@asynccontextmanager                                           
      30 +async def lifespan(app: FastAPI):                              
      31 +    yield               # the app runs here                    
      32 +    db.close_pool()     # on shutdown, close the pooled databas
         +e connections                                                  
      33  
      34 +                                                               
      35 +app = FastAPI(title="PEP Brands PO tool", lifespan=lifespan)   
      36 +                                                               
      37  log.info(
      38      "Starting (APP_ENV=%s, DATABASE_URL set: %s)",
      39      config.APP_ENV,

⏺ Update(app/main.py)
  ⎿  Added 1 line
      2  import logging
      3  import sys
      4  import uuid
      5 +from contextlib import asynccontextmanager                      
      6  
      7  import psycopg
      8  from fastapi import FastAPI, Request

  Ran 2 shell commands (ctrl+o to expand)

⏺ Update(app/config.py)
  ⎿  Added 5 lines
      19  
      20  # Required: signs the session cookie. app/main.py refuses to st
          art without it.
      21  SESSION_SECRET = os.environ.get("SESSION_SECRET", "")
      22 +                                                               
      23 +# PDF storage (Supabase Storage). Not required at startup: with
         +out them uploads answer 502.                                   
      24 +SUPABASE_URL = os.environ.get("SUPABASE_URL", "")              
      25 +SUPABASE_SERVICE_ROLE_KEY = os.environ.get("SUPABASE_SERVICE_RO
         +LE_KEY", "")  # server-only secret key                         
      26 +STORAGE_BUCKET = os.environ.get("STORAGE_BUCKET", "")          

  Ran 1 shell command (ctrl+o to expand)
⏺ The client accepts the sb_secret_ key, and the bucket is private and empty.
  Checking the storage3 method signatures and return shapes before writing
  storage.py:

  Ran 2 shell commands (ctrl+o to expand)

⏺ Signed URLs come back as absolute URLs. One more check, Starlette's multipart
  parser, so the size limit can be enforced while the body is read rather than
  after Starlette has spooled it:

  Ran 2 shell commands (ctrl+o to expand)

⏺ The parser re-raises non-parser exceptions unchanged, so a byte-counting
  stream can abort the read with its own "too large" error. Writing storage.py,
  permissions.py and pos.py:

⏺ Write(app/storage.py)
  ⎿  Wrote 85 lines to app/storage.py
       1 """PDF storage: a private Supabase Storage bucket.
       2 
       3 The bucket is private, so nobody can fetch an object without a t
         oken. The server uploads with the
       4 secret key from SUPABASE_SERVICE_ROLE_KEY (never sent to the bro
         wser) and hands out signed links that
       5 stop working after 60 seconds.
       6 """
       7 import logging
       8 import uuid
     … +77 lines (ctrl+o to expand)

⏺ Write(app/permissions.py)
  ⎿  Wrote 41 lines to app/permissions.py
      1 """Every authorization rule lives here: who may see or do what. (
        Who you are is app/auth.py.)
      2 
      3 These are plain functions of the user and the PO row, with no dat
        abase or HTTP calls, so all the rules
      4 can be read and tested in one place. Phase 3 adds the workflow ru
        les (edit, submit, approve, reject).
      5 
      6 403 means "you can see this PO, but this action isn't yours". 404
         means "you can't see it", and is also
     … +35 lines (ctrl+o to expand)

⏺ Write(app/pos.py)
  ⎿  Wrote 193 lines to app/pos.py
       1 """/api/pos routes. Each one: who is calling (auth) -> may they 
         (permissions) -> SQL + history -> commit."""
       2 import logging
       3 
       4 from fastapi import APIRouter, Depends, HTTPException, Request
       5 from fastapi.responses import RedirectResponse
       6 from starlette.concurrency import run_in_threadpool
       7 from starlette.datastructures import UploadFile
       8 from starlette.formparsers import MultiPartException, MultiPartP
         arser
     … +185 lines (ctrl+o to expand)

⏺ Wiring the router into main.py, and making init_db.py --reset empty the bucket
  too:

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  14:from app import auth, config, db, pos
     39:    "Starting (APP_ENV=%s, DATABASE_URL set: %s, storage configured
     : %s)",
     … +2 lines (ctrl+o to expand)
  ⎿  Updated app/main.py +4 -2
      11  from starlette.exceptions import HTTPException as StarletteHTTP
          Exception
      12  from starlette.middleware.sessions import SessionMiddleware
      13  
      14 -from app import auth, config, db                               
      14 +from app import auth, config, db, pos                          
      15  
      16  # Everything the app logs goes to stdout (what Render's log vie
          wer shows) with a timestamp.
      17  logging.basicConfig(
     ...
      36  app = FastAPI(title="PEP Brands PO tool", lifespan=lifespan)
      37  
      38  log.info(
      39 -    "Starting (APP_ENV=%s, DATABASE_URL set: %s)",             
      39 +    "Starting (APP_ENV=%s, DATABASE_URL set: %s, storage config
         +ured: %s)",                                                    
      40      config.APP_ENV,
      41      "yes" if config.DATABASE_URL else "no",
      42 +    "yes" if config.SUPABASE_URL and config.SUPABASE_SERVICE_RO
         +LE_KEY and config.STORAGE_BUCKET else "no",                    
      43  )
      44  
      45  
     ...
       96  # --- Routes -------------------------------------------------
           --------------------------------------
       97  
       98  app.include_router(auth.router)
       99 +app.include_router(pos.router)                                
      100  
      101  
      102  @app.get("/")

⏺ Update(scripts/init_db.py)
  ⎿  Added 7 lines
       88                  (username, hash_password(password), is_creator
           , is_approver),
       89              )
       90              print(f"  {username}: created")
       91 +                                                              
       92 +    if args.reset:  # the tables are gone, so their PDFs must 
          +go too                                                        
       93 +        try:                                                  
       94 +            print(f"Reset: removed {storage.delete_all()} PDFs
          + from the storage bucket")                                    
       95 +        except storage.StorageError:                          
       96 +            print("WARNING: couldn't empty the storage bucket 
          +(see the log line above); old PDFs remain",                   
       97 +                  file=sys.stderr)                            
       98      return 0
       99  
      100  

⏺ Update(scripts/init_db.py)
  ⎿  Added 1 line, removed 1 line
      17  ROOT = Path(__file__).resolve().parent.parent
      18  sys.path.insert(0, str(ROOT))  # lets "import app" work when th
          is file is run as a plain script
      19  
      20 -from app import config, db  # noqa: E402                       
      20 +from app import config, db, storage  # noqa: E402              
      21  from app.auth import MAX_PASSWORD_BYTES, hash_password  # noqa:
           E402
      22  
      23  SEED_USERS = [

⏺ Update(scripts/init_db.py)
  ⎿  Added 1 line
      3  Run from the project root:
      4      .venv/bin/python scripts/init_db.py
      5      .venv/bin/python scripts/init_db.py --reset --confirm <supab
         ase-project-ref>   # DELETES ALL DATA first
      6 +                                                                
        +                # (tables and stored PDFs)                      
      7  
      8  Reads DATABASE_URL and SEED_PASSWORD from the environment (.env 
         locally) and never prints either.
      9  Users that already exist are left exactly as they are; to change
          their password, use --reset.

⏺ Now the unit tests. The in-memory users fixture moves into conftest so the
  upload tests can share it:

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  ROOT = Path(__file__).resolve().parent.parent
     PASSWORD = "correct horse battery staple"
     … +40 lines (ctrl+o to expand)
  ⎿  Updated tests/test_auth.py +1 -43
      10  import sys
      11  from pathlib import Path
      12  
      13 -import bcrypt                                                  
      13  import pytest
      14  from fastapi.testclient import TestClient
      15  
      16  from app import auth
      17  from app.main import app
      18 +from tests.conftest import PASSWORD, login                     
      19  
      20  ROOT = Path(__file__).resolve().parent.parent
      21 -PASSWORD = "correct horse battery staple"                      
      22 -                                                               
      23 -                                                               
      24 -def make_row(user_id, username, is_creator, is_approver):      
      25 -    # rounds=4 keeps the tests fast; checkpw works with any cos
         -t.                                                             
      26 -    password_hash = bcrypt.hashpw(PASSWORD.encode(), bcrypt.gen
         -salt(rounds=4)).decode()                                       
      27 -    return {"id": user_id, "username": username, "password_hash
         -": password_hash,                                              
      28 -            "is_creator": is_creator, "is_approver": is_approve
         -r, "session_version": 0}                                       
      29 -                                                               
      30 -                                                               
      31 -@pytest.fixture                                                
      32 -def users(monkeypatch):                                        
      33 -    table = {row["username"]: row for row in [                 
      34 -        make_row(1, "creator1", True, False),                  
      35 -        make_row(2, "creator2", True, False),                  
      36 -        make_row(3, "approver1", False, True),                 
      37 -        make_row(4, "lead1", True, True),                      
      38 -    ]}                                                         
      39 -                                                               
      40 -    def by_id(user_id):                                        
      41 -        return next((r for r in table.values() if r["id"] == us
         -er_id), None)                                                  
      42 -                                                               
      43 -    def end_all_sessions(user_id, session_version):  # same rul
         -e as the SQL UPDATE                                            
      44 -        row = by_id(user_id)                                   
      45 -        if row and row["session_version"] == session_version:  
      46 -            row["session_version"] += 1                        
      47 -            return True                                        
      48 -        return False                                           
     … +17 lines (ctrl+o to expand)

⏺ Write(tests/conftest.py)
  ⎿  Added 54 lines, removed 6 lines
       1  """Runs before any test module imports the app.
       2  
       3 -Unit tests must never touch a real database or use real secrets
         -. These values are set before app.config                       
       4 -loads .env, and python-dotenv never overrides a variable that i
         -s already set, so whatever is in .env is                       
       5 -ignored for these three.                                       
       3 +Unit tests must never touch a real database, real storage or re
         +al secrets. These values are set before                        
       4 +app.config loads .env, and python-dotenv never overrides a vari
         +able that is already set, so whatever is                       
       5 +in .env is ignored for them.                                   
       6  """
       7  import os
       8  
       9 -import pytest                                                  
      10 -                                                               
       9  os.environ["DATABASE_URL"] = ""
      10  os.environ["SESSION_SECRET"] = "test-only-session-secret-" + "x
          " * 32
      11  os.environ["APP_ENV"] = "development"
     ...
      13  os.environ["SUPABASE_SERVICE_ROLE_KEY"] = ""
      14  os.environ["STORAGE_BUCKET"] = ""
      15  
      16 +import bcrypt  # noqa: E402  (after the environment is set)    
      17 +import pytest  # noqa: E402                                    
      18 +from fastapi.testclient import TestClient  # noqa: E402        
      19  
      20 +from app import auth, db  # noqa: E402                         
      21 +from app.main import app  # noqa: E402                         
      22 +                                                               
      23 +PASSWORD = "correct horse battery staple"                      
      24 +                                                               
      25 +                                                               
      26  @pytest.fixture(autouse=True)
      27  def close_db_pool_after_each_test():
      28      """Tests point DATABASE_URL at different places; don't let 
          one test's pool leak into the next."""
      29      yield
      23 -    from app import db                                         
      30      db.close_pool()
      31 +                                                               
      32 +                                                               
      33 +def make_row(user_id, username, is_creator, is_approver):      
      34 +    # rounds=4 keeps the tests fast; checkpw works with any cos
         +t.                                                             
      35 +    password_hash = bcrypt.hashpw(PASSWORD.encode(), bcrypt.gen
         +salt(rounds=4)).decode()                                       
      36 +    return {"id": user_id, "username": username, "password_hash
         +": password_hash,                                              
      37 +            "is_creator": is_creator, "is_approver": is_approve
         +r, "session_version": 0}                                       
      38 +                                                               
      39 +                                                               
      40 +@pytest.fixture                                                
      41 +def users(monkeypatch):                                        
      42 +    """The four demo users in memory, replacing the three datab
         +ase functions in app.auth."""                                  
      43 +    table = {row["username"]: row for row in [                 
      44 +        make_row(1, "creator1", True, False),                  
      45 +        make_row(2, "creator2", True, False),                  
      46 +        make_row(3, "approver1", False, True),                 
      47 +        make_row(4, "lead1", True, True),                      
      48 +    ]}                                                         
      49 +                                                               
      50 +    def by_id(user_id):                                        
      51 +        return next((r for r in table.values() if r["id"] == us
         +er_id), None)                                                  
      52 +                                                               
      53 +    def end_all_sessions(user_id, session_version):  # same rul
         +e as the SQL UPDATE                                            
      54 +        row = by_id(user_id)                                   
      55 +        if row and row["session_version"] == session_version:  
      56 +            row["session_version"] += 1                        
      57 +            return True                                        
      58 +        return False                                           
      59 +                                                               
      60 +    monkeypatch.setattr(auth, "load_user_by_username", lambda n
         +ame: table.get(name))                                          
      61 +    monkeypatch.setattr(auth, "load_user_by_id", by_id)        
      62 +    monkeypatch.setattr(auth, "end_all_sessions", end_all_sessi
         +ons)                                                           
      63 +    return table                                               
      64 +                                                               
      65 +                                                               
      66 +@pytest.fixture                                                
      67 +def client():                                                  
      68 +    return TestClient(app)  # fresh cookie jar for every test  
      69 +                                                               
      70 +                                                               
      71 +def login(client, username, password=PASSWORD):                
      72 +    return client.post("/api/login", json={"username": username
         +, "password": password})                                       

⏺ Bash(sed -i '' 's/^from tests.conftest import PASSWORD, login$/from conftest
      import PASSWORD, login/' tests/test_auth.py && sed -n '1,25p'
      tests/test_auth.py)
  ⎿  """Login, logout, /api/me and current_user.

     The two database lookups in app.auth are swapped for an in-memory user
     … +24 lines (ctrl+o to expand)
  ⎿  Updated tests/test_auth.py +1 -1
      15  
      16  from app import auth
      17  from app.main import app
      18 -from tests.conftest import PASSWORD, login                     
      18 +from conftest import PASSWORD, login                           
      19  
      20  ROOT = Path(__file__).resolve().parent.parent
      21  

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  Updated tests/test_auth.py +2 -2
      1  """Login, logout, /api/me and current_user.
      2  
      3 -The two database lookups in app.auth are swapped for an in-memor
        -y user table, so these tests never                              
      4 -touch a database. Everything else (bcrypt, the signed cookie, th
        -e routes) is the real code.                                     
      3 +The database functions in app.auth are swapped for an in-memory 
        +user table (the `users` fixture in                              
      4 +conftest.py), so these tests never touch a database. Everything 
        +else (bcrypt, the signed cookie, the routes) is the real code.  
      5  """
      6  import base64
      7  import json

⏺ Write(tests/test_upload.py)
  ⎿  Wrote 89 lines to tests/test_upload.py
      1 """POST /api/pos: every refusal happens before the database or st
        orage is touched.
      2 
      3 The happy path and the storage-failure rollback need the real dat
        abase and bucket; they are checked over
      4 real HTTP (see the Phase 2 evidence), not here.
      5 """
      6 import pytest
      7 
      8 from app import db, pos, storage
     … +81 lines (ctrl+o to expand)

⏺ Write(tests/test_permissions.py)
  ⎿  Wrote 53 lines to tests/test_permissions.py
       1 """app/permissions.py: the visibility and creator rules (Phase 2
         )."""
       2 import pytest
       3 
       4 from app.auth import User
       5 from app.permissions import Denied, can_view, require_creator, r
         equire_view
       6 
       7 CREATOR1 = User(1, "creator1", True, False)
       8 CREATOR2 = User(2, "creator2", True, False)
     … +45 lines (ctrl+o to expand)

  Ran 1 shell command (ctrl+o to expand)

⏺ The tests caught a real bug: a POST with no Content-Type header crashed the
  parser and returned 500. The route now checks for multipart before parsing:

⏺ Update(app/pos.py)
  ⎿  Added 2 lines
       95      if declared.isdigit() and int(declared) > MAX_BODY_BYTES:
       96          raise HTTPException(status_code=413, detail=TOO_LARGE)
             # refused without reading the body
       97  
       98 +    if not request.headers.get("content-type", "").startswith(
          +"multipart/form-data"):                                       
       99 +        raise HTTPException(status_code=422, detail=NO_FILE)  
          +# the parser would crash without this header                  
      100      try:
      101          form = await MultiPartParser(request.headers, read_lim
           ited(request), max_files=1, max_fields=10).parse()
      102      except BodyTooLarge:

  Ran 4 shell commands (ctrl+o to expand)

⏺ A stray token broke that command. Re-running it cleanly:

  Ran 3 shell commands (ctrl+o to expand)
⏺ The live DB is back to the four users with empty tables, the bucket is empty,
  and check_db passes 16 of 16. Now the pin, docs, tests and commit:

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  ok

     No broken requirements found.
     64 passed, 1 warning in 9.05s
  ⎿  Updated .env.example +1 -1
      12  # Changing it logs everyone out.
      13  SESSION_SECRET=
      14  
      15 -# Phase 2: Supabase project URL, server-only service_role key, 
         -private bucket name                                            
      15 +# Supabase project URL, server-only secret key (sb_secret_... o
         +r legacy service_role), private bucket name                    
      16  SUPABASE_URL=
      17  SUPABASE_SERVICE_ROLE_KEY=
      18  STORAGE_BUCKET=
  ⎿  Updated CLAUDE.md +4 -3
      15  
      16  - Python 3.12.7 + FastAPI, one service. Every rule lives in the
           JSON API under `/api`.
      17  - UI: static HTML + vanilla JS calling `/api` with `fetch`. No 
          Jinja, no framework, no build step.
      18 -- Postgres on Supabase, psycopg 3, plain SQL in `db/schema.sql`
         -. No ORM, no migration tool.                                   
      18 +- Postgres on Supabase, psycopg 3 with a small `psycopg_pool` p
         +ool (max 4, opened lazily, connections checked on              
      19 +  checkout) inside `app/db.py`, plain SQL in `db/schema.sql`. N
         +o ORM, no migration tool.                                      
      20  - PDFs in a private Supabase Storage bucket via the `supabase` 
          client, opened through short-lived signed URLs.
      21  - Own login: bcrypt + Starlette `SessionMiddleware` (signed coo
          kie with the user id + `session_version`;
      22    logout bumps the version, ending that user's sessions everywh
          ere). No sessions table, no JWT.
      23  - pdfplumber for the text layer. Dates via `datetime.strptime` 
          over a fixed list of day-first formats (no dateutil).
      24  - Config from `os.environ` (python-dotenv for local only). stdl
          ib logging to stdout.
      25  - Render free tier, native Python runtime (no Docker).
      25 -- Approved libraries: fastapi, uvicorn, itsdangerous, python-mu
         -ltipart, psycopg[binary], bcrypt, supabase,                    
      26 -  pdfplumber, python-dotenv; pytest (dev only).                
      26 +- Approved libraries: fastapi, uvicorn, itsdangerous, python-mu
         +ltipart, psycopg[binary], psycopg-pool, bcrypt,                
      27 +  supabase, pdfplumber, python-dotenv; pytest (dev only).      
      28  
      29  ## Non-negotiables
      30  
  ⎿  Updated docs/DEPLOY.md +5 -2
       7  - **`DATABASE_URL`:** Project > Connect > **Session pooler** UR
          I (port 5432), with `?sslmode=require` appended.
       8    - Not the direct `db.<ref>.supabase.co` host: it is IPv6-only
           and Render can't reach it.
       9    - Not the transaction pooler (port 6543): it breaks psycopg's
           prepared statements.
      10 -- **Storage (Phase 2):** a private bucket. Its name goes in `ST
         -ORAGE_BUCKET`. The service_role key is                         
      11 -  server-only and never goes in the browser.                   
      10 +- **Storage:** a private bucket. Its name goes in `STORAGE_BUCK
         +ET`.                                                           
      11 +  - `SUPABASE_SERVICE_ROLE_KEY` holds the server-only secret ke
         +y. The new `sb_secret_...` format works with                   
      12 +    supabase 2.34.1. It never goes to the browser.             
      13 +  - Optional extra guard, set on the bucket in the dashboard: a
         + 5 MB file size limit and allowed MIME type                    
      14 +    `application/pdf`. The app already enforces both itself.   
      15  - **Free projects pause after about a week idle.** Dashboard > 
          Restore project, then wait for `/health` to
      16    return 200.
      17  
  ⎿  Updated docs/PLAN.md +10 -4
      11  
      12  - Python 3.12.7 + FastAPI, one service. Every rule lives in the
           JSON API under `/api`.
      13  - UI: static HTML pages + vanilla JS calling `/api` with `fetch
          `. No templates, no framework, no build step.
      14 -- Postgres on Supabase (free tier), psycopg 3, plain SQL in `db
         -/schema.sql`. No ORM, no migration tool.                       
      14 +- Postgres on Supabase (free tier, Tokyo), psycopg 3, plain SQL
         + in `db/schema.sql`. No ORM, no migration tool.                
      15 +  Connections come from a small pool in `app/db.py`: opening on
         +e costs 1-3 s at this distance, reusing one ~0.2 s.            
      16 +  The pool has max 4 connections, opens lazily (the app starts 
         +with the DB down), checks each connection                      
      17 +  when it's handed out, and waits at most 5 s, so `/health` ans
         +wers 503 in about 5 s when the DB is unreachable.              
      18  - PDFs in a private Supabase Storage bucket via the `supabase` 
          client, opened through 60 s signed URLs.
      19  - Own login: bcrypt hashes + Starlette `SessionMiddleware` (sig
          ned cookie holding the user id and
      20    `session_version`). Logout bumps `session_version`, so it end
          s that user's sessions everywhere,
     ...
      22  - pdfplumber for the text layer. Dates via `datetime.strptime` 
          over a fixed list of day-first formats.
      23  - Config from `os.environ` (python-dotenv loads `.env` locally 
          only). stdlib logging to stdout.
      24  - Render free tier, native Python runtime (no Docker).
      22 -- Approved libraries: fastapi, uvicorn, itsdangerous, python-mu
         -ltipart, psycopg[binary], bcrypt, supabase,                    
      23 -  pdfplumber, python-dotenv; pytest (dev). Anything else: ask f
         -irst.                                                          
      25 +- Approved libraries: fastapi, uvicorn, itsdangerous, python-mu
         +ltipart, psycopg[binary], psycopg-pool, bcrypt,                
      26 +  supabase, pdfplumber, python-dotenv; pytest (dev). Anything e
         +lse: ask first.                                                
      27  
      28  ## Layout
      29  
      30  ```
      31  app/main.py         app, error handling, request logging, /heal
          th, static mount
      32  app/config.py       env vars (values never logged)
      30 -app/db.py           connect()                                  
      33 +app/db.py           connect() from a small connection pool     
      34  app/auth.py         login / logout / me, bcrypt, current_user -
          > 401
      35  app/permissions.py  EVERY authorization rule (403 / 404 / 409)
      36  app/pos.py          /api/pos routes: load -> permissions -> SQL
           + history -> commit
     ...
      267    - `--reset` drops every table first (and, from Phase 2, empt
           ies the bucket). It only runs if also given
      268      `--confirm <supabase-project-ref>`, and that ref must matc
           h the one in `DATABASE_URL` (pooler user
      269      `postgres.<ref>`).
      270 +- **`scripts/check_db.py`**: RLS, bcrypt hashes, append-only h
          +istory and the reject-reason rule (on rolled-back             
      271 +  throwaway rows), plus a fingerprint of the users table and s
          +chema.                                                        
      272 +- **`scripts/smoke_auth.py BASE_URL`**: login / logout / tampe
          +r / replay checks over real HTTP.                             
      273  - **`scripts/smoke_permissions.py BASE_URL`**:
      274    - Stdlib only (`urllib`, `http.cookiejar`, `concurrent.futur
           es`). Logs in as the four users with
      275      `SEED_PASSWORD`.
  ⎿  Updated requirements.txt +1
       4  itsdangerous==2.2.0       # signs the session cookie (needed by
           Starlette's SessionMiddleware)
       5  python-multipart==0.0.34  # lets FastAPI read file uploads
       6  psycopg[binary]==3.3.9    # Postgres driver; the binary extra b
          undles libpq
       7 +psycopg-pool==3.3.3       # keeps a few database connections op
         +en and reuses them                                             
       8  bcrypt==5.0.0             # password hashing
       9  supabase==2.34.1          # Supabase client, used only for Stor
          age
      10  pdfplumber==0.11.11       # reads the PDF text layer

⏺ All 64 tests pass. Scanning for secrets and committing:

  Ran 1 shell command (ctrl+o to expand)

⏺ Phase 2 is committed as 297b0cf and 64 unit tests pass. The client accepts the
  sb_secret_ key, so Arjun doesn't need to switch to the legacy one. The live
  DB is back to the four users, with no POs or history and an empty bucket.

  /health timing, before and after the pool

  ┌────────────────────────────────────┬────────────────────────────────────┐
  │                Case                │               Result               │
  ├────────────────────────────────────┼────────────────────────────────────┤
  │ Before (a new connection each      │ 2.53 / 3.23 / 2.43 / 8.66 / 1.80 s │
  │ time)                              │                                    │
  ├────────────────────────────────────┼────────────────────────────────────┤
  │ After, first call (opens the pool) │ 2.12 s                             │
  ├────────────────────────────────────┼────────────────────────────────────┤
  │ After, normal calls                │ 0.78–0.86 s                        │
  ├────────────────────────────────────┼────────────────────────────────────┤
  │ Stale connection (I cut every open │ 200 in 1.98 s: the dead connection │
  │  DB connection through a local     │  was replaced, not handed to the   │
  │ proxy)                             │ route                              │
  ├────────────────────────────────────┼────────────────────────────────────┤
  │ DB unreachable (proxy stopped)     │ 503 in 5.00 s, three times         │
  ├────────────────────────────────────┼────────────────────────────────────┤
  │ DB back                            │ 200 again 3.5 s later              │
  └────────────────────────────────────┴────────────────────────────────────┘

  The app starts with the DB down because the pool opens lazily.

  Phase 2, over real HTTP on 127.0.0.1

  ┌─────────────────────────────┬───────────────────────────────────────────┐
  │            Check            │                  Result                   │
  ├─────────────────────────────┼───────────────────────────────────────────┤
  │ creator1 uploads sample_1   │ 201: DRAFT, extraction_method manual, one │
  │                             │  CREATE history entry by creator1         │
  ├─────────────────────────────┼───────────────────────────────────────────┤
  │ Object in the bucket        │ yes, under a random name pos/<uuid>.pdf   │
  ├─────────────────────────────┼───────────────────────────────────────────┤
  │                             │ 302 to the signed URL (Cache-Control:     │
  │ creator1 opens the PDF link │ no-store). The URL serves                 │
  │                             │ application/pdf, 43,211 bytes, identical  │
  │                             │ to sample_1                               │
  ├─────────────────────────────┼───────────────────────────────────────────┤
  │ creator2 asks for that PDF  │ 404, no redirect. It isn't in their list  │
  │                             │ either                                    │
  ├─────────────────────────────┼───────────────────────────────────────────┤
  │ approver1 asks for it while │ 404, no redirect. It isn't in their list  │
  │  it's a DRAFT               │ either                                    │
  ├─────────────────────────────┼───────────────────────────────────────────┤
  │ approver1 uploads           │ 403                                       │
  ├─────────────────────────────┼───────────────────────────────────────────┤
  │ 6 MB file, Content-Length   │ 413, refused before the body is read      │
  │ sent                        │                                           │
  ├─────────────────────────────┼───────────────────────────────────────────┤
  │ 6 MB file, chunked with no  │ 413, stopped while reading                │
  │ Content-Length              │                                           │
  ├─────────────────────────────┼───────────────────────────────────────────┤
  │ .txt renamed to .pdf        │ 415                                       │
  ├─────────────────────────────┼───────────────────────────────────────────┤
  │ Public URL with no token    │ 400 "Bucket not found" (the bucket is     │
  │                             │ private)                                  │
  ├─────────────────────────────┼───────────────────────────────────────────┤
  │ Object URL with no          │ 400                                       │
  │ credentials                 │                                           │
  ├─────────────────────────────┼───────────────────────────────────────────┤
  │ Signed-URL path with the    │ 400                                       │
  │ token removed               │                                           │
  ├─────────────────────────────┼───────────────────────────────────────────┤
  │ Signed URL with a 2 s       │ 200 at once; 400 "exp claim timestamp     │
  │ expiry                      │ check failed" 5 s later                   │
  ├─────────────────────────────┼───────────────────────────────────────────┤
  │ Storage failure (second     │ 502 with a friendly message. PO and       │
  │ server pointed at a bucket  │ history row counts unchanged, no object   │
  │ that doesn't exist)         │ created. One log line, no traceback       │
  └─────────────────────────────┴───────────────────────────────────────────┘

  Fixed along the way
  - A real bug the unit tests caught: an upload with no Content-Type header
    crashed the multipart parser with a 500. It now returns 422.
  - Evidence-script issues, not app bugs: Python's urllib can't read the
    server's early 413 reply, so those two checks use curl. A case-sensitive
    header lookup was also fixed.

  For you
  - Before pushing: set SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY and
    STORAGE_BUCKET on Render. Without them the app still starts, but uploads
    return 502.
  - Cleanup method: I ran init_db.py --reset --confirm "$REF", with the ref
    taken from DATABASE_URL inside the command so it never printed. Before that
    I confirmed every PO and object in the DB and bucket came from this phase's
    runs.
  - Noisy logs during an outage: while the DB is unreachable, the pool logs a
    "couldn't connect" warning about twice a second as it retries. I've left it
    as is.
  - Optional: in the Supabase dashboard, give the bucket a 5 MB size limit and
    allow only application/pdf. The app already enforces both, so this is just a
    second guard.

❯ Reviewed and pushed Phase 2. Good catch on the missing Content-Type crash.    
  Leave the pool warning noise as is. I'll suggest the bucket limits to Arjun.  
                                                                                
  Phase 3: the workflow. It's the most heavily graded part, so I want it boring 
  and correct. Re-read CLAUDE.md and docs/PLAN.md first.                        
                                                                                
  Endpoints:                                                                    
  - PUT /api/pos/{id}: full header + lines; replaces the line items.            
  - POST submit: also handles resubmit from REJECTED.                           
  - POST approve, POST reject.                                                  
  - GET /api/pos/{id} includes history, checks and allowed_actions.             
                                                                                
  Every rule lives in app/permissions.py, not in route bodies:                  
  - Approve/reject order: 401 → 403 not an approver → 404 not visible → 403 own 
  PO (whatever the roles; lead1) → 409 not SUBMITTED → 422 empty or whitespace  
  reason.                                                                       
  - Everything else: 401 → 404 → 403 → 409 → 422.                               
  - Creators only see and touch their own POs. Edits only in DRAFT or REJECTED, 
  otherwise 409. Approvers never edit contents (403).                           
  - Decisions: SELECT ... FOR UPDATE → permissions.check → UPDATE + history     
  INSERT, in one transaction.                                                   
                                                                                
  app/checks.py and app/parse.py are pure functions, no DB.                     
  - parse_money: '₹1,24,500.00', 'Rs. 124500', 'INR 1,24,500', '124,500' all →  
  Decimal('124500.00'). Reject junk instead of guessing.                        
  - parse_date: '15-11-2026', '15/11/2026', '15.11.2026', '15 Nov 2026' →       
  2026-11-15 via strptime, day-first. Reject 31-02-2026.                        
  - Required fields: PO number, date, vendor, total.                            
  - qty and unit price > 0.                                                     
  - Line maths: qty × unit price = line total within ₹1.00 inclusive.           
  - PO maths: sum of line totals = PO total within ₹1.00 inclusive.             
  - No line items → 'Line items not checked' (a warning, not a pass).           
  - Results per field, so the UI can highlight them.                            
  - PUT accepts money and dates as strings, through the same parsers.           
  Unparseable values → 422 naming the field.                                    
  - PUT returns check results as warnings. Submit re-runs them from what's      
  stored in the DB and refuses with 422 + issues if any fail.                   
  - Duplicate po_number on PUT → 409 "PO number X already exists", from         
  catching the unique violation, with no owner or contents.                     
                                                                                
  History: SUBMIT, RESUBMIT, APPROVE, REJECT entries with actor, server time    
  and remark.                                                                   
                                                                                
  Tests:                                                                        
  - pytest:                                                                     
    - parse/checks, including every format above and the tolerance edges (₹1.00 
  off passes, ₹1.01 fails).                                                     
    - permissions: the full user × status × action matrix as pure functions.    
  - scripts/smoke_permissions.py BASE_URL:                                      
    - Real HTTP. Logs in as the four users and creates its own POs by uploading 
  samples/sample_1_digital.pdf, then PUT with unique numbers like               
  SMOKE-<run>-<n>.                                                              
    - Prints case / expected / actual; exits non-zero on any mismatch.          
    - Must include:                                                             
      - creator2 GET/PUT/submit on creator1's PO (404)                          
      - creator1 approves (403)                                                 
      - creator2 approves creator1's SUBMITTED PO (403, not 404)                
      - lead1 approves own (403)                                                
      - approver1 approves a DRAFT (404)                                        
      - approve then approve again (409)                                        
      - two concurrent approves (exactly one 200, one 409)                      
      - reject with '   ' (422)                                                 
      - reject → creator edits → resubmit → approve works, and history shows    
  all four entries in order                                                     
      - PUT on SUBMITTED (409)                                                  
      - PUT on APPROVED (409)                                                   
      - approver PUT (403)                                                      
      - submit with failing PO maths (422 + issue on document_total)            
      - submit with no lines shows 'Line items not checked'                     
      - duplicate po_number from a different creator (409, and the message has  
  no username)                                                                  
      - no cookie on every route (401)                                          
                                                                                
  Run pytest and the smoke script against 127.0.0.1 and show me both tables.    
  Then reset the DB back to the four users (empty the bucket too), commit,      
  short reply.                                                                  

⏺ Re-reading both files first, as the phase start requires:

  Ran 1 shell command (ctrl+o to expand)

⏺ Write(app/parse.py)
  ⎿  Wrote 103 lines to app/parse.py
      1 """Reading money and dates from text, and writing numbers back as
         text. Pure functions, no database.
      2 
      3 The same rules apply to what a user types in the form and (from P
        hase 4) to text read from a PDF.
      4 Read what is clearly a value; refuse anything else (ParseError) r
        ather than guess.
      5 """
      6 import re
      7 from datetime import date, datetime
     … +96 lines (ctrl+o to expand)

⏺ Write(app/checks.py)
  ⎿  Wrote 89 lines to app/checks.py
       1 """The PO checks. Pure functions over a PO's header and lines (D
         ecimal / date values), no database.
       2 
       3 Every problem names the field it is about, so the form can highl
         ight that field:
       4     {"field": "document_total", "level": "error", "message": "..
         ."}
       5 Field names: po_number, po_date, vendor_name, document_total, li
         nes, lines.<index>.<column>
       6 (index counts from 0, like the array; messages count lines from 
     … +84 lines (~4 KB) (ctrl+o to expand)

⏺ Now the workflow rules in permissions.py:

⏺ Write(app/permissions.py)
  ⎿  Added 58 lines, removed 1 line
       1  """Every authorization rule lives here: who may see or do what.
           (Who you are is app/auth.py.)
       2  
       3  These are plain functions of the user and the PO row, with no d
          atabase or HTTP calls, so all the rules
       4 -can be read and tested in one place. Phase 3 adds the workflow 
         -rules (edit, submit, approve, reject).                         
       4 +can be read and tested in one place. Routes call check() after 
         +locking the PO row and before changing it.                     
       5  
       6  403 means "you can see this PO, but this action isn't yours". 4
          04 means "you can't see it", and is also
       7  the answer when the PO doesn't exist, so ids can't be probed to
           learn which POs exist.
       8 +409 means "this action isn't possible in the PO's current statu
         +s".                                                            
       9 +                                                               
      10 +Order of checks (the first failing rule wins):                 
      11 +    approve / reject:  403 not an approver -> 404 not visible -
         +> 403 own PO -> 409 not SUBMITTED                              
      12 +    edit / submit:     404 not visible -> 403 not the PO's crea
         +tor -> 409 wrong status                                        
      13 +(401 comes before all of these, in app/auth.py; 422 for bad inp
         +ut comes after, in the route.)                                 
      14  """
      15  from fastapi import HTTPException
      16  
     ...
      18  
      19  NOT_FOUND = "PO not found."
      20  
      21 +# The brief's status table, as data: action -> (statuses it is 
         +allowed from, status it leads to).                             
      22 +TRANSITIONS = {                                                
      23 +    "submit":  ({"DRAFT", "REJECTED"}, "SUBMITTED"),   # from R
         +EJECTED this is a resubmit                                     
      24 +    "approve": ({"SUBMITTED"}, "APPROVED"),             # APPRO
         +VED is final: nothing leaves it                                
      25 +    "reject":  ({"SUBMITTED"}, "REJECTED"),                    
      26 +}                                                              
      27 +EDITABLE = {"DRAFT", "REJECTED"}                        # SUBMI
         +TTED and APPROVED are locked                                   
      28 +ACTIONS = ("edit", "submit", "approve", "reject")              
      29  
      30 +                                                               
      31  class Denied(HTTPException):
      32      """A refused request. FastAPI answers it like any HTTPExcep
          tion: {"error": message}."""
      33  
     ...
      54  def require_creator(user: User) -> None:
      55      if not user.is_creator:
      56          raise Denied(403, "Only creators can upload POs.")
      57 +                                                               
      58 +                                                               
      59 +# --- Changing a PO -------------------------------------------
         +-------------------------------------                          
      60 +                                                               
      61 +def check(action: str, user: User, po: dict | None) -> None:   
      62 +    """Raise Denied unless `user` may do `action` ("edit", "sub
         +mit", "approve", "reject") to `po` now.                        
      63 +    `po` is None if no PO has that id."""                      
      64 +    if action in ("approve", "reject"):                        
      65 +        verb = "approved" if action == "approve" else "rejected
         +"                                                              
      66 +        if not user.is_approver:                               
      67 +            raise Denied(403, "Only approvers can approve or re
         +ject POs.")                                                    
      68 +        require_view(user, po)                                 
      69 +        if po["created_by"] == user.id:  # whatever roles you h
         +ave (lead1 is creator and approver)                            
      70 +            raise Denied(403, f"You can't {action} a PO you cre
         +ated.")                                                        
      71 +        if po["status"] not in TRANSITIONS[action][0]:         
      72 +            raise Denied(409, f"Only a SUBMITTED PO can be {ver
         +b}; this one is {po['status']}.")                              
      73 +        return                                                 
      74 +                                                               
      75 +    if action in ("edit", "submit"):                           
      76 +        require_view(user, po)                                 
      77 +        if po["created_by"] != user.id or not user.is_creator: 
      78 +            raise Denied(403, "Only the PO's creator can change
         + or submit it.")                                               
      79 +        allowed = EDITABLE if action == "edit" else TRANSITIONS
         +["submit"][0]                                                  
      80 +        if po["status"] not in allowed:                        
      81 +            verb = "edited" if action == "edit" else "submitted
         +"                                                              
      82 +            raise Denied(409, f"This PO is {po['status']}, so i
         +t can't be {verb}.")                                           
      83 +        return                                                 
      84 +                                                               
      85 +    raise ValueError(f"unknown action {action!r}")             
      86 +                                                               
      87 +                                                               
      88 +def allowed_actions(user: User, po: dict) -> list[str]:        
      89 +    """The actions check() would allow right now. The UI shows 
         +a button only for these, and since this                        
      90 +    calls check() itself, the buttons can never disagree with w
         +hat the server enforces."""                                    
      91 +    allowed = []                                               
      92 +    for action in ACTIONS:                                     
      93 +        try:                                                   
      94 +            check(action, user, po)                            
      95 +            allowed.append(action)                             
      96 +        except Denied:                                         
      97 +            pass                                               
      98 +    return allowed                                             

⏺ Now the routes in pos.py:

⏺ Write(app/pos.py)
  ⎿  Added 287 lines, removed 23 lines
       1 -"""/api/pos routes. Each one: who is calling (auth) -> may they
         - (permissions) -> SQL + history -> commit."""                  
       1 +"""/api/pos routes. Each one: who is calling (auth) -> may they
         + (permissions) -> read input -> SQL + history.                 
       2 +                                                               
       3 +Every change to a PO runs in one transaction that starts by loc
         +king the PO row (SELECT ... FOR UPDATE).                       
       4 +Two people acting on the same PO at once are therefore served o
         +ne after the other: the second sees what                       
       5 +the first did (e.g. the PO is already APPROVED) and is refused 
         +with 409.                                                      
       6 +"""                                                            
       7 +import json                                                    
       8  import logging
       9  
      10 +import psycopg                                                 
      11  from fastapi import APIRouter, Depends, HTTPException, Request
      12  from fastapi.responses import RedirectResponse
      13  from starlette.concurrency import run_in_threadpool
      14  from starlette.datastructures import UploadFile
      15  from starlette.formparsers import MultiPartException, MultiPart
          Parser
      16  
      10 -from app import db, permissions, storage                       
      17 +from app import checks, db, permissions, storage               
      18  from app.auth import User, current_user
      19 +from app.parse import ParseError, decimal_text, parse_date, par
         +se_money, parse_number                                         
      20  
      21  log = logging.getLogger("app.pos")
      22  router = APIRouter(prefix="/api")
     ...
      25  
      26  MAX_PDF_BYTES = 5 * 1024 * 1024                 # 5 MB, from th
          e brief
      27  MAX_BODY_BYTES = MAX_PDF_BYTES + 64 * 1024      # plus room for
           the multipart wrapping around the file
      28 +MAX_JSON_BYTES = 1024 * 1024                    # a PO edit is 
         +a few KB; refuse anything absurd                               
      29  TOO_LARGE = "The PDF is larger than 5 MB."
      30  NO_FILE = "Choose a PDF file to upload (multipart/form-data, fi
          eld name 'file')."
      31  NOT_A_PDF = "That file isn't a PDF."
     ...
      36  """
      37  
      38  
      30 -# --- JSON shapes (money as strings, dates as ISO) ------------
         --------------------------------------                          
      39 +class IssuesError(Exception):                                  
      40 +    """A 422 listing every problem: {"error": message, "issues"
         +: [{"field", "level", "message"}, ...]}.                       
      41 +    Answered by the handler in app/main.py."""                 
      42  
      43 +    def __init__(self, message: str, issues: list[dict]):      
      44 +        super().__init__(message)                              
      45 +        self.message, self.issues = message, issues            
      46 +                                                               
      47 +                                                               
      48 +# --- Loading and JSON shapes (money as strings, dates as ISO) 
         +-------------------------------------                          
      49 +                                                               
      50 +def load_po(conn, po_id: int) -> dict | None:                  
      51 +    return conn.execute(PO_SELECT + " WHERE po.id = %s", (po_id
         +,)).fetchone()                                                 
      52 +                                                               
      53 +                                                               
      54 +def lock_po(conn, po_id: int) -> dict | None:                  
      55 +    """Load the PO and lock its row until this transaction ends
         +; anyone else changing it waits."""                            
      56 +    return conn.execute(PO_SELECT + " WHERE po.id = %s FOR UPDA
         +TE OF po", (po_id,)).fetchone()                                
      57 +                                                               
      58 +                                                               
      59 +def load_lines(conn, po_id: int) -> list[dict]:                
      60 +    return conn.execute("SELECT * FROM line_items WHERE po_id =
         + %s ORDER BY line_no", (po_id,)).fetchall()                    
      61 +                                                               
      62 +                                                               
      63 +def load_history(conn, po_id: int) -> list[dict]:              
      64 +    return conn.execute(                                       
      65 +        "SELECT a.*, u.username AS actor FROM po_actions a JOIN
         + users u ON u.id = a.actor_id"                                 
      66 +        " WHERE a.po_id = %s ORDER BY a.id",                   
      67 +        (po_id,),                                              
      68 +    ).fetchall()                                               
      69 +                                                               
      70 +                                                               
      71  def po_json(po: dict) -> dict:
      72      return {
      73          "id": po["id"],
      74          "po_number": po["po_number"],
      75          "po_date": po["po_date"].isoformat() if po["po_date"] e
          lse None,
      76          "vendor_name": po["vendor_name"],
      38 -        "document_total": str(po["document_total"]) if po["docu
         -ment_total"] is not None else None,                            
      77 +        "document_total": decimal_text(po["document_total"], 2)
         +,                                                              
      78          "status": po["status"],
      79          "created_by": po["created_by"],
      80          "created_by_username": po["created_by_username"],
     ...
       85      }
       86  
       87  
       88 +def line_json(line: dict) -> dict:                            
       89 +    return {                                                  
       90 +        "line_no": line["line_no"],                           
       91 +        "sku": line["sku"],                                   
       92 +        "description": line["description"],                   
       93 +        "quantity": decimal_text(line["quantity"]),           
       94 +        "unit_price": decimal_text(line["unit_price"], 2),    
       95 +        "line_total": decimal_text(line["line_total"], 2),    
       96 +    }                                                         
       97 +                                                              
       98 +                                                              
       99  def history_json(entry: dict) -> dict:
      100      return {
      101          "action": entry["action"],
     ...
      103          "from_status": entry["from_status"],
      104          "to_status": entry["to_status"],
      105          "remark": entry["remark"],
       56 -        "at": entry["created_at"].isoformat(),                
      106 +        "at": entry["created_at"].isoformat(),  # database ser
          +ver time                                                      
      107      }
      108  
      109  
       60 -def load_po(conn, po_id: int) -> dict | None:                 
       61 -    return conn.execute(PO_SELECT + " WHERE po.id = %s", (po_i
          -d,)).fetchone()                                               
      110 +def po_detail(conn, po: dict, user: User) -> dict:            
      111 +    """Everything the PO page shows: header, lines, check resu
          +lts, history, and allowed actions."""                         
      112 +    lines = load_lines(conn, po["id"])                        
      113 +    return {                                                  
      114 +        **po_json(po),                                        
      115 +        "lines": [line_json(line) for line in lines],         
      116 +        "checks": checks.run_checks(po, lines),               
      117 +        **checks.totals_summary(po, lines),                   
      118 +        "history": [history_json(entry) for entry in load_hist
          +ory(conn, po["id"])],                                         
      119 +        "allowed_actions": permissions.allowed_actions(user, p
          +o),                                                           
      120 +    }                                                         
      121  
      122  
       64 -# --- Upload -------------------------------------------------
          ---------------------------------------                        
      123 +# --- Reading request bodies ---------------------------------
          +--------------------------------------                        
      124  
      125  class BodyTooLarge(Exception):
      126      pass
      127  
      128  
       70 -async def read_limited(request: Request):                     
       71 -    """The request body chunk by chunk, stopping as soon as it
          - passes MAX_BODY_BYTES. An oversized upload                   
      129 +async def read_limited(request: Request, limit: int):         
      130 +    """The request body chunk by chunk, stopping as soon as it
          + passes `limit` bytes. An oversized body                      
      131      is refused while it is being read, before it's fully recei
           ved or stored anywhere."""
      132      received = 0
      133      async for chunk in request.stream():
      134          received += len(chunk)
       76 -        if received > MAX_BODY_BYTES:                         
      135 +        if received > limit:                                  
      136              raise BodyTooLarge
      137          yield chunk
      138  
      139  
      140 +INVALID_JSON = object()  # marker: the body was not valid JSON
      141 +                                                              
      142 +                                                              
      143 +async def json_body(request: Request):                        
      144 +    """The JSON body, for routes that declare it AFTER current
          +_user: FastAPI runs dependencies in order,                    
      145 +    so the login check (401) always comes first. Broken JSON i
          +s not refused here; the route refuses it                      
      146 +    (422) only after its permission checks, so it can never hi
          +de a 404 or 403."""                                           
      147 +    chunks = []                                               
      148 +    try:                                                      
      149 +        async for chunk in read_limited(request, MAX_JSON_BYTE
          +S):                                                           
      150 +            chunks.append(chunk)                              
      151 +    except BodyTooLarge:                                      
      152 +        raise HTTPException(status_code=413, detail="That requ
          +est is too large.")                                           
      153 +    raw = b"".join(chunks)                                    
      154 +    if not raw.strip():                                       
      155 +        return None                                           
      156 +    try:                                                      
      157 +        return json.loads(raw)                                
      158 +    except ValueError:                                        
      159 +        return INVALID_JSON                                   
      160 +                                                              
      161 +                                                              
      162 +def require_object(body) -> dict:                             
      163 +    if body is None:                                          
      164 +        return {}                                             
      165 +    if body is INVALID_JSON or not isinstance(body, dict):    
      166 +        raise IssuesError("Send a JSON object.", [checks.issue
          +("body", "The request body isn't a JSON object.")])           
      167 +    return body                                               
      168 +                                                              
      169 +                                                              
      170 +def optional_text(body, field: str) -> str | None:            
      171 +    """A free-text field such as a remark: a string or absent,
          + stripped; blank becomes None."""                             
      172 +    value = require_object(body).get(field)                   
      173 +    if value is None:                                         
      174 +        return None                                           
      175 +    if not isinstance(value, str):                            
      176 +        raise IssuesError(f"{field} must be text.", [checks.is
          +sue(field, f"{field} must be text.")])                        
      177 +    return value.strip() or None                              
      178 +                                                              
      179 +                                                              
      180 +# Largest values the database columns can hold (numeric(precis
          +ion, scale)).                                                 
      181 +LIMITS = {                                                    
      182 +    "document_total": 10 ** 12,   # numeric(14,2)             
      183 +    "line_total": 10 ** 12,       # numeric(14,2)             
      184 +    "unit_price": 10 ** 10,       # numeric(14,4)             
      185 +    "quantity": 10 ** 9,          # numeric(12,3)             
      186 +}                                                             
      187 +TEXT_LIMITS = {"po_number": 50, "vendor_name": 200, "sku": 50,
          + "description": 500}                                          
      188 +MAX_LINES = 200                                               
      189 +                                                              
      190 +                                                              
      191 +def read_po_body(body) -> tuple[dict, list[dict]]:            
      192 +    """Turn a PUT body into database values, or raise IssuesEr
          +ror (422) naming every field that couldn't                    
      193 +    be read. Values must be JSON strings (or null): money and 
          +dates go through app/parse.py, so a                           
      194 +    float never enters the system. A missing key means blank, 
          +and `lines` replaces all line items."""                       
      195 +    body = require_object(body)                               
      196 +    issues = []                                               
      197 +                                                              
      198 +    def text(source: dict, key: str, field: str) -> str | None
          +:                                                             
      199 +        value = source.get(key)                               
      200 +        if value is not None and not isinstance(value, str):  
      201 +            issues.append(checks.issue(field, "Must be text (a
          + JSON string)."))                                             
      202 +            return None                                       
      203 +        value = (value or "").strip()                         
      204 +        if len(value) > TEXT_LIMITS[key]:                     
      205 +            issues.append(checks.issue(field, f"Too long (at m
          +ost {TEXT_LIMITS[key]} characters)."))                        
      206 +        return value or None                                  
      207 +                                                              
      208 +    def parsed(source: dict, key: str, field: str, parse, posi
          +tive=False):                                                  
      209 +        value = source.get(key)                               
      210 +        if value is not None and not isinstance(value, str):  
      211 +            issues.append(checks.issue(field, "Must be text (a
          + JSON string), e.g. \"1,24,500.00\"."))                       
      212 +            return None                                       
      213 +        try:                                                  
      214 +            result = parse(value)                             
      215 +        except ParseError as exc:                             
      216 +            issues.append(checks.issue(field, str(exc)))      
      217 +            return None                                       
      218 +        if result is not None and key in LIMITS and result >= 
          +LIMITS[key]:                                                  
      219 +            issues.append(checks.issue(field, "That number is 
          +too large."))                                                 
      220 +        elif result is not None and positive and result <= 0: 
      221 +            # The database refuses these too; say so here inst
          +ead of failing with a 500.                                    
      222 +            issues.append(checks.issue(field, "Must be greater
          + than 0."))                                                   
      223 +        return result                                         
      224 +                                                              
      225 +    header = {                                                
      226 +        "po_number": (text(body, "po_number", "po_number") or 
          +"").upper() or None,                                          
      227 +        "po_date": parsed(body, "po_date", "po_date", parse_da
          +te),                                                          
      228 +        "vendor_name": text(body, "vendor_name", "vendor_name"
          +),                                                            
      229 +        "document_total": parsed(body, "document_total", "docu
          +ment_total", parse_money),                                    
      230 +    }                                                         
      231 +                                                              
      232 +    raw_lines = body.get("lines") or []                       
      233 +    if not isinstance(raw_lines, list) or len(raw_lines) > MAX
          +_LINES:                                                       
      234 +        issues.append(checks.issue("lines", f"lines must be a 
          +list of at most {MAX_LINES} line items."))                    
      235 +        raw_lines = []                                        
      236 +    lines = []                                                
      237 +    for i, raw in enumerate(raw_lines):                       
      238 +        if not isinstance(raw, dict):                         
      239 +            issues.append(checks.issue(f"lines.{i}", "Each lin
          +e item must be a JSON object."))                              
      240 +            continue                                          
      241 +        line = {                                              
      242 +            "sku": text(raw, "sku", f"lines.{i}.sku"),        
      243 +            "description": text(raw, "description", f"lines.{i
          +}.description"),                                              
      244 +            "quantity": parsed(raw, "quantity", f"lines.{i}.qu
          +antity", lambda v: parse_number(v, 3), positive=True),        
      245 +            "unit_price": parsed(raw, "unit_price", f"lines.{i
          +}.unit_price", lambda v: parse_money(v, 4), positive=True),   
      246 +            "line_total": parsed(raw, "line_total", f"lines.{i
          +}.line_total", parse_money),                                  
      247 +        }                                                     
      248 +        if any(value is not None for value in line.values()): 
          + # skip a completely empty row                                
      249 +            lines.append(line)                                
      250 +                                                              
      251 +    if issues:                                                
      252 +        raise IssuesError("Some values couldn't be read. Nothi
          +ng was saved.", issues)                                       
      253 +    return header, lines                                      
      254 +                                                              
      255 +                                                              
      256 +# --- Upload -------------------------------------------------
          +--------------------------------------                        
      257 +                                                              
      258  def clean_filename(name: str | None) -> str:
      259      """Only for display; the stored object gets a random name.
            Drop any folder part a browser sends."""
      260      name = (name or "").replace("\\", "/").rsplit("/", 1)[-1].
           strip()
     ...
      275      if not request.headers.get("content-type", "").startswith(
           "multipart/form-data"):
      276          raise HTTPException(status_code=422, detail=NO_FILE)  
           # the parser would crash without this header
      277      try:
      101 -        form = await MultiPartParser(request.headers, read_lim
          -ited(request), max_files=1, max_fields=10).parse()            
      278 +        stream = read_limited(request, MAX_BODY_BYTES)        
      279 +        form = await MultiPartParser(request.headers, stream, 
          +max_files=1, max_fields=10).parse()                           
      280      except BodyTooLarge:
      281          raise HTTPException(status_code=413, detail=TOO_LARGE)
      104 -    except MultiPartException:  # not multipart, or broken mul
          -tipart                                                        
      282 +    except MultiPartException:  # broken multipart            
      283          raise HTTPException(status_code=422, detail=NO_FILE)
      284      try:
      285          upload = form.get("file")
     ...
      295      if not data.startswith(b"%PDF-"):  # every PDF starts with
            these bytes, whatever its name says
      296          raise HTTPException(status_code=415, detail=NOT_A_PDF)
      297  
      120 -    po = await run_in_threadpool(create_draft, user, filename,
          - data)                                                        
      121 -    return po_json(po)                                        
      298 +    return await run_in_threadpool(create_draft, user, filenam
          +e, data)                                                      
      299  
      300  
      301  def create_draft(user: User, filename: str, data: bytes) -> di
           ct:
     ...
      317              )
      318              storage.upload(key, data)
      319              uploaded = True
      143 -            po = load_po(conn, po_id)                         
      320 +            detail = po_detail(conn, load_po(conn, po_id), use
          +r)                                                            
      321      except storage.StorageError:
      322          raise HTTPException(status_code=502, detail="We couldn
           't save the PDF just now, so nothing was "
      323                                                       "created.
            Please try again in a minute.")
     ...
      326              storage.delete_quietly(key)
      327          raise
      328      log.info("PO %s created by user %s from %s (%d bytes)", po
           _id, user.id, filename, len(data))
      152 -    return po                                                 
      329 +    return detail                                             
      330  
      331  
      332  # --- Reading ------------------------------------------------
           --------------------------------------
     ...
      350      with db.connect() as conn:
      351          po = load_po(conn, po_id)
      352          permissions.require_view(user, po)
      176 -        history = conn.execute(                               
      177 -            "SELECT a.*, u.username AS actor FROM po_actions a
          - JOIN users u ON u.id = a.actor_id"                           
      178 -            " WHERE a.po_id = %s ORDER BY a.id",              
      179 -            (po_id,),                                         
      180 -        ).fetchall()                                          
      181 -    return {**po_json(po), "history": [history_json(entry) for
          - entry in history]}                                           
      353 +        return po_detail(conn, po, user)                      
      354  
      355  
      356  @router.get("/pos/{po_id}/pdf")
     ...
      365          raise HTTPException(status_code=502, detail="We couldn
           't open the PDF just now. Please try again.")
      366      log.info("PDF of PO %s opened by user %s", po_id, user.id)
      367      return RedirectResponse(url, status_code=302, headers={"Ca
           che-Control": "no-store"})
      368 +                                                              
      369 +                                                              
      370 +# --- Editing ------------------------------------------------
          +--------------------------------------                        
      371 +                                                              
      372 +@router.put("/pos/{po_id}")                                   
      373 +def edit_po(po_id: int, user: User = Depends(current_user), bo
          +dy=Depends(json_body)):                                       
      374 +    """Replace the header and all line items. 401 -> 404 -> 40
          +3 -> 409 locked -> 422 unreadable value                       
      375 +    -> 409 duplicate PO number. The check results come back as
          + information; submit enforces them."""                        
      376 +    with db.connect() as conn:                                
      377 +        po = lock_po(conn, po_id)                             
      378 +        permissions.check("edit", user, po)                   
      379 +        header, lines = read_po_body(body)                    
      380 +        try:                                                  
      381 +            conn.execute(                                     
      382 +                "UPDATE purchase_orders SET po_number = %s, po
          +_date = %s, vendor_name = %s,"                                
      383 +                " document_total = %s, updated_at = now() WHER
          +E id = %s",                                                   
      384 +                (header["po_number"], header["po_date"], heade
          +r["vendor_name"], header["document_total"], po_id),           
      385 +            )                                                 
      386 +        except psycopg.errors.UniqueViolation as exc:         
      387 +            if exc.diag.constraint_name != "po_number_unique":
      388 +                raise                                         
      389 +            # Only the number the user typed: never who has it
          + or what that PO contains.                                    
      390 +            raise HTTPException(status_code=409, detail=f"PO n
          +umber {header['po_number']} already exists.")                 
      391 +        conn.execute("DELETE FROM line_items WHERE po_id = %s"
          +, (po_id,))                                                   
      392 +        for line_no, line in enumerate(lines, start=1):       
      393 +            conn.execute(                                     
      394 +                "INSERT INTO line_items (po_id, line_no, sku, 
          +description, quantity, unit_price, line_total)"               
      395 +                " VALUES (%s, %s, %s, %s, %s, %s, %s)",       
      396 +                (po_id, line_no, line["sku"], line["descriptio
          +n"], line["quantity"], line["unit_price"],                    
      397 +                 line["line_total"]),                         
      398 +            )                                                 
      399 +        log.info("PO %s edited by user %s (%d lines)", po_id, 
          +user.id, len(lines))                                          
      400 +        return po_detail(conn, load_po(conn, po_id), user)    
      401 +                                                              
      402 +                                                              
      403 +# --- Status changes: submit / resubmit, approve, reject -----
          +--------------------------------------                        
      404 +                                                              
      405 +def record_transition(conn, po: dict, user: User, action: str,
          + to_status: str, remark: str | None) -> None:                 
      406 +    """Change the status and write the history entry, in the c
          +aller's transaction. The row is already                       
      407 +    locked; `AND status = ...` is a second guard, so the UPDAT
          +E can only succeed from the status we                         
      408 +    checked."""                                               
      409 +    updated = conn.execute(                                   
      410 +        "UPDATE purchase_orders SET status = %s, updated_at = 
          +now() WHERE id = %s AND status = %s",                         
      411 +        (to_status, po["id"], po["status"]),                  
      412 +    ).rowcount                                                
      413 +    if updated != 1:                                          
      414 +        raise permissions.Denied(409, "This PO was changed by 
          +someone else just now. Reload and try again.")                
      415 +    conn.execute(                                             
      416 +        "INSERT INTO po_actions (po_id, actor_id, action, from
          +_status, to_status, remark)"                                  
      417 +        " VALUES (%s, %s, %s, %s, %s, %s)",                   
      418 +        (po["id"], user.id, action, po["status"], to_status, r
          +emark),                                                       
      419 +    )                                                         
      420 +    log.info("PO %s %s by user %s (%s -> %s)", po["id"], actio
          +n, user.id, po["status"], to_status)                          
      421 +                                                              
      422 +                                                              
      423 +@router.post("/pos/{po_id}/submit")                           
      424 +def submit_po(po_id: int, user: User = Depends(current_user), 
          +body=Depends(json_body)):                                     
      425 +    """DRAFT -> SUBMITTED, or REJECTED -> SUBMITTED (logged as
          + RESUBMIT). The checks run again here, on                     
      426 +    what is stored in the database, whatever the browser showe
          +d or sent."""                                                 
      427 +    with db.connect() as conn:                                
      428 +        po = lock_po(conn, po_id)                             
      429 +        permissions.check("submit", user, po)                 
      430 +        remark = optional_text(body, "remark")                
      431 +        issues = checks.run_checks(po, load_lines(conn, po_id)
          +)                                                             
      432 +        if checks.has_errors(issues):                         
      433 +            raise IssuesError("This PO can't be submitted unti
          +l these are fixed.", issues)                                  
      434 +        action = "RESUBMIT" if po["status"] == "REJECTED" else
          + "SUBMIT"                                                     
      435 +        record_transition(conn, po, user, action, "SUBMITTED",
          + remark)                                                      
      436 +        return po_detail(conn, load_po(conn, po_id), user)    
      437 +                                                              
      438 +                                                              
      439 +@router.post("/pos/{po_id}/approve")                          
      440 +def approve_po(po_id: int, user: User = Depends(current_user),
          + body=Depends(json_body)):                                    
      441 +    with db.connect() as conn:                                
      442 +        po = lock_po(conn, po_id)  # a second approver waits h
          +ere until the first one commits                               
      443 +        permissions.check("approve", user, po)                
      444 +        remark = optional_text(body, "remark")                
      445 +        record_transition(conn, po, user, "APPROVE", "APPROVED
          +", remark)                                                    
      446 +        return po_detail(conn, load_po(conn, po_id), user)    
      447 +                                                              
      448 +                                                              
      449 +@router.post("/pos/{po_id}/reject")                           
      450 +def reject_po(po_id: int, user: User = Depends(current_user), 
          +body=Depends(json_body)):                                     
      451 +    with db.connect() as conn:                                
      452 +        po = lock_po(conn, po_id)                             
      453 +        permissions.check("reject", user, po)                 
      454 +        reason = optional_text(body, "reason")  # stripped; bl
          +ank or only spaces becomes None                               
      455 +        if reason is None:                                    
      456 +            raise IssuesError("A reason is required to reject 
          +a PO.",                                                       
      457 +                              [checks.issue("reason", "Say why
          + the PO is rejected.")])                                      
      458 +        record_transition(conn, po, user, "REJECT", "REJECTED"
          +, reason)                                                     
      459 +        return po_detail(conn, load_po(conn, po_id), user)    

⏺ Registering the IssuesError handler in main.py:

⏺ Update(app/main.py)
  ⎿  Added 6 lines
      82      return JSONResponse(status_code=exc.status_code, content={"
          error": exc.detail}, headers=exc.headers)
      83  
      84  
      85 +@app.exception_handler(pos.IssuesError)                        
      86 +async def issues_error(request: Request, exc: pos.IssuesError):
      87 +    """422 with every problem listed per field, so the form can
         + highlight each one."""                                        
      88 +    return JSONResponse(status_code=422, content={"error": exc.
         +message, "issues": exc.issues})                                
      89 +                                                               
      90 +                                                               
      91  @app.exception_handler(RequestValidationError)
      92  async def validation_error(request: Request, exc: RequestValida
          tionError):
      93      """Body FastAPI couldn't parse (bad JSON, wrong types). Fas
          tAPI's own reply echoes the input back,

  Ran 1 shell command (ctrl+o to expand)

⏺ Existing tests still pass. Now the new unit tests: parsers, checks, the full
  permission matrix, PUT body reading, and 401 on every route:

⏺ Write(tests/test_parse.py)
  ⎿  Wrote 75 lines to tests/test_parse.py
       1 """app/parse.py: money and dates read the same way from a PDF or
          the form; junk is refused."""
       2 from datetime import date
       3 from decimal import Decimal
       4 
       5 import pytest
       6 
       7 from app.parse import ParseError, decimal_text, format_inr, pars
         e_date, parse_money, parse_number
       8 
     … +67 lines (ctrl+o to expand)

⏺ Write(tests/test_checks.py)
  ⎿  Wrote 89 lines to tests/test_checks.py
       1 """app/checks.py: required fields, positive numbers, line maths,
          PO maths, and the ₹1.00 tolerance."""
       2 from datetime import date
       3 from decimal import Decimal as D
       4 
       5 from app.checks import LINES_NOT_CHECKED, has_errors, run_checks
         , totals_summary
       6 
       7 
       8 def header(**overrides):
     … +81 lines (ctrl+o to expand)

⏺ Write(tests/test_permissions.py)
  ⎿  Added 107 lines, removed 23 lines
        1 -"""app/permissions.py: the visibility and creator rules (Phase
          - 2)."""                                                       
        1 +"""app/permissions.py: the whole user x status x action matrix
          +, written out as the brief states it.                         
        2 +                                                              
        3 +The expected table below is typed by hand from the brief, not 
          +computed from the code under test.                            
        4 +"200" means allowed; otherwise the status code check() refuses
          + with.                                                        
        5 +"""                                                           
        6  import pytest
        7  
        8  from app.auth import User
        5 -from app.permissions import Denied, can_view, require_creator,
          - require_view                                                 
        9 +from app.permissions import Denied, allowed_actions, can_view,
          + check, require_creator, require_view                         
       10  
       11  CREATOR1 = User(1, "creator1", True, False)
       12  CREATOR2 = User(2, "creator2", True, False)
       13  APPROVER1 = User(3, "approver1", False, True)
       14  LEAD1 = User(4, "lead1", True, True)
       15 +USERS = {u.username: u for u in (CREATOR1, CREATOR2, APPROVER1
          +, LEAD1)}                                                     
       16  STATUSES = ["DRAFT", "SUBMITTED", "APPROVED", "REJECTED"]
       17 +ACTIONS = ["edit", "submit", "approve", "reject"]             
       18  
       19 +#   (who acts, whose PO): {status: (edit, submit, approve, rej
          +ect)}                                                         
       20 +MATRIX = {                                                    
       21 +    ("creator1", "creator1"): {   # the creator on their own P
          +O                                                             
       22 +        "DRAFT":     (200, 200, 403, 403),                    
       23 +        "SUBMITTED": (409, 409, 403, 403),                    
       24 +        "APPROVED":  (409, 409, 403, 403),                    
       25 +        "REJECTED":  (200, 200, 403, 403),                    
       26 +    },                                                        
       27 +    ("creator2", "creator1"): {   # another creator: can't see
          + it at all; never an approver                                 
       28 +        "DRAFT":     (404, 404, 403, 403),                    
       29 +        "SUBMITTED": (404, 404, 403, 403),                    
       30 +        "APPROVED":  (404, 404, 403, 403),                    
       31 +        "REJECTED":  (404, 404, 403, 403),                    
       32 +    },                                                        
       33 +    ("approver1", "creator1"): {  # an approver: no drafts, ne
          +ver edits, decides only SUBMITTED                             
       34 +        "DRAFT":     (404, 404, 404, 404),                    
       35 +        "SUBMITTED": (403, 403, 200, 200),                    
       36 +        "APPROVED":  (403, 403, 409, 409),                    
       37 +        "REJECTED":  (403, 403, 409, 409),                    
       38 +    },                                                        
       39 +    ("lead1", "creator1"): {      # creator + approver, on som
          +eone else's PO: acts as an approver                           
       40 +        "DRAFT":     (404, 404, 404, 404),                    
       41 +        "SUBMITTED": (403, 403, 200, 200),                    
       42 +        "APPROVED":  (403, 403, 409, 409),                    
       43 +        "REJECTED":  (403, 403, 409, 409),                    
       44 +    },                                                        
       45 +    ("lead1", "lead1"): {         # creator + approver, on the
          +ir OWN PO: may never decide it                                
       46 +        "DRAFT":     (200, 200, 403, 403),                    
       47 +        "SUBMITTED": (409, 409, 403, 403),                    
       48 +        "APPROVED":  (409, 409, 403, 403),                    
       49 +        "REJECTED":  (200, 200, 403, 403),                    
       50 +    },                                                        
       51 +    ("approver1", "lead1"): {     # approver1 decides lead1's 
          +PO normally                                                   
       52 +        "DRAFT":     (404, 404, 404, 404),                    
       53 +        "SUBMITTED": (403, 403, 200, 200),                    
       54 +        "APPROVED":  (403, 403, 409, 409),                    
       55 +        "REJECTED":  (403, 403, 409, 409),                    
       56 +    },                                                        
       57 +}                                                             
       58  
       14 -def po(created_by, status):                                   
       15 -    return {"created_by": created_by, "status": status}       
       59 +CASES = [                                                     
       60 +    (actor, owner, status, action, codes[ACTIONS.index(action)
          +])                                                            
       61 +    for (actor, owner), by_status in MATRIX.items()           
       62 +    for status, codes in by_status.items()                    
       63 +    for action in ACTIONS                                     
       64 +]                                                             
       65  
       66  
       18 -@pytest.mark.parametrize("status", STATUSES)                  
       19 -def test_creators_see_their_own_pos_in_every_status(status):  
       20 -    assert can_view(CREATOR1, po(1, status))                  
       21 -    assert can_view(LEAD1, po(4, status))                     
       67 +def outcome(user, po, action) -> int:                         
       68 +    try:                                                      
       69 +        check(action, user, po)                               
       70 +        return 200                                            
       71 +    except Denied as refused:                                 
       72 +        return refused.status_code                            
       73  
       74  
       75 +@pytest.mark.parametrize("actor, owner, status, action, expect
          +ed", CASES)                                                   
       76 +def test_matrix(actor, owner, status, action, expected):      
       77 +    po = {"created_by": USERS[owner].id, "status": status}    
       78 +    assert outcome(USERS[actor], po, action) == expected      
       79 +                                                              
       80 +                                                              
       81 +@pytest.mark.parametrize("actor, owner, status", [(a, o, s) fo
          +r (a, o), rows in MATRIX.items() for s in rows])              
       82 +def test_allowed_actions_match_the_matrix(actor, owner, status
          +):                                                            
       83 +    """The UI's buttons come from allowed_actions(), so they m
          +ust be exactly the 200s above."""                             
       84 +    po = {"created_by": USERS[owner].id, "status": status}    
       85 +    expected = [a for a, code in zip(ACTIONS, MATRIX[(actor, o
          +wner)][status]) if code == 200]                               
       86 +    assert allowed_actions(USERS[actor], po) == expected      
       87 +                                                              
       88 +                                                              
       89 +@pytest.mark.parametrize("user, expected", [                  
       90 +    (CREATOR1, (404, 404, 403, 403)),    # non-approver: 403 o
          +n approve/reject even for a missing PO                        
       91 +    (APPROVER1, (404, 404, 404, 404)),                        
       92 +    (LEAD1, (404, 404, 404, 404)),                            
       93 +])                                                            
       94 +def test_a_po_that_doesnt_exist(user, expected):              
       95 +    assert tuple(outcome(user, None, a) for a in ACTIONS) == e
          +xpected                                                       
       96 +                                                              
       97 +                                                              
       98 +def test_lead1_is_told_why_they_cant_approve_their_own_po():  
       99 +    with pytest.raises(Denied) as refused:                    
      100 +        check("approve", LEAD1, {"created_by": LEAD1.id, "stat
          +us": "SUBMITTED"})                                            
      101 +    assert refused.value.detail == "You can't approve a PO you
          + created."                                                    
      102 +                                                              
      103 +                                                              
      104 +def test_approved_is_final():                                 
      105 +    approved = {"created_by": CREATOR1.id, "status": "APPROVED
          +"}                                                            
      106 +    for user in USERS.values():                               
      107 +        assert allowed_actions(user, approved) == []          
      108 +                                                              
      109 +                                                              
      110 +# --- Seeing and creating (Phase 2) --------------------------
          +--------------------------------------                        
      111 +                                                              
      112  @pytest.mark.parametrize("status", STATUSES)
       25 -def test_a_creator_never_sees_another_creators_po(status):    
       26 -    assert not can_view(CREATOR2, po(1, status))              
      113 +def test_creators_see_their_own_pos_in_every_status(status):  
      114 +    assert can_view(CREATOR1, {"created_by": 1, "status": stat
          +us})                                                          
      115 +    assert not can_view(CREATOR2, {"created_by": 1, "status": 
          +status})                                                      
      116  
      117  
      118  def test_approvers_see_everyone_s_pos_except_drafts():
      119      for approver in (APPROVER1, LEAD1):
       31 -        assert not can_view(approver, po(1, "DRAFT"))         
      120 +        assert not can_view(approver, {"created_by": 1, "statu
          +s": "DRAFT"})                                                 
      121          for status in ("SUBMITTED", "APPROVED", "REJECTED"):
       33 -            assert can_view(approver, po(1, status))          
      122 +            assert can_view(approver, {"created_by": 1, "statu
          +s": status})                                                  
      123  
      124  
       36 -@pytest.mark.parametrize("user, the_po", [                    
       37 -    (CREATOR2, po(1, "DRAFT")),     # someone else's PO       
       38 -    (APPROVER1, po(1, "DRAFT")),    # a draft, even for an app
          -rover                                                         
       39 -    (CREATOR1, None),               # doesn't exist           
       40 -])                                                            
       41 -def test_require_view_is_404_for_invisible_or_missing(user, th
          -e_po):                                                        
       42 -    with pytest.raises(Denied) as refused:                    
       43 -        require_view(user, the_po)                            
       44 -    assert refused.value.status_code == 404                   
       45 -    assert refused.value.detail == "PO not found."  # same mes
          -sage either way: ids can't be probed                          
      125 +def test_require_view_gives_the_same_404_for_missing_and_invis
          +ible():                                                       
      126 +    for user, po in [(CREATOR2, {"created_by": 1, "status": "D
          +RAFT"}), (CREATOR1, None)]:                                   
      127 +        with pytest.raises(Denied) as refused:                
      128 +            require_view(user, po)                            
      129 +        assert (refused.value.status_code, refused.value.detai
          +l) == (404, "PO not found.")                                  
      130  
      131  
      132  def test_only_creators_may_upload():
     ...
      134          require_creator(APPROVER1)
      135      assert refused.value.status_code == 403
      136      for user in (CREATOR1, CREATOR2, LEAD1):
       53 -        require_creator(user)  # no exception                 
      137 +        require_creator(user)                                 

⏺ Write(tests/test_workflow_routes.py)
  ⎿  Wrote 80 lines to tests/test_workflow_routes.py
      1 """Workflow routes without a database: 401 on every protected rou
        te, and how PUT bodies are read."""
      2 from datetime import date
      3 from decimal import Decimal
      4 
      5 import pytest
      6 from fastapi.testclient import TestClient
      7 
      8 from app import db, pos
      9 from app.main import app
     … +71 lines (ctrl+o to expand)

  Ran 1 shell command (ctrl+o to expand)

⏺ 284 pass, one fails, and it's a real gap: a lone ₹ was read as blank instead
  of being refused. Fixing parse_money:

⏺ Update(app/parse.py)
  ⎿  Added 2 lines
      48      original = text.strip()
      49      text = _CURRENCY.sub("", original).removesuffix("/-").strip
          ()
      50      try:
      51 +        if not text:  # a currency sign with no amount ('₹') is
         + not the same as leaving it blank                              
      52 +            raise ParseError                                   
      53          return parse_number(text, places)
      54      except ParseError:
      55          raise ParseError(f"'{original}' is not an amount we can
           read.") from None

  Ran 1 shell command (ctrl+o to expand)

⏺ 285 pass, including all 96 permission-matrix cases. Now
  scripts/smoke_permissions.py:

⏺ Write(scripts/smoke_permissions.py)
  ⎿  Wrote 229 lines to scripts/smoke_permissions.py
       1 """Permission and workflow checks over real HTTP, against a loca
         l server or the live URL:
       2 
       3     .venv/bin/python scripts/smoke_permissions.py http://127.0.0
         .1:8000
       4     .venv/bin/python scripts/smoke_permissions.py https://<servi
         ce>.onrender.com
       5 
       6 Logs in as the four demo users (SEED_PASSWORD from the environme
         nt or .env; never printed). It creates its
     … +223 lines (ctrl+o to expand)
⏺ Moving a stray import os to the top of the script, then checking the DB is
  empty before the run, so anything there afterwards came from the smoke run:

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  {'users': 4, 'purchase_orders': 0, 'line_items': 0, 'po_actions': 0}
     bucket objects: 0
  ⎿  Updated scripts/smoke_permissions.py +1 -1
      11  Standard library only.
      12  """
      13  import json
      14 +import os                                                      
      15  import sys
      16  import threading
      17  import time
     ...
       99          print(__doc__)
      100          sys.exit(2)
      101      base = sys.argv[1]
      101 -    import os                                                 
      102      password = os.environ.get("SEED_PASSWORD", "")
      103      if not password:
      104          sys.exit("SEED_PASSWORD is not set")

  Ran 2 shell commands (ctrl+o to expand)

⏺ 70 of 70 smoke cases pass on the first run. Checking the server log for
  errors, then stopping the server:

  Ran 1 shell command (ctrl+o to expand)

⏺ Stop Task
  ⎿  APP_ENV=development .venv/bin/uvicorn app.main:app --port 8000 >
     /tmp/claude_p3_server.log 2>&1 · stopped

⏺ The log has no errors, tracebacks or 500s. Resetting the DB and bucket back to
  the four users. First I check that every PO in the DB came from this smoke
  run:

  Ran 1 shell command (ctrl+o to expand)

⏺ The DB is back to the four users and the bucket is empty. Updating the plan,
  then the per-file pytest table:

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  ok
     file                             passed failed
     tests/test_auth.py                   22      0
     … +8 lines (ctrl+o to expand)
  ⎿  Updated docs/PLAN.md +8 -4
      192    checked in our code, in this order. Otherwise FastAPI's body
            validation could answer 422 before our
      193    401/403/404.
      194  - **Error bodies:** `{"error": "..."}`, plus `"issues": [...]`
            for failed checks and `"error_id"` on 500s.
      195 +- **JSON bodies are read by a dependency declared after `curre
          +nt_user`.** It never refuses anything itself:                 
      196 +  broken JSON is refused (422) by the route after its permissi
          +on checks, so it can't hide a 401/404/403/409.                
      197 +- **PUT values must be JSON strings or null.** Money and dates
          + go through `app/parse.py`, so a float never                  
      198 +  enters. A missing key means blank, `lines` replaces every li
          +ne item, and an all-blank line is dropped.                    
      199  
      200  | Endpoint | Who | OK | Failures |
      201  |---|---|---|---|
     ...
      206  | `GET /api/pos?status=` | logged in | 200, visible POs only |
            401 · 422 bad status |
      207  | `POST /api/pos` (multipart `file`) | is_creator | 201 DRAFT 
           + checks + extraction note | see upload precedence |
      208  | `GET /api/pos/{id}` | visible | 200 PO + lines + checks + hi
           story + `allowed_actions` | 401 · 404 |
      205 -| `PUT /api/pos/{id}` (full header + lines) | owner | 200 PO +
          - checks | 401 · 404 · 403 not owner · 409 locked (SUBMITTED/AP
          -PROVED) · 409 PO number exists · 422 unparseable value |      
      209 +| `PUT /api/pos/{id}` (full header + lines) | owner | 200 PO +
          + checks (as information) | 401 · 404 · 403 not owner · 409 loc
          +ked (SUBMITTED/APPROVED) · 422 unparseable value (every bad fi
          +eld named) · 409 PO number exists (found by the UPDATE, so aft
          +er the values are read) |                                     
      210  | `POST /api/pos/{id}/submit` `{remark?}` | owner | 200 SUBMIT
           TED (logs SUBMIT or RESUBMIT) | 401 · 404 · 403 not owner · 40
           9 not DRAFT/REJECTED · 422 failing checks + `issues` |
      211  | `POST /api/pos/{id}/approve` `{remark?}` | approver, not the
            creator | 200 APPROVED | 401 · 403 not approver · 404 · 403 o
           wn PO · 409 not SUBMITTED |
      212  | `POST /api/pos/{id}/reject` `{reason}` | approver, not the c
           reator | 200 REJECTED | as approve, then 422 empty / whitespac
           e reason |
     ...
      277  - **`scripts/smoke_permissions.py BASE_URL`**:
      278    - Stdlib only (`urllib`, `http.cookiejar`, `concurrent.futur
           es`). Logs in as the four users with
      279      `SEED_PASSWORD`.
      276 -  - Creates its own POs by uploading `samples/sample_4_garbled
          -.pdf`, which is unreadable so the PO number is                
      277 -    blank and never collides. Then it PUTs valid data with num
          -bers like `SMOKE-<timestamp>-<n>`, so it can                  
      278 -    run again against live.                                   
      280 +  - Creates its own POs by uploading `SAMPLE`, then PUTs valid
          + data with numbers like `SMOKE-<run>-<n>`, so                 
      281 +    it can run again against live. `SAMPLE` is sample_1 for no
          +w. **Phase 4 must switch it to sample_4**:                    
      282 +    that file is unreadable, so it never gets a PO number, whi
          +le sample_1 will get PO-2026-001 and collide.                 
      283    - Asserts the exact status code for every worked case in sec
           tion 3.
      284    - Fires two approves (approver1, lead1) at one SUBMITTED PO 
           at the same moment and expects exactly one
      285      200 and one 409.

  Ran 1 shell command (ctrl+o to expand)

⏺ Phase 3 is committed as 7aa28d2. All 285 pytest tests and all 70 real-HTTP
  smoke cases against 127.0.0.1 pass, with no errors, tracebacks or 500s in the
  server log. The DB is back to the four users with empty tables, and the bucket
  is empty; I checked that all 6 POs came from the smoke run before resetting.

  pytest

  ┌─────────────────────────────────────────────────────────────┬───────────┐
  │                            File                             │  Passed   │
  ├─────────────────────────────────────────────────────────────┼───────────┤
  │ test_permissions.py (96-case user × status × action matrix, │ 132       │
  │  typed from the brief, plus allowed_actions)                │           │
  ├─────────────────────────────────────────────────────────────┼───────────┤
  │ test_parse.py (all money/date formats, junk refused,        │ 55        │
  │ 31-02-2026 refused)                                         │           │
  ├─────────────────────────────────────────────────────────────┼───────────┤
  │ test_workflow_routes.py (401 on every route with any body;  │ 36        │
  │ how PUT bodies are read)                                    │           │
  ├─────────────────────────────────────────────────────────────┼───────────┤
  │ test_auth.py                                                │ 22        │
  ├─────────────────────────────────────────────────────────────┼───────────┤
  │ test_upload.py                                              │ 15        │
  ├─────────────────────────────────────────────────────────────┼───────────┤
  │ test_checks.py (₹1.00 off passes, ₹1.01 fails, for line and │ 11        │
  │  PO maths)                                                  │           │
  ├─────────────────────────────────────────────────────────────┼───────────┤
  │ test_init_db.py                                             │ 9         │
  ├─────────────────────────────────────────────────────────────┼───────────┤
  │ test_phase0.py                                              │ 5         │
  ├─────────────────────────────────────────────────────────────┼───────────┤
  │ Total                                                       │ 285, 0    │
  │                                                             │ failed    │
  └─────────────────────────────────────────────────────────────┴───────────┘

  smoke_permissions.py: the cases you required, out of 70

  ┌──────────────────────┬─────────────────────────────┬───────────────────┐
  │         Case         │          Expected           │      Actual       │
  ├──────────────────────┼─────────────────────────────┼───────────────────┤
  │ No cookie on all 9   │ 401                         │ 401 ×9            │
  │ protected routes     │                             │                   │
  ├──────────────────────┼─────────────────────────────┼───────────────────┤
  │ creator2 GET / PUT / │                             │                   │
  │  submit on           │ 404                         │ 404 / 404 / 404   │
  │ creator1's PO        │                             │                   │
  ├──────────────────────┼─────────────────────────────┼───────────────────┤
  │ creator1 approves    │ 403                         │ 403               │
  │ own PO               │                             │                   │
  ├──────────────────────┼─────────────────────────────┼───────────────────┤
  │ creator2 approves    │                             │                   │
  │ creator1's SUBMITTED │ 403                         │ 403               │
  │  PO                  │                             │                   │
  ├──────────────────────┼─────────────────────────────┼───────────────────┤
  │ lead1 approves own   │ 403                         │ 403               │
  │ PO                   │                             │                   │
  ├──────────────────────┼─────────────────────────────┼───────────────────┤
  │ approver1 approves a │ 404                         │ 404               │
  │  DRAFT               │                             │                   │
  ├──────────────────────┼─────────────────────────────┼───────────────────┤
  │ Approve, then        │ 200, then 409               │ 200, then 409     │
  │ approve again        │                             │                   │
  ├──────────────────────┼─────────────────────────────┼───────────────────┤
  │ approver1 and lead1  │                             │ [200, 409], one   │
  │ approve at the same  │ one 200, one 409            │ APPROVE in        │
  │ moment               │                             │ history           │
  ├──────────────────────┼─────────────────────────────┼───────────────────┤
  │ Reject with '   '    │ 422                         │ 422               │
  ├──────────────────────┼─────────────────────────────┼───────────────────┤
  │ Reject → edit →      │ 200 each                    │ 200 each          │
  │ resubmit → approve   │                             │                   │
  ├──────────────────────┼─────────────────────────────┼───────────────────┤
  │                      │ CREATE SUBMIT REJECT        │                   │
  │ History afterwards   │ RESUBMIT APPROVE, by        │ same; reject      │
  │                      │ creator1 creator1 approver1 │ reason kept       │
  │                      │  creator1 approver1         │                   │
  ├──────────────────────┼─────────────────────────────┼───────────────────┤
  │ PUT on SUBMITTED /   │ 409 / 409                   │ 409 / 409         │
  │ APPROVED             │                             │                   │
  ├──────────────────────┼─────────────────────────────┼───────────────────┤
  │ approver1 PUT        │ 403                         │ 403               │
  ├──────────────────────┼─────────────────────────────┼───────────────────┤
  │ Submit with failing  │ 422, issue on               │ 422,              │
  │ PO maths             │ document_total              │ document_total    │
  ├──────────────────────┼─────────────────────────────┼───────────────────┤
  │ Submit with no lines │ 200 + "Line items not       │ 200 + warning     │
  │                      │ checked"                    │                   │
  ├──────────────────────┼─────────────────────────────┼───────────────────┤
  │ Duplicate PO number  │                             │                   │
  │ from creator2, exact │ 409 "PO number X already    │ same, no username │
  │  and lower-case with │ exists."                    │  or contents      │
  │  spaces              │                             │                   │
  └──────────────────────┴─────────────────────────────┴───────────────────┘

  The other cases include:
  - Broken JSON on someone else's PO still gets 404, and on a SUBMITTED PO still
    gets 409.
  - An unreadable date and total give 422, naming both fields.
  - For a PO that doesn't exist, approver1 gets 404 and creator1 gets 403.

  Notes
  - A real bug the tests caught: a lone ₹ was read as a blank value instead of
    being refused. It's fixed.
  - One precedence detail: on PUT, unreadable values (422) are reported before a
    duplicate PO number (409). The duplicate is only found when the UPDATE
    runs, which needs all the values to be readable first. It's written down in
    PLAN.md.
  - Phase 4 must switch the smoke script to sample_4. Once uploads read the PDF,
    sample_1 will get PO-2026-001 and collide on a second run. It's a one-line
    change, marked in the script and in PLAN.md.
  - The smoke run takes about 2 minutes locally because every request goes to
    Tokyo.

❯ Reviewed and pushed Phase 3. I re-ran pytest myself (285 pass) and read       
  permissions.py against the brief's rules; it matches. I also checked that a   
  PUT with quantity -5 gets a 422 before it reaches the DB CHECK rather than a  
  500. Good.                                                                    
                                                                                
  Phase 4 (PDF reading), step 1: look at the data before writing any parser.    
  Write scripts/inspect_pdf.py: it prints pdfplumber's extract_text() for a     
  given file, and with --words the words and their x positions. Run it on all   
  four samples and show me the raw output (sample_4's first ~10 lines is        
  enough). For sample_1, also show the words with x positions for the MC-027    
  row and the line under it.                                                    
                                                                                
  Don't write the parser yet. I want to see what ₹, 'INR', the wrapped MC-027   
  description, the 'SIGNED COPY' stamp and sample_4's garbled layer actually    
  look like in the text layer, and decide the approach from that.               

⏺ Re-reading both files first, as the phase start requires:

  Ran 1 shell command (ctrl+o to expand)

⏺ Re-read. Now the inspection script:

⏺ Write(scripts/inspect_pdf.py)
  ⎿  Wrote 62 lines to scripts/inspect_pdf.py
       1 """Show what pdfplumber sees in a PDF's text layer, so the parse
         r is designed from real data.
       2 
       3     .venv/bin/python scripts/inspect_pdf.py samples/sample_1_dig
         ital.pdf           # extract_text()
       4     .venv/bin/python scripts/inspect_pdf.py samples/sample_1_dig
         ital.pdf --words   # words with x positions
       5 
       6 --words prints one row per text line: the line's top (y, in PDF 
         points from the top of the page) and each
     … +56 lines (ctrl+o to expand)

  Ran 2 shell commands (ctrl+o to expand)

⏺ Update(scripts/inspect_pdf.py)
  ⎿  Added 3 lines
      37          print(f"   ... and {len(unusual) - 12} more distinct no
          n-ASCII characters")
      38      for font, count in Counter(c["fontname"] for c in chars).mo
          st_common():
      39          print(f"   font {font} x{count}")
      40 +    for image in page.images:  # a page-sized picture usually m
         +eans a scan (or a page drawn as an image)                      
      41 +        covered = (image["x1"] - image["x0"]) * (image["bottom"
         +] - image["top"]) / (page.width * page.height)                 
      42 +        print(f"   image {image['srcsize'][0]}x{image['srcsize'
         +][1]} px covering {covered:.0%} of the page")                  
      43  
      44  
      45  def main() -> None:

  Ran 1 shell command (ctrl+o to expand)

⏺ Two more views settle the remaining questions: the header lines (two columns
  that extract_text() merges), sample 2's INR rows, and where sample 3's "SIGNED
  COPY" sits:

  Ran 1 shell command (ctrl+o to expand)

⏺ Before summarising sample 3 as "sample 1 plus a few lines", I'm diffing their
  text layers to confirm that's true:

  Ran 1 shell command (ctrl+o to expand)

⏺ scripts/inspect_pdf.py is written and committed as 58b88f4. I haven't written
  a parser. Raw output and what it means are below.

  sample_1, extract_text()
  PEP BRANDS PVT. LTD.
  4th Floor, Andheri East, Mumbai 400069 | GSTIN 27AAKCP1234F1Z5
  PURCHASE ORDER
  PO Number : PO-2026-001 PO Date : 15-11-2026
  Vendor : ABC Industries Delivery : Bhiwandi Warehouse
  Plot 14, Industrial Area, Payment : 45 days
  Bhosari, Pune 411026
  SKU Description Qty Unit Price Amount
  MC-001 Body Wash 200ml 500 ₹120.00 ₹60,000.00
  MC-014 Coffee Face Scrub 100g 300 ₹95.00 ₹28,500.00
  HY-203 Sunscreen SPF50 50ml 200 ₹180.00 ₹36,000.00
  MC-027 Coffee Body Scrub with Arabica Extract 150 ₹210.00 ₹31,500.00
  and Walnut Shell 250g
  HY-118 Vitamin C Face Serum 30ml 400 ₹245.50 ₹98,200.00
  PO TOTAL : ₹2,54,200.00
  Terms: Prices are inclusive of freight. Quote PO number on all invoices.
  Authorised Signatory: ______________________
     700 chars, 689 ASCII; non-ASCII: '₹' U+20B9 INDIAN RUPEE SIGN x11; fonts 
  SegoeUI, SegoeUI-Bold; no images

  sample_1, --words (x0–x1 in points)
  top=210.0 | SKU@50-68  Description@112-163  Qty@352-368  Unit@404-423  
  Price@426-448  Amount@509-545
  top=294.0 | MC-027@50-84  Coffee@112-139 ... Extract@246-275  150@353-368  
  ₹210.00@415-448  ₹31,500.00@500-545
  top=308.0 | and@112-128  Walnut@130-160  Shell@163-183  250g@186-207
  top=328.0 | HY-118@50-81  Vitamin@112-144 ... 30ml@206-227  400@353-368  
  ₹245.50@415-448  ₹98,200.00@500-545

  sample_2 (differences from sample 1's layout)
  P.O. # : PO-2026-003 PO Date : 20.11.2026
  Vendor : XYZ Cosmetics LLP Delivery : Bhiwandi Warehouse
  MC-001 Body Wash 200ml 500 INR 120.00 INR 60,000.00        words: INR@402-418 
  120.00@420-448
  MC-014 Coffee Face Scrub 100g 300 INR 95.00 INR 28,500.00
  HY-203 Sunscreen SPF50 50ml 200 INR 180.00 INR 36,000.00
  PO TOTAL : INR 1,42,500.00
     578 chars, all ASCII; no images

  sample_3: diff against sample 1 shows only two changes:
  < PO Number : PO-2026-001 PO Date : 15-11-2026
  > PO Number : PO-2026-001 PO Date : 15 Nov 2026
  > SIGNED COPY          (a line of its own after "Terms:", at x=449–521; the 
  signature squiggle is a drawing, not text)

  sample_4, first 10 lines (that's the entire text layer)
  ×¸÷ ¿«°×¦¶ U«¿¦®¸÷¿°§¯ ×C±¿§¨°¤¤¦ ¶÷¯°·¨¨¸ «¬¬Y¶
  ·A÷¤¶T¨© ¯±¶§® ´¸÷ ÷¶©®®«×¶T¦¦ ¯¶»«C »§¬§ ¸¦´©©K¿©¤´
  ¦§°§×¦X© ±»NA÷ ¶¤§¨ N¶W¸×¿§®
  D»¤ ©¬±¸ ®¯·¬ M±©¦ ¯¨¯N¿±¸¦¦¯° ÷©¬ ¯©¨× ´V»¤×«
  ...
     374 chars, only 83 ASCII (22%); mostly Latin-1 symbols U+00A4–U+00BF (¿ ¶ ±
  ¦ ¨ « © § ¯ ¤ ÷ ¬)
     one font (SegoeUI); image 1653x2338 px covering 100% of the page

  What this tells us
  1. ₹ is a real U+20B9 character, stuck to the number in one word (₹60,000.00).
     parse_money already handles it.
  2. INR is a separate word followed by a space (INR 120.00). A money token has
     to be read as an optional prefix plus a number, not split on spaces.
  3. extract_text() merges the two header columns onto one line: PO Number : … 
     PO Date : … and Vendor : ABC Industries Delivery : Bhiwandi Warehouse. A
     label's value has to stop at the next Word : label, or the vendor would
     come out as "ABC Industries Delivery".
  4. The wrapped description is easy to spot. and Walnut Shell 250g starts in
     the description column (x=112), has no SKU at x≈50 and no money amounts.
     250g isn't money, because amounts always have .dd.
  5. "SIGNED COPY" needs no handling. It comes after the PO TOTAL line, so
     stopping the line-item scan at TOTAL skips it. Sample 3 is caught as a
     duplicate by its PO number alone.
  6. Sample 4 is a picture of a page with a garbage text layer laid over it, not
     a sparse PDF. 374 characters is enough text that a "how much text?" test
     would pass it. A "does it make sense?" test fails it heavily: 22% ASCII
     against 98–100% for samples 1–3, and none of the words PO, Date or Total.
  7. The columns have clean right edges: qty ends at x=368, unit price at 448,
     amount at 545. That's useful only as a fallback.

  Recommended approach (your call): regexes over extract_text() lines, with no x
  positions.
  - Readability gate first. At least 50 non-space characters, at least 80% of
    them ASCII letters, digits, common punctuation or ₹, and at least two of the
    anchor words (PO/Order, Date, Total). Otherwise the PDF is manual with an
    empty form.
  - Header. Label regexes (PO Number|P.O. #|Order No.|Purchase Order No., PO 
    Date|Order Date, Vendor|Supplier, PO TOTAL|Grand Total). Each value runs to
    the next Word : label or the end of the line.
  - Line items. A row is SKU, then description, then a qty that is digits and
    commas only, then two money tokens at the end of the line. A line with no
    SKU and no money that comes before the TOTAL line is a continuation, added
    to the previous description. Stop at the TOTAL line.
  - Then every value goes through the existing parse_money / parse_date and
    checks.

  Line regexes are enough for these samples and easy to explain. I'd keep x
  positions as the documented next step for PDFs where extract_text() orders
  columns differently.

❯ Good analysis. Header-column merging and sample_4 having 374 characters of    
  noise are exactly the traps that matter. Approach approved: regexes over      
  extract_text() lines, x positions as a documented next step. Corrections:     
                                                                                
  1. Don't assume money always has '.dd'. The brief lists 'Rs. 124500' and      
  '124,500' as valid amounts, and other suppliers' templates will drop          
  decimals. Read each row from the right: the last three numeric tokens (each   
  with an optional ₹ / Rs. / INR prefix, which may be stuck to the number or    
  space-separated) are amount, unit price and qty, in that order. Everything    
  between the SKU and those three is the description, so '250g', 'SPF50' and    
  'Pack of 6' stay in the description. A line before the TOTAL line with no SKU 
  and fewer than three numeric tokens is a continuation of the previous         
  description.                                                                  
  2. Readability gate as you proposed, plus one more signal: if the page is     
  covered by an image and the text fails the sense test, the message says it    
  looks like a scanned page. The user-facing message stays simple either way:   
  "We couldn't read this PDF automatically. Please type the details in." Keep   
  all thresholds in one place, with a comment on why each value was chosen.     
  3. Labels:                                                                    
     - PO number: 'PO Number', 'P.O. #', 'PO No.', 'Order No.', 'Purchase Order 
  No.'                                                                          
     - Date: 'PO Date', 'Order Date', 'Date'                                    
     - Vendor: 'Vendor', 'Supplier' (first line only, stopping at the next      
  'Word :' label)                                                               
     - Total: 'PO TOTAL', 'Grand Total', 'Total Amount', 'Total' (never 'Sub    
  Total')                                                                       
       A field we can't find stays blank and gets flagged. Never guess.         
  4. Put it in app/extract.py with no FastAPI or DB imports. Its output is the  
  brief's shape: po_number, po_date (ISO), vendor_name, line_items[],           
  document_total, calculated_total, totals_match, extraction_method. All of it  
  then goes through the existing parse.py and checks.py; the extractor doesn't  
  decide anything is valid.                                                     
                                                                                
  Expected results. I checked these against the PDFs; make them tests. sample_1 
  is NOT the brief's 3-line example.                                            
  - sample_1: PO-2026-001 | 2026-11-15 | ABC Industries | total 254200.00 |     
  matches                                                                       
      MC-001 | Body Wash 200ml | 500 | 120.00 | 60000.00                        
      MC-014 | Coffee Face Scrub 100g | 300 | 95.00 | 28500.00                  
      HY-203 | Sunscreen SPF50 50ml | 200 | 180.00 | 36000.00                   
      MC-027 | Coffee Body Scrub with Arabica Extract and Walnut Shell 250g |   
  150 | 210.00 | 31500.00                                                       
      HY-118 | Vitamin C Face Serum 30ml | 400 | 245.50 | 98200.00              
  - sample_2: PO-2026-003 | 2026-11-20 | XYZ Cosmetics LLP | first 3 lines of   
  sample_1 | printed 142500.00 vs calculated 124500.00 → PO maths fails on      
  document_total                                                                
  - sample_3: same as sample_1, with the date read from '15 Nov 2026'.          
  Uploading it after sample_1 → 409, and nothing is left in the bucket or the   
  DB.                                                                           
  - sample_4: manual, every field empty, the PDF still stored.                  
                                                                                
  5. POs we make ourselves (the brief asks for this). fpdf2 is approved as a    
  dev-only dependency for test fixtures. Generate 3–4 PDFs into                 
  tests/fixtures/, with a script that can regenerate them, covering what the    
  brief lists as messiness:                                                     
     - 'Order No.' and 'Purchase Order No.' labels                              
     - dates '15/11/2026' and '05.11.2026' (the second must come out as 5 Nov,  
  not 11 May)                                                                   
     - 'Rs. 124500' and '124,500' amounts without decimals                      
     - a 'Total Amount' footer                                                  
     - a description that wraps onto two lines                                  
     - one line-maths error                                                     
     - one PDF with no line items, which must show 'Line items not checked'     
       Each one gets its expected values in a test.                             
  6. Wire extraction into POST /api/pos: extract, create the DRAFT with the     
  extracted values and extraction_method, and return the PO with its check      
  results plus a short extraction note for the UI. A duplicate PO number → 409  
  "PO number X already exists." with nothing stored. Switch the smoke script to 
  sample_4 as you noted, and re-run it.                                         
                                                                                
  Show me the extracted JSON for samples 1–3 and the fixtures, the pytest       
  summary, and the smoke result. Reset the DB and bucket afterwards, then       
  commit.                                                                       

⏺ Approved approach noted, with your corrections. Installing fpdf2 as a dev-only
  dependency first, and checking its API before writing the fixture generator:

  Ran 1 shell command (ctrl+o to expand)

⏺ fpdf2 2.9.0 is installed. Now app/extract.py:

⏺ Write(app/extract.py)
  ⎿  Wrote 299 lines to app/extract.py
       1 """Reading a PO from a PDF's text layer. No web or database code
         : bytes in, findings out.
       2 
       3 It never decides that a PO is valid. Every value goes through ap
         p/parse.py here and app/checks.py
       4 afterwards, exactly like something a user types.
       5 
       6 Two steps:
       7 1. Is the text layer real text? Scans and garbled layers are "ma
         nual": every field is left empty for the
     … +292 lines (ctrl+o to expand)

⏺ A quick look at what it extracts from the four samples, before writing tests:

  Ran 1 shell command (ctrl+o to expand)

⏺ Update(app/extract.py)
  ⎿  Added 3 lines, removed 1 line
       95                r"|[0-9]{1,2}[ -][A-Za-z]{3,9}[ -][0-9]{4})")   
              # 15 Nov 2026, 15-Nov-2026
       96  PO_DATE = re.compile(
       97      r"(?:\bPO\s+Date\b|\bOrder\s+Date\b"
       98 -    r"|(?<![A-Za-z] )\bDate\b)"          # a bare "Date", but 
          -not "Delivery Date" or "Invoice Date"                         
       98 +    # A bare "Date", but not one of the other dates a PO carri
          +es. (Listing them, rather than refusing any                   
       99 +    # word before "Date", matters because merged columns put t
          +he left column's text right before it.)                       
      100 +    r"|(?<!Delivery )(?<!Invoice )(?<!Due )(?<!Dispatch )(?<!E
          +xpiry )\bDate\b)"                                             
      101      r"\s*[:\-]?\s*" + DATE_VALUE, _I)
      102  
      103  # The value runs to the next "Word :" label (the right-hand co
           lumn) or the end of the line.
⏺ Write(scripts/make_fixtures.py)
  ⎿  Wrote 148 lines to scripts/make_fixtures.py
       1 """Generate our own test POs into tests/fixtures/. The brief ask
         s us to test with POs we make ourselves.
       2 
       3     .venv/bin/python scripts/make_fixtures.py
       4 
       5 Each PDF covers some of the brief's "messiness"; tests/test_extr
         act.py holds the expected values.
       6 fpdf2 is a dev-only dependency. Its built-in fonts are Latin-1 o
         nly, so these use "Rs." rather than ₹
       7 (samples 1 to 3 cover ₹). The creation date is fixed so the file
     … +142 lines (~6 KB) (ctrl+o to expand)

⏺ Bash(.venv/bin/python scripts/make_fixtures.py && for f in
      tests/fixtures/*.pdf; do .venv/bin/python scripts/inspect_pdf.py "$f" |
      sed -n '/^-- page/,/^-- summary/p'…)
  ⎿  wrote tests/fixtures/fixture_1_order_no.pdf
     wrote tests/fixtures/fixture_2_purchase_order_no.pdf
     wrote tests/fixtures/fixture_3_no_lines.pdf
     … +42 lines (ctrl+o to expand)
  ⎿  Created tests/fixtures/fixture_3_no_lines.pdf +85
       1 +%PDF-1.3                                                       
       2 +%���                                                           
       3 +1 0 obj                                                        
       4 +<<                                                             
       5 +/Count 1                                                       
       6 +/Kids [3 0 R]                                                  
       7 +/MediaBox [0 0 595.28 841.89]                                  
       8 +/Type /Pages                                                   
       9 +>>                                                             
      10 +endobj                                                         
      11 +2 0 obj                                                        
      12 +<<                                                             
      13 +/OpenAction [3 0 R /FitH null]                                 
      14 +/PageLayout /OneColumn                                         
      15 +/Pages 1 0 R                                                   
      16 +/Type /Catalog                                                 
      17 +>>                                                             
      18 +endobj                                                         
      19 +3 0 obj                                                        
      20 +<<                                                             
      21 +/Contents 4 0 R                                                
      22 +/Parent 1 0 R                                                  
      23 +/Resources 7 0 R                                               
      24 +/Type /Page                                                    
      25 +>>                                                             
      26 +endobj                                                         
      27 +4 0 obj                                                        
      28 +<<                                                             
      29 +/Filter /FlateDecode                                           
      30 +/Length 335                                                    
      31 +>>                                                             
      32 +stream                                                         
      33 +x����n�0��}�9�;���J���V�2�ܟXrL)o�@                             
      34 +�C}����7�kOw�p���$�`��B)�qv(��"��r�'q�I:^LW�#yN��U�e:��d�'�`��[
         +� "?��X��eߣ^�\��D@�îa*�j��k]���  e��EU���|bu�qH��Vn�ks��!��D�T#
         +=!���*%��SK��eY����@Ѥ����5���v�[�ԅ�����w��sL�5di�ʡ���Z0�w�\,��]
         +�/��^@��B3��'F��a;vG���Qz���'yȈ[�x�6���zլC:c�#��8g�/5���       
      35 +endstream                                                      
      36 +endobj                                                         
      37 +5 0 obj                                                        
      38 +<<                                                             
      39 +/BaseFont /Helvetica-Bold                                      
      40 +/Encoding /WinAnsiEncoding                                     
     … +45 lines (ctrl+o to expand)
  ⎿  … +3 files changed
     tests/fixtures/fixture_1_order_no.pdf
     tests/fixtures/fixture_2_purchase_order_no.pdf
     tests/fixtures/fixture_4_serial_column.pdf

⏺ The fixtures' text layers look as designed, and regenerating them is
  byte-identical. Extracting them, with each one's check results:

  Ran 1 shell command (ctrl+o to expand)

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  ok
     27:# sample_4 is unreadable, so it always uploads as a blank manual DR
     AFT and never collides on a PO number.
     28:SAMPLE = ROOT / "samples" / "sample_4_garbled.pdf"
  ⎿  Updated app/pos.py +76 -24
      14  from starlette.datastructures import UploadFile
      15  from starlette.formparsers import MultiPartException, MultiPart
          Parser
      16  
      17 -from app import checks, db, permissions, storage               
      17 +from app import checks, db, extract, permissions, storage      
      18  from app.auth import User, current_user
      19  from app.parse import ParseError, decimal_text, parse_date, par
          se_money, parse_number
      20  
     ...
      295      if not data.startswith(b"%PDF-"):  # every PDF starts with
            these bytes, whatever its name says
      296          raise HTTPException(status_code=415, detail=NOT_A_PDF)
      297  
      298 -    return await run_in_threadpool(create_draft, user, filenam
          -e, data)                                                      
      298 +    try:                                                      
      299 +        extraction = await run_in_threadpool(extract.extract_p
          +o, data)  # CPU work: keep it off the event loop              
      300 +    except extract.UnreadablePDF as exc:                      
      301 +        log.info("Upload refused, can't open as a PDF: %s", ex
          +c)                                                            
      302 +        raise HTTPException(status_code=422, detail="This file
          + couldn't be opened as a PDF. "                               
      303 +                                                    "It may be
          + damaged or password-protected.")                             
      304 +    return await run_in_threadpool(create_draft, user, filenam
          +e, data, extraction)                                          
      305 +                                                              
      306 +                                                              
      307 +def fit_for_database(found: dict) -> tuple[dict, list[dict]]: 
      308 +    """Extracted values the database would refuse become blank
          +s, which the checks then flag: the same                       
      309 +    limits PUT enforces with a 422 (positive quantity and pric
          +e, sizes that fit the columns)."""                            
      310 +    def number(value, key: str, positive: bool = False):      
      311 +        if value is None or value >= LIMITS[key] or (positive 
          +and value <= 0):                                              
      312 +            return None                                       
      313 +        return value                                          
      314 +                                                              
      315 +    def text(value, key: str):                                
      316 +        return value if value and len(value) <= TEXT_LIMITS[ke
          +y] else None                                                  
      317 +                                                              
      318 +    header = {                                                
      319 +        "po_number": text(found["po_number"], "po_number"),   
      320 +        "po_date": found["po_date"],                          
      321 +        "vendor_name": text(found["vendor_name"], "vendor_name
          +"),                                                           
      322 +        "document_total": number(found["document_total"], "doc
          +ument_total"),                                                
      323 +    }                                                         
      324 +    lines = [{                                                
      325 +        "sku": text(line["sku"], "sku"),                      
     … +94 lines (ctrl+o to expand)
  ⎿  Updated scripts/smoke_permissions.py +2 -3
      24  from smoke_auth import Browser  # same folder; also loads .env
      25  
      26  ROOT = Path(__file__).resolve().parent.parent
      27 -# Phase 4 note: once uploads read the PDF, sample_1 gets PO-202
         -6-001 and a second run would hit 409.                          
      28 -# Switch this to sample_4_garbled.pdf (unreadable, so it never 
         -gets a PO number).                                             
      29 -SAMPLE = ROOT / "samples" / "sample_1_digital.pdf"             
      27 +# sample_4 is unreadable, so it always uploads as a blank manua
         +l DRAFT and never collides on a PO number.                     
      28 +SAMPLE = ROOT / "samples" / "sample_4_garbled.pdf"             
      29  RUN = time.strftime("%m%d%H%M%S")
      30  NO_SUCH_PO = 999_999_999
      31  

⏺ Write(tests/test_extract.py)
  ⎿  Wrote 260 lines to tests/test_extract.py
       1 """app/extract.py on the four samples, our own fixtures (tests/f
         ixtures/, made by scripts/make_fixtures.py),
       2 and the label and row rules one by one on plain text."""
       3 from datetime import date
       4 from decimal import Decimal
       5 from pathlib import Path
       6 
       7 import pytest
       8 
       9 from app import checks, extract
     … +251 lines (ctrl+o to expand)

  Ran 1 shell command (ctrl+o to expand)

⏺ Update(tests/test_extract.py)
  ⎿  Added 1 line, removed 1 line
      196      (["Sub Total : 1,00,000"], None),          # never Sub Tot
           al
      197      (["Subtotal : 1,00,000"], None),
      198      (["Sub-Total : 1,00,000"], None),
      199 -    (["Total Qty : 1,200 units"], Decimal("1200.00")),   # a b
          -are 'Total' with a number: see the README                     
      199 +    (["Total Qty : 1,200 units"], None),       # the amount mu
          +st follow the label directly                                  
      200  ])
      201  def test_total_labels(lines, total):
      202      assert extract.find_total(lines) == total

⏺ Bash(cat >> tests/test_upload.py <<'EOF'…)
  ⎿  # Local development and tests. FastAPI's TestClient uses httpx, which
     supabase already installs.
     -r requirements.txt
     … +5 lines (ctrl+o to expand)
  ⎿  Updated requirements-dev.txt +1
      1  # Local development and tests. FastAPI's TestClient uses httpx, 
         which supabase already installs.
      2  -r requirements.txt
      3  pytest==9.2.0
      4 +fpdf2==2.9.0              # makes our own test POs (scripts/make
        +_fixtures.py); tests only                                       
  ⎿  Updated tests/test_upload.py +6
      87  ])
      88  def test_filename_keeps_only_the_name(raw, clean):
      89      assert pos.clean_filename(raw) == clean
      90 +                                                               
      91 +                                                               
      92 +def test_a_file_that_starts_like_a_pdf_but_isnt_one_is_422(clie
         +nt, users):                                                    
      93 +    login(client, "creator1")                                  
      94 +    r = upload(client, b"%PDF-1.4\nthis is not really a PDF")  
      95 +    assert r.status_code == 422 and "couldn't be opened as a PD
         +F" in r.json()["error"]                                        

⏺ 351 tests pass, and fpdf2 is pinned in requirements-dev.txt only, so Render
  never installs it. Now real HTTP. The DB is empty from the Phase 3 reset;
  confirming, then starting the server:

  Ran 4 shell commands (ctrl+o to expand)

⏺ The smoke script crashed. That exit: 0 was grep's exit code, not the script's.
  Looking at the actual output:

  Read 1 file (ctrl+o to expand)

⏺ Update(scripts/smoke_permissions.py)
  ⎿  Added 7 lines, removed 1 line
      46          with browser.opener.open(request, timeout=120) as respo
          nse:
      47              status, raw = response.status, response.read()
      48      except urllib.error.HTTPError as error:
      49 -        status, raw = error.code, error.read()                 
      49 +        status = error.code                                    
      50 +        try:                                                   
      51 +            raw = error.read()                                 
      52 +        except ConnectionError:                                
      53 +            # The server refused before reading our upload (e.g
         +. 401) and closed the connection. The status                   
      54 +            # line already arrived; only the rest of the reply 
         +was cut off.                                                   
      55 +            raw = b""                                          
      56      try:
      57          return status, json.loads(raw) if raw else None
      58      except ValueError:

  Ran 1 shell command (ctrl+o to expand)

⏺ 70 of 70 pass, with exit code 0. Running the script a second time on the same
  DB, since being re-runnable was the reason for switching to sample_4:

  Ran 1 shell command (ctrl+o to expand)

⏺ Stop Task
  ⎿  APP_ENV=development .venv/bin/uvicorn app.main:app --port 8000 >
     /tmp/claude_p4/server.log 2>&1 · stopped

  Ran 1 shell command (ctrl+o to expand)

⏺ All 15 POs came from this phase (3 sample uploads plus 6 per smoke run, on a
  DB that started empty), so the reset is safe:

  Ran 1 shell command (ctrl+o to expand)

⏺ The DB is back to the four users and the bucket is empty. Updating the docs,
  then committing (the fixture PDFs are small and ours):

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  ok
     192 .
     448 ..
     … +5 lines (ctrl+o to expand)
  ⎿  Updated CLAUDE.md +1 -1
      24  - Config from `os.environ` (python-dotenv for local only). stdl
          ib logging to stdout.
      25  - Render free tier, native Python runtime (no Docker).
      26  - Approved libraries: fastapi, uvicorn, itsdangerous, python-mu
          ltipart, psycopg[binary], psycopg-pool, bcrypt,
      27 -  supabase, pdfplumber, python-dotenv; pytest (dev only).      
      27 +  supabase, pdfplumber, python-dotenv; pytest and fpdf2 (dev on
         +ly: tests and test fixtures).                                  
      28  
      29  ## Non-negotiables
      30  
  ⎿  Updated docs/PLAN.md +38 -3
      23  - Config from `os.environ` (python-dotenv loads `.env` locally 
          only). stdlib logging to stdout.
      24  - Render free tier, native Python runtime (no Docker).
      25  - Approved libraries: fastapi, uvicorn, itsdangerous, python-mu
          ltipart, psycopg[binary], psycopg-pool, bcrypt,
      26 -  supabase, pdfplumber, python-dotenv; pytest (dev). Anything e
         -lse: ask first.                                                
      26 +  supabase, pdfplumber, python-dotenv; pytest and fpdf2 (dev on
         +ly). Anything else: ask first.                                 
      27  
      28  ## Layout
      29  
     ...
      36  app/pos.py          /api/pos routes: load -> permissions -> SQL
           + history -> commit
      37  app/parse.py        money and date parsing (pure)
      38  app/checks.py       PO checks (pure)
      39 -app/extract.py      pdfplumber -> fields, readable / unreadable
      39 +app/extract.py      pdfplumber -> fields, readable / unreadable
         + (no FastAPI / DB imports)                                     
      40  app/storage.py      Supabase Storage upload + signed URL
      41  static/             login.html, index.html, po.html, app.js, st
          yle.css
      42  db/schema.sql
     ...
      260  | 3 | **Workflow:** `permissions.check` / `TRANSITIONS` / `all
           owed_actions`, `parse.py`, `checks.py`, PUT / submit / approve
            / reject with `FOR UPDATE` + history; pytest for every user x
            status x action, the checks and the parsers; `scripts/smoke_p
           ermissions.py`. | pytest green. Smoke script passes locally an
           d against the live URL, including concurrent approves (one 200
           , one 409, one APPROVE row in history). | 4 |
      261  | 4 | **PDF reading:** `app/extract.py`: readability test, L1 
           header + total, then L2 lines with wrapped descriptions joined
           ; tests on the 4 samples. | S1-S4 behave as in section 1. | 3 
           |
      262  | 5 | **UI:** login, list + upload, PO page (form, lines table
           , highlighted fields, history, PDF link, buttons from `allowed
           _actions`), shared `app.js` fetch wrapper (401 -> login). DD-M
           M-YYYY display, IST timestamps. | Happy path and reject -> res
           ubmit work by clicking only, as each of the four users. | 3 |
      263 -| 6 | **Hardening:** `psycopg.OperationalError` -> friendly 50
          -3 "database unavailable" (not a 500), one log line per request
          - (method, path, status, ms, user id), early 413 on `Content-Le
          -ngth`, cookie `https_only` + `SameSite=Lax`, RLS verified, reb
          -uild from an empty DB, `git log -p` secret scan, then `init_db
          -.py --reset --confirm <ref>` on live so it holds only the four
          - users. | "Approve is failing on Monday" drill: remove `DATABA
          -SE_URL` on Render -> `/health` 503 + a readable log line; no t
          -raceback reachable from the UI. | 2 |                         
      263 +| 6 | **Hardening:** `psycopg.OperationalError` -> friendly 50
          +3 "database unavailable" (not a 500), consider reading (up to 
          +5 MB) and discarding the body of a refused upload so large-upl
          +oad clients get the 401/403 instead of a connection reset, one
          + log line per request (method, path, status, ms, user id), ear
          +ly 413 on `Content-Length`, cookie `https_only` + `SameSite=La
          +x`, RLS verified, rebuild from an empty DB, `git log -p` secre
          +t scan, then `init_db.py --reset --confirm <ref>` on live so i
          +t holds only the four users. | "Approve is failing on Monday" 
          +drill: remove `DATABASE_URL` on Render -> `/health` 503 + a re
          +adable log line; no traceback reachable from the UI. | 2 |    
      264  | 7 | **README + transcripts.** | Every README item in section
            1 ticked. | 1.5 |
      265  
      266  ### Scripts
     ...
      285      200 and one 409.
      286    - Smoke POs stay (history is append-only) until the Phase 6 
           reset.
      287  
      288 +### PDF reading (Phase 4, app/extract.py)                     
      289 +                                                              
      290 +- **Readability gate first.** Every threshold is in one block 
          +at the top of `extract.py`, with the reason                   
      291 +  for its value. Text passes when it has:                     
      292 +  - at least 50 non-space characters,                         
      293 +  - at least 80% of them ordinary (ASCII letters, digits, punc
          +tuation, or ₹),                                               
      294 +  - at least 2 of the PO/Order, Date and Total word groups.   
      295 +  Otherwise the result is `manual` with every field empty. If 
          +an image also covers at least half the page,                  
      296 +  the reason is "scanned". The user always sees the same simpl
          +e note: "We couldn't read this PDF                            
      297 +  automatically. Please type the details in."                 
      298 +- **Header fields** are found by label regexes over `extract_t
          +ext()` lines:                                                 
      299 +  - PO number: `PO Number`, `P.O. #`, `PO No.`, `Order No.`, `
          +Purchase Order No.`. The value is one                         
      300 +    token containing a digit.                                 
     … +25 lines (ctrl+o to expand)

  Ran 1 shell command (ctrl+o to expand)

⏺ Phase 4 is committed as 8d89b4e. All 351 pytest tests pass, and the smoke
  script passes 70 of 70 against 127.0.0.1, twice in a row on the same DB, so it
  no longer collides on a PO number. The DB is back to the four users and the
  bucket is empty; I checked all 15 POs were this phase's before the reset.

  Extracted JSON (the brief's shape; money as strings; all of these are pytest
  assertions)

  sample_1:
  {"po_number": "PO-2026-001", "po_date": "2026-11-15", "vendor_name": "ABC 
  Industries",
   "line_items": [
    {"sku": "MC-001", "description": "Body Wash 200ml", "quantity": "500",
  "unit_price": "120.00", "line_total": "60000.00"},
    {"sku": "MC-014", "description": "Coffee Face Scrub 100g", "quantity":
  "300", "unit_price": "95.00", "line_total": "28500.00"},
    {"sku": "HY-203", "description": "Sunscreen SPF50 50ml", "quantity": "200",
  "unit_price": "180.00", "line_total": "36000.00"},
    {"sku": "MC-027", "description": "Coffee Body Scrub with Arabica Extract and
  Walnut Shell 250g", "quantity": "150", "unit_price": "210.00", "line_total":
  "31500.00"},
    {"sku": "HY-118", "description": "Vitamin C Face Serum 30ml", "quantity":
  "400", "unit_price": "245.50", "line_total": "98200.00"}],
   "document_total": "254200.00", "calculated_total": "254200.00",
  "totals_match": true, "extraction_method": "text_layer"}
  - sample_2: PO-2026-003, 2026-11-20, XYZ Cosmetics LLP, the first 3 lines of
    sample_1, document_total "142500.00", calculated_total "124500.00",
    totals_match false. The checks flag document_total: "The line totals add up
    to ₹1,24,500.00, but the PO total says ₹1,42,500.00."
  - sample_3: identical to sample_1, with the date read from 15 Nov 2026.
  - sample_4: manual, every field null, line_items []. The note is "We couldn't
    read this PDF automatically. Please type the details in."; the detail says
    it looks like a scanned page.

  Fixtures (tests/fixtures/, regenerated byte-identical by
  scripts/make_fixtures.py):

  Fixture: 1: Order No., Date : 15/11/2026, Rs. 45000, wrapped description,
    Total Amount : Rs. 124500
  Extracted: SUP-4471, 2026-11-15, Shree Packaging Works, 3 lines including
    "Front Label Coffee Range Gloss Finish 80x60mm", total 124500.00
  Checks: none
  ────────────────────────────────────────
  Fixture: 2: Purchase Order No. PO/2026/118 (no colon), 05.11.2026, 124,500,
    quantity typed as 30 instead of 300
  Extracted: PO/2026/118, 2026-11-05, Green Leaf Naturals, 3 lines, total
    124500.00, totals match
  Checks: lines.1.line_total error only
  ────────────────────────────────────────
  Fixture: 3: PO No., no line items, bare Total
  Extracted: PO-2026-200, 2026-11-15, Bright Print Studio, [], 85000.00
  Checks: "Line items not checked" warning only
  ────────────────────────────────────────
  Fixture: 4: P.O. No., Vendor Name, a Sr. column, 5 Nov 2026, Rs.540, "Pack
    of 6"
  Extracted: HY/26/0042, 2026-11-05, Crystal Containers Pvt Ltd, "Glass Jar
    50g Pack of 6" with qty 200, total 126000.00
  Checks: none

  Upload over real HTTP
  - sample_1: 201. All values above stored, no check issues. History entry:
    "Uploaded sample_1_digital.pdf, read from its text layer".
  - sample_3 by creator1, and sample_1 again by creator2: both 409 "PO number
    PO-2026-001 already exists.". DB rows and bucket objects unchanged.
  - sample_2: 201, with the document_total error.
  - sample_4: 201 manual with empty fields. The stored PDF opens via its signed
    URL and is byte-identical to the upload.

  Things I added beyond your spec, for you to accept or reject
  - Bare Date excludes Delivery/Invoice/Due/Dispatch/Expiry Date, so it isn't
    confused by merged columns.
  - A continuation line also can't contain a Word : label, or be a table header
    or page footer. Without this, a "Delivery : …" line would be glued onto a
    description.
  - fit_for_database: an extracted qty or price of 0, or a value too big for its
    column, becomes blank rather than causing a 500.
  - A file that starts %PDF- but won't open gets 422 and nothing is stored.
  - A fourth fixture covering the Sr. column and "Pack of 6".

  Issues found during the run
  - One of my test expectations was wrong, not the code. I'd assumed Total Qty :
    1,200 units would be wrongly read as the PO total; the extractor correctly
    ignores it.
  - The first smoke run crashed on the client side. The 268 KB anonymous upload
    got its 401 before the server read the body, and the connection was then
    closed. The script now keeps the status in that case. I've added an optional
    Phase 6 item: read and discard a refused upload body (up to 5 MB), so
    browsers get the 401/403 reply instead of a connection reset.
  - PO ids skip after a 409. The two duplicate uploads used up ids 2 and 3, so
    sample_2 got id 4. That's normal for Postgres and harmless.

  The known limits are written in PLAN.md for the README: two-word right-hand
  labels, SKUs must start with letters and contain a digit, and totals that
  include tax or discounts.

❯ Reviewed and pushed Phase 4. I ran the extractor on the four samples with my  
  own script and expected values, and it matches. I also checked that           
  Caesar-shifted English (all ASCII, no meaning) is caught as garbled, and that 
  a Sub Total line before a Grand Total is ignored. All five of your additions  
  are accepted. The Phase 6 item (drain refused upload bodies) is approved.     
                                                                                
  Phase 5: the UI. Looks aren't scored, but a non-technical ops executive must  
  be able to use it without instructions. Re-read CLAUDE.md and docs/PLAN.md    
  first.                                                                        
                                                                                
  Static HTML files plus one shared app.js:                                     
  - A fetch wrapper that sends you to login on 401 and turns any API error into 
  a friendly message. Never raw JSON or a trace.                                
  - Vanilla JS, no framework.                                                   
  - Serve only the static folder.                                               
                                                                                
  Pages:                                                                        
  - Login.                                                                      
  - Home:                                                                       
    - 'My POs' for creators, filterable by status.                              
    - For approvers, 'Waiting for my decision' (SUBMITTED) and 'Decided'.       
    - lead1 sees both. Their own submitted POs appear in the queue with no      
  approve/reject buttons and a note that another approver must decide.          
  - Upload: a file picker with the 5 MB limit stated. The 409 duplicate message 
  is shown clearly.                                                             
  - PO page:                                                                    
    - Editable header form and line-items table (add/remove rows) only when     
  allowed_actions includes edit; read-only otherwise.                           
    - Failed checks shown on the field itself (red border + message); 'Line     
  items not checked' when there are no lines.                                   
    - An extraction method badge, and the 'couldn't be read automatically,      
  please type the details in' banner for manual POs.                            
    - 'Open original PDF'.                                                      
    - The rejection reason shown prominently on a REJECTED PO.                  
    - The action history: who, what, when in IST, remark.                       
    - Save, Submit/Resubmit, Approve, and Reject with a required reason box,    
  shown only from allowed_actions.                                              
                                                                                
  Dates:                                                                        
  - Shown as DD-MM-YYYY and typed into a text box, so the browser's date picker 
  can't show MM/DD.                                                             
  - The server parses typed dates day-first, as it already does.                
                                                                                
  Money:                                                                        
  - Shown as ₹1,24,500.00 with Indian grouping, computed from the string        
  values.                                                                       
  - No float maths in JS for anything that matters. The server's checks are the 
  truth.                                                                        
                                                                                
  Security:                                                                     
  - Every value from the API (vendor names, descriptions and reject reasons     
  come from PDFs and users) goes into the page with textContent or value, never 
  innerHTML.                                                                    
  - Add a Content-Security-Policy header: default-src 'self' and                
  frame-ancestors 'none'. No inline scripts or styles, which is why there's no  
  CDN.                                                                          
                                                                                
  Then:                                                                         
  - Run through the main flows yourself over HTTP on 127.0.0.1 as far as you    
  can without a browser: the pages load, the JS has no syntax errors (node      
  --check if node is present), and the APIs each page calls return what it      
  expects.                                                                      
  - Write docs/UI_TEST.md: a click-by-click test script covering all four users 
  and all four samples plus the fixtures, so Arjun can run it in a browser.     
  - Reset the DB and bucket, commit, and give a short reply.                    

⏺ Re-reading both files first, as the phase start requires: all of CLAUDE.md,
  and the endpoint, phase and assumption sections of the plan that the UI
  depends on.

  Ran 1 shell command (ctrl+o to expand)

⏺ Re-read. Node 18 is available, so node --check and the formatting tests can
  run. Writing the static files: the stylesheet and the five HTML shells first.

⏺ Write(static/style.css)
  ⎿  Wrote 65 lines to static/style.css
       1 /* PEP Brands PO tool. Plain CSS; no inline styles anywhere (the
          Content-Security-Policy forbids them). */
       2 
       3 * { box-sizing: border-box; }
       4 body { margin: 0; font: 15px/1.45 system-ui, -apple-system, "Seg
         oe UI", Roboto, sans-serif; color: #1d2430; background: #f5f6f8;
          }
       5 main { max-width: 1100px; margin: 0 auto; padding: 20px; }
       6 main.narrow { max-width: 420px; padding-top: 60px; }
       7 h1 { font-size: 1.5em; margin: 0.2em 0 0.6em; }
     … +58 lines (ctrl+o to expand)
⏺ Write(static/login.html)
  ⎿  Wrote 27 lines to static/login.html
       1 <!doctype html>
       2 <html lang="en">
       3 <head>
       4   <meta charset="utf-8">
       5   <meta name="viewport" content="width=device-width, initial-sca
         le=1">
       6   <title>Log in · PEP Brands Purchase Orders</title>
       7   <link rel="stylesheet" href="/style.css">
       8   <script src="/app.js" defer></script>
       9 </head>
     … +18 lines (ctrl+o to expand)

⏺ Write(static/index.html)
  ⎿  Wrote 44 lines to static/index.html
       1 <!doctype html>
       2 <html lang="en">
       3 <head>
       4   <meta charset="utf-8">
       5   <meta name="viewport" content="width=device-width, initial-sca
         le=1">
       6   <title>Purchase Orders · PEP Brands</title>
       7   <link rel="stylesheet" href="/style.css">
       8   <script src="/app.js" defer></script>
       9 </head>
     … +35 lines (ctrl+o to expand)

⏺ Write(static/upload.html)
  ⎿  Wrote 30 lines to static/upload.html
       1 <!doctype html>
       2 <html lang="en">
       3 <head>
       4   <meta charset="utf-8">
       5   <meta name="viewport" content="width=device-width, initial-sca
         le=1">
       6   <title>Upload a PO · PEP Brands</title>
       7   <link rel="stylesheet" href="/style.css">
       8   <script src="/app.js" defer></script>
       9 </head>
     … +21 lines (ctrl+o to expand)

⏺ Write(static/po.html)
  ⎿  Wrote 78 lines to static/po.html
       1 <!doctype html>
       2 <html lang="en">
       3 <head>
       4   <meta charset="utf-8">
       5   <meta name="viewport" content="width=device-width, initial-sca
         le=1">
       6   <title>Purchase Order · PEP Brands</title>
       7   <link rel="stylesheet" href="/style.css">
       8   <script src="/app.js" defer></script>
       9 </head>
     … +69 lines (ctrl+o to expand)

⏺ Write(static/404.html)
  ⎿  Wrote 15 lines to static/404.html
       1 <!doctype html>
       2 <html lang="en">
       3 <head>
       4   <meta charset="utf-8">
       5   <meta name="viewport" content="width=device-width, initial-sca
         le=1">
       6   <title>Page not found · PEP Brands</title>
       7   <link rel="stylesheet" href="/style.css">
       8 </head>
       9 <body>
     … +6 lines (ctrl+o to expand)

⏺ One HTML fix before app.js: index.html puts a <button> inside an <a>, which
  isn't valid HTML. It becomes a link styled as a button:

⏺ Bash(sed -i '' 's|<a id="upload-link" href="/upload.html"><button
      type="button">Upload a PO</button></a>|<a id="upload-link" class="button"
      href="/upload.html">Uploa…)
  ⎿  18:        <a id="upload-link" class="button" href="/upload.html">Uplo
     ad a PO</a>
     28:a.button { display: inline-block; padding: 8px 16px; border-radius:
      4px; background: #1f5fbf; color: #fff; text-decoration: none; }
  ⎿  Updated static/index.html +1 -1
      15      <section id="mine" hidden>
      16        <div class="actions">
      17          <h1>My POs</h1>
      18 -        <a id="upload-link" href="/upload.html"><button type="b
         -utton">Upload a PO</button></a>                                
      18 +        <a id="upload-link" class="button" href="/upload.html">
         +Upload a PO</a>                                                
      19        </div>
      20        <div class="field">
      21          <label for="status-filter">Show</label>
  ⎿  Updated static/style.css +1
      25  .grid { display: grid; grid-template-columns: repeat(auto-fit, 
          minmax(220px, 1fr)); gap: 0 18px; }
      26  .hint { color: #5b6573; font-size: 0.9em; font-weight: normal; 
          }
      27  button { font: inherit; padding: 8px 16px; border-radius: 4px; 
          border: 1px solid #1f5fbf; background: #1f5fbf; color: #fff; cu
          rsor: pointer; }
      28 +a.button { display: inline-block; padding: 8px 16px; border-rad
         +ius: 4px; background: #1f5fbf; color: #fff; text-decoration: no
         +ne; }                                                          
      29  button.secondary { background: #fff; color: #1f5fbf; }
      30  button.danger { background: #b3261e; border-color: #b3261e; }
      31  button.small { padding: 3px 9px; font-size: 0.85em; }

⏺ Now static/app.js:

⏺ Write(static/app.js)
  ⎿  Wrote 609 lines to static/app.js
       1 "use strict";
       2 /*
       3  * PEP Brands PO tool: everything the browser does, in one plain
          JavaScript file (no framework, no build).
       4  *
       5  * Two rules hold throughout:
       6  * 1. Every value from the API goes into the page with textConte
         nt or .value, never innerHTML. Vendor
       7  *    names, descriptions and reject reasons come from PDFs and 
         from people, so they are always just text.
     … +602 lines (ctrl+o to expand)

⏺ Now the server side: security headers on every response (errors included), a
  JSON 404 for unknown /api paths, and the static folder mounted last:

  Read 1 file (ctrl+o to expand)

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  ok
     FAILED tests/test_phase0.py::test_unhandled_error_is_friendly_and_trac
     eback_is_logged
     … +3 lines (ctrl+o to expand)
  ⎿  Updated app/main.py +29 -12
       3  import sys
       4  import uuid
       5  from contextlib import asynccontextmanager
       6 +from pathlib import Path                                       
       7  
       8  import psycopg
       8 -from fastapi import FastAPI, Request                           
       9 +from fastapi import FastAPI, HTTPException, Request            
      10  from fastapi.exceptions import RequestValidationError
      11  from fastapi.responses import JSONResponse
      12 +from fastapi.staticfiles import StaticFiles                    
      13  from starlette.exceptions import HTTPException as StarletteHTTP
          Exception
      14  from starlette.middleware.sessions import SessionMiddleware
      15  
     ...
      56  )
      57  
      58  
      59 +# Pages may load scripts, styles and data only from this site; 
         +no inline scripts or styles; and no other                      
      60 +# site may show our pages in a frame (clickjacking).           
      61 +CONTENT_SECURITY_POLICY = "default-src 'self'; frame-ancestors 
         +'none'"                                                        
      62 +                                                               
      63 +                                                               
      64  @app.middleware("http")
      58 -async def catch_unhandled_errors(request: Request, call_next): 
      59 -    """Last line of defence: an exception no route handled beco
         -mes a friendly 500 with an error id.                           
      60 -    The traceback goes to the log only, under the same id, so a
         - user's report can be matched to it.                           
      61 -    Registered last, so it wraps every other middleware."""    
      65 +async def every_request(request: Request, call_next):          
      66 +    """Wraps every request (registered last, so it is the outer
         +most middleware):                                              
      67 +    - an exception no route handled becomes a friendly 500 with
         + an error id; the traceback goes to the                        
      68 +      log only, under the same id, so a user's report can be ma
         +tched to it;                                                   
      69 +    - every response, error or not, gets the security headers."
         +""                                                             
      70      try:
      63 -        return await call_next(request)                        
      71 +        response = await call_next(request)                    
      72      except Exception:
      73          error_id = uuid.uuid4().hex[:8]
      74          log.exception("Unhandled error %s on %s %s", error_id, 
          request.method, request.url.path)
      67 -        return JSONResponse(                                   
      75 +        response = JSONResponse(                               
     … +37 lines (ctrl+o to expand)

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  ok
     352 passed in 9.75s
  ⎿  Updated tests/test_phase0.py +14 -3
       7  from app.main import app
       8  
       9  
      10 -@app.get("/_test/boom")  # test-only route: exists only while t
         -he tests run                                                   
      10  def boom():
      11      raise RuntimeError("deliberate test error")
      12  
      13  
      14 +# Test-only route, which exists only while the tests run. It go
         +es first in the list, because the static                       
      15 +# files are mounted at "/" and would otherwise answer every add
         +ress added after them.                                         
      16 +app.add_api_route("/_test/boom", boom)                         
      17 +app.router.routes.insert(0, app.router.routes.pop())           
      18 +                                                               
      19 +                                                               
      20  client = TestClient(app)  # re-raises any exception that escape
          s the app, so a leak fails the test
      21  
      22  
     ...
      55      assert record.exc_info[0] is RuntimeError  # the log line c
          arries the traceback
      56  
      57  
      53 -def test_unknown_route_uses_error_shape():                     
      58 +def test_unknown_api_path_answers_in_json():                   
      59 +    r = client.get("/api/no-such-thing")                       
      60 +    assert r.status_code == 404                                
      61 +    assert r.json() == {"error": "Not found."}                 
      62 +                                                               
      63 +                                                               
      64 +def test_unknown_page_gets_the_friendly_404_page():            
      65      r = client.get("/no-such-page")
      66      assert r.status_code == 404
      56 -    assert r.json() == {"error": "Not Found"}                  
      67 +    assert "text/html" in r.headers["content-type"] and "Page n
         +ot found" in r.text                                            

⏺ Write(tests/test_ui_static.py)
  ⎿  Wrote 109 lines to tests/test_ui_static.py
       1 """The web pages: served from static/ only, with the security he
         aders, and written so the rules hold:
       2 no inline scripts or styles (the CSP forbids them), no innerHTML
         , no float maths on money."""
       3 import json
       4 import re
       5 import shutil
       6 import subprocess
       7 from pathlib import Path
       8 
     … +101 lines (ctrl+o to expand)

  Ran 1 shell command (ctrl+o to expand)

⏺ node --check passes. The 4 failures are my guard's regex, not the pages: it
  counted the < of </script> as code inside the tag. Fixing the pattern:

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  >       assert forbidden not in APP_JS
     E       assert 'innerHTML' not in '"use strict...\n  });\n}\n'
     FAILED tests/test_ui_static.py::test_app_js_never_parses_html_or_does_
     … +2 lines (ctrl+o to expand)
  ⎿  Updated tests/test_ui_static.py +1 -1
      45  def test_html_has_no_inline_script_style_or_handlers(page):
      46      html = (STATIC / page).read_text()
      47      assert not re.search(r"<script(?![^>]*\bsrc=)", html, re.I)
          , "inline <script>"
      48 -    assert not re.search(r"<script[^>]*>\s*\S", html, re.I), "c
         -ode inside a <script> tag"                                     
      48 +    assert not re.search(r"<script[^>]*>(?!\s*</script>)", html
         +, re.I), "code inside a <script> tag"                          
      49      assert not re.search(r"<style\b", html, re.I), "<style> blo
          ck"
      50      assert not re.search(r"\sstyle\s*=", html, re.I), "style= a
          ttribute"
      51      assert not re.search(r"\son[a-z]+\s*=", html, re.I), "on...
          = handler attribute"

  Searched for 1 pattern (ctrl+o to expand)

⏺ The only innerHTML in app.js is the header comment stating the rule. The guard
  should check code, not comments, so it now strips comments first:

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  32 passed in 0.52s
     384 passed in 10.23s
  ⎿  Updated tests/test_ui_static.py +3 -1
      14  STATIC = Path(__file__).resolve().parent.parent / "static"
      15  PAGES = sorted(p.name for p in STATIC.glob("*.html"))
      16  APP_JS = (STATIC / "app.js").read_text()
      17 +# The code without its comments (the header comment itself name
         +s the forbidden calls).                                        
      18 +APP_JS_CODE = re.sub(r"(?m)//.*$", "", re.sub(r"/\*.*?\*/", "",
         + APP_JS, flags=re.S))                                          
      19  client = TestClient(app)
      20  
      21  
     ...
      57  @pytest.mark.parametrize("forbidden", ["innerHTML", "outerHTML"
          , "insertAdjacentHTML", "document.write",
      58                                         "eval(", "new Function",
           "parseFloat", "Number(", ".toFixed("])
      59  def test_app_js_never_parses_html_or_does_float_maths(forbidden
          ):
      58 -    assert forbidden not in APP_JS                             
      60 +    assert forbidden not in APP_JS_CODE                        
      61  
      62  
      63  # --- The JavaScript itself, run in Node (skipped if Node isn't
           installed) --------------------------

⏺ Bash(cat >> tests/test_ui_static.py <<'EOF'…)
  ⎿  34 passed in 0.51s
  ⎿  Updated tests/test_ui_static.py +13
      109                    f"s.replace(/^\\?/, '').split('&').filter(Bo
           olean).map(kv => kv.split('=').map(decodeURIComponent))); }}"
      110                    f" get(k) {{ return this.p.has(k) ? this.p.g
           et(k) : null; }} }};"
      111                    f" globalThis.location = {{ search: {json.du
           mps(search)} }}; safeNext()") == target
      112 +                                                              
      113 +                                                              
      114 +def test_every_element_id_app_js_looks_up_exists_in_a_page(): 
      115 +    html = " ".join((STATIC / page).read_text() for page in PA
          +GES)                                                          
      116 +    ids_in_html = set(re.findall(r'\bid="([^"]+)"', html))    
      117 +    used = set(re.findall(r'byId\("([^"]+)"\)', APP_JS_CODE)) 
          +| set(re.findall(r'showMessage\("([^"]+)"', APP_JS_CODE))     
      118 +    assert used and used <= ids_in_html, sorted(used - ids_in_
          +html)                                                         
      119 +                                                              
      120 +                                                              
      121 +def test_the_po_form_has_a_field_for_every_header_name_the_che
          +cks_use():                                                    
      122 +    po_html = (STATIC / "po.html").read_text()                
      123 +    fields = set(re.findall(r'data-field="([^"]+)"', po_html))
      124 +    assert {"po_number", "po_date", "vendor_name", "document_t
          +otal", "reason"} <= fields                                    

  Ran 1 shell command · 1 failed (ctrl+o to expand)

⏺ The DB is empty and the script is ready (the exit code 1 is just grep -c
  finding nothing). Running the walkthrough against a fresh server:

  Ran 2 shell commands (ctrl+o to expand)

⏺ All 47 walkthrough checks pass, with no errors, tracebacks or 500s in the
  server log. Writing docs/UI_TEST.md:

⏺ Write(docs/UI_TEST.md)
  ⎿  Wrote 162 lines to docs/UI_TEST.md
       1 # UI test script (click by click)
       2 
       3 A browser run-through of every flow, as each of the four users, 
         with all four sample PDFs and our own
       4 fixtures. Each step has what to do (**Do**) and what you should 
         see (**Expect**). If anything differs, note
       5 the step number.
       6 
       7 ## Setup
       8 
     … +154 lines (ctrl+o to expand)
⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  ['## Setup', '## A. Logging in', '## B. creator1: a clean digital PO (
     sample 1)', '## C. creator1: the duplicate (sample 3)', "## D. creator
     1: a total that doesn't add up (sample 2)", '## E. Typing values: date
     … +6 lines (ctrl+o to expand)
  ⎿  Updated docs/UI_TEST.md +12 -9
      124  | I4 | Open it. | No Approve or Reject buttons. A note says an
           other approver must decide. |
      125  | I5 | Open PO-2026-003 (creator1's) → **Approve** → OK. | App
           roved. lead1 can decide other people's POs. |
      126  
      127 -## J. Two approvers at once                                   
      127 +## J. Our own fixtures                                        
      128 +                                                              
      129 +As `creator1`:                                                
      130  
      131  | # | Do | Expect |
      132  |---|---|---|
      131 -| J1 | As `approver1`, open HY/26/0042 (lead1's). In the other
          - window, log in as… nobody else can approve it except approver
          -1. So instead, open the same PO in two approver1 tabs. | Both 
          -show Approve. |                                               
      132 -| J2 | Approve in tab 1. Then approve in tab 2 (which still sh
          -ows the old page). | Tab 2: red "Only a SUBMITTED PO can be ap
          -proved; this one is APPROVED." and the page refreshes to show 
          -it approved. History has exactly one "Approved". |            
      133 +| J1 | Upload `fixture_1_order_no.pdf`. Skip this if you alrea
          +dy used it in E; it then gives a 409. | `SUP-4471`, `15-11-202
          +6`, Shree Packaging Works. Line 3 "Front Label Coffee Range Gl
          +oss Finish 80x60mm" (wrapped line joined). Total `₹1,24,500.00
          +` from "Total Amount". No red. |                              
      134 +| J2 | Upload `fixture_2_purchase_order_no.pdf`. | `PO/2026/11
          +8`, date `05-11-2026` (from 05.11.2026), Green Leaf Naturals. 
          +Line 2's total is red: "Line 2: 30 x ₹95.00 = ₹2,850.00, but t
          +he line total says ₹28,500.00." The quantity was mistyped. The
          + totals still match. |                                        
      135 +| J3 | In J2, change line 2's qty to `300` → Save. | The red g
          +oes. **Submit for approval**: it goes to the approvers (used i
          +n K). |                                                       
      136 +| J4 | Upload `fixture_3_no_lines.pdf`. | `PO-2026-200`, Brigh
          +t Print Studio, `₹85,000.00`. No rows. Under the table: "Line 
          +items not checked" (a warning, not red). **Submit** works. |  
      137  
      134 -## K. Our own fixtures                                        
      138 +## K. Two approvers at once                                   
      139  
      136 -As `creator1`:                                                
      140 +Use PO/2026/118 from J3: creator1's PO, SUBMITTED, which both 
          +approver1 and lead1 may decide.                               
      141  
      142  | # | Do | Expect |
      143  |---|---|---|
      140 -| K1 | Upload `fixture_1_order_no.pdf`. Skip this if you alrea
          -dy used it in E; it then gives a 409. | `SUP-4471`, `15-11-202
          -6`, Shree Packaging Works. Line 3 "Front Label Coffee Range Gl
          -oss Finish 80x60mm" (wrapped line joined). Total `₹1,24,500.00
          -` from "Total Amount". No red. |                              
      141 -| K2 | Upload `fixture_2_purchase_order_no.pdf`. | `PO/2026/11
          -8`, date `05-11-2026` (from 05.11.2026), Green Leaf Naturals. 
          -Line 2's total is red: "Line 2: 30 x ₹95.00 = ₹2,850.00, but t
          -he line total says ₹28,500.00." The quantity was mistyped. The
          - totals still match. |                                        
      142 -| K3 | In K2, change line 2's qty to `300` → Save. | The red g
          -oes. Submit works. |                                          
      143 -| K4 | Upload `fixture_3_no_lines.pdf`. | `PO-2026-200`, Brigh
          -t Print Studio, `₹85,000.00`. No rows. Under the table: "Line 
          -items not checked" (a warning, not red). **Submit** works. |  
      144 +| K1 | Window 1: `approver1` opens PO/2026/118. Window 2: `lea
          +d1` opens the same PO. | Both see Approve and Reject. |       
      145 +| K2 | Approve in window 1. Then approve in window 2, which st
          +ill shows the old page. | Window 2: red "Only a SUBMITTED PO c
          +an be approved; this one is APPROVED." The page refreshes to s
          +how it approved by approver1. History has exactly one "Approve
          +d". |                                                         
      146 +| K3 | As `approver1`, approve lead1's HY/26/0042 from I3. | A
          +pproved. lead1's own PO was decided by someone else. |        
      147  
      148  ## L. Ending sessions
      149  

⏺ The test script reads straight through now (A to M). Stopping the server, then
  resetting. Every PO in the DB came from the walkthrough, which started on an
  empty DB.

⏺ Stop Task
  ⎿  APP_ENV=development .venv/bin/uvicorn app.main:app --port 8000 >
     /tmp/claude_p5/server.log 2>&1 · stopped

  Ran 1 shell command (ctrl+o to expand)

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  ok
     386 passed in 10.32s
     M  app/main.py
     … +15 lines (ctrl+o to expand)
  ⎿  Updated docs/PLAN.md +17 -1
      38  app/checks.py       PO checks (pure)
      39  app/extract.py      pdfplumber -> fields, readable / unreadable
           (no FastAPI / DB imports)
      40  app/storage.py      Supabase Storage upload + signed URL
      41 -static/             login.html, index.html, po.html, app.js, st
         -yle.css                                                        
      41 +static/             login.html, index.html, upload.html, po.htm
         +l, 404.html, app.js, style.css                                 
      42  db/schema.sql
      43  scripts/init_db.py, scripts/smoke_permissions.py
      44  tests/
     ...
      320  - **Fixtures:** `scripts/make_fixtures.py` writes four of our 
           own POs to `tests/fixtures/`, and
      321    `tests/test_extract.py` holds their expected values. Regener
           ated files are byte-identical.
      322  
      323 +### Web pages (Phase 5, static/)                              
      324 +                                                              
      325 +- **What is served:** only `static/` is served, mounted after 
          +every route. An unknown `/api/...` address                    
      326 +  answers with a JSON 404; any other unknown address gets `404
          +.html`.                                                       
      327 +- **One `app.js`** for all pages, picked by `<body data-page>`
          +. It holds:                                                   
      328 +  - the fetch wrapper: 401 goes to login, and any error become
          +s the server's sentence, never JSON or a trace;               
      329 +  - the formatters, which work on text only: Indian grouping, 
          +DD-MM-YYYY, IST;                                              
      330 +  - the four pages.                                           
      331 +  Buttons and editability come only from `allowed_actions`.   
      332 +- **Every API value is inserted with `textContent` or `.value`
          +.** `tests/test_ui_static.py` fails if                        
      333 +  `innerHTML`, `eval` or `parseFloat` appears in the code, or 
          +if a page has an inline script, a style or an                 
      334 +  `on…=` handler.                                             
      335 +- **Headers:** every response carries `Content-Security-Policy
          +: default-src 'self'; frame-ancestors 'none'`                 
      336 +  and `X-Content-Type-Options: nosniff`.                      
      337 +- **`docs/UI_TEST.md`** is the click-by-click browser test for
          + all four users, all samples and the fixtures.                
      338 +                                                              
      339  ### Local vs Render
      340  
      341  - **Local:** `uvicorn app.main:app --reload`, which binds 127.
           0.0.1 (uvicorn's default). Never bind 0.0.0.0

⏺ Phase 5 is committed as 8420d35. All 386 pytest tests pass, and the DB and
  bucket are back to just the four users.

  Built
  - Pages: login.html, index.html (lists), upload.html, po.html and a 404.html,
    plus one app.js and one style.css. No framework, inline script or CDN.
  - Fetch wrapper: a 401 sends you to login. Any other error shows the server's
    own sentence, or a plain one, with the error id added for 500s.
  - Home: "My POs" with a status filter for creators. "Waiting for my decision"
    and "Decided" for approvers. lead1 gets both, and their own submitted PO
    carries the "another approver must decide" note.
  - Upload: the 5 MB limit is stated and checked before sending. A duplicate
    shows "PO number X already exists…" and says nothing was saved.
  - PO page:
    - editable only when allowed_actions includes edit;
    - failed checks get a red border and the message on the field itself, with
      "Line items not checked" under the table;
    - extraction badge, and the manual-entry banner for unreadable PDFs;
    - the rejection reason as a banner at the top;
    - history in IST;
    - Save / Submit / Resubmit / Approve / Reject shown only from
      allowed_actions, and Reject needs a reason.
  - Security headers: default-src 'self'; frame-ancestors 'none' on every
    response, errors included.

  Checked without a browser
  - node --check passes on app.js.
  - 32 UI tests (now in pytest):
    - security headers on pages, assets and errors;
    - only static/ is served (/.env and /app/main.py give 404);
    - no inline script, style or handlers in the HTML;
    - no innerHTML, eval, parseFloat, Number( or toFixed in the JS code;
    - every id app.js looks up exists in a page;
    - the JS formatters run in Node: ₹2,54,200.00, 05-11-2026, 12:38 UTC shown
      as 18:08 IST;
    - the login next= guard refuses other sites.
  - A 47-step HTTP walkthrough on 127.0.0.1 played each page's API calls as
    app.js makes them, all passing:
    - the form pre-fills ₹2,54,200.00 and 15-11-2026 through the real JS
      formatters, and saving them back changes nothing;
    - the full sample_2 flow: red total, submit refused, fix, submit, reject (a
      blank reason is refused), resubmit, approve;
    - sample_4 typed in by hand;
    - lead1 has no buttons on their own PO;
    - a late second approve gets the 409 sentence;
    - creator2 gets "PO not found." for creator1's PO.

  Not verifiable here: actual rendering, clicks and console/CSP errors need a
  browser. That's what docs/UI_TEST.md is for: sections A–M cover all four
  users, all four samples and the four fixtures, each step with its expected
  result.

  Choices I made, for you to accept or reject
  - Submit saves first (a PUT, then submit), so what goes for approval is
    exactly what's on screen.
  - Approve and Reject ask for confirmation, and the approve prompt shows the PO
    number and total.
  - / now serves the home page instead of the hello JSON; /health is unchanged.
    I also added X-Content-Type-Options: nosniff.
  - Known gap: "Open original PDF" is a plain link, so if the session has
    expired, the new tab shows {"error":"Please log in."} instead of the login
    page.

❯ Reviewed and pushed Phase 5. All four choices are accepted (save-then-submit, 
  confirm dialogs, / serves home, nosniff). The PDF-link-after-expiry gap goes  
  into README known limitations; don't fix it.                                  
                                                                                
  Phase 6: hardening. Re-read CLAUDE.md and docs/PLAN.md first. The Render      
  service isn't up yet, so this phase is local.                                 
  1. Drain refused upload bodies (up to 5 MB), as you proposed, so browsers get 
  the 401/403/413 reply instead of a connection reset.                          
  2. One log line per request from our app: method, path, status, ms, user id   
  or '-'. Keep the Render start command unchanged; a duplicate uvicorn access   
  line is fine. Never log bodies, cookies or query strings that could hold      
  tokens.                                                                       
  3. Exposure sweep. Search the whole repo for 0.0.0.0, [::], --host, app.run,  
  and listen. Every hit must be either the Render start command (Render's proxy 
  is the boundary) or loopback. Confirm cookie flags in production mode:        
  HttpOnly, Secure, SameSite=Lax.                                               
  4. Fresh-DB rebuild: init_db.py --reset, then the full pytest and             
  smoke_permissions.py against 127.0.0.1 from a clean state.                    
  5. Secrets audit: search the full git history (git log -p --all) for anything 
  that looks like a key, password or connection string. Report file and commit  
  only, never values. Confirm .env was never committed.                         
  6. Write docs/RUNBOOK.md: "Approve is failing on Monday; 12 POs by noon".     
  Check /health first, then Render logs (search by error id), env vars on       
  Render, whether Supabase is paused or over its connection limit, then a       
  recent deploy and rollback in Render. Keep it to about 15 lines. The README   
  will link to it.                                                              
  7. Go through docs/PLAN.md's definition-of-done checklist and mark each item  
  done, partial or missing, with evidence (file:line, test name or smoke case). 
  Be strict.                                                                    
     Reset the DB and bucket at the end, commit, and keep the reply short: the  
  checklist table and anything still open.                                      

⏺ Re-reading both files first, as the phase start requires:

  Ran 1 shell command (ctrl+o to expand)

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  auth ok
  ⎿  Updated app/auth.py +3
      109      if row is None or row["session_version"] != version:  # us
           er deleted, or logged out since
      110          request.session.clear()
      111          raise HTTPException(status_code=401, detail=NOT_LOGGED
           _IN)
      112 +    request.state.user_id = row["id"]  # for the request log l
          +ine (app/main.py)                                             
      113      return user_from_row(row)
      114  
      115  
     ...
      143      request.session.clear()
      144      request.session["user_id"] = row["id"]  # the cookie holds
            these two numbers and nothing else
      145      request.session["session_version"] = row["session_version"
           ]
      146 +    request.state.user_id = row["id"]                         
      147      log.info("Login: user %s", row["id"])
      148      return user_from_row(row).to_json()
      149  
     ...
      152  def logout(request: Request):
      153      ids = session_ids(request)
      154      if ids is not None:
      155 +        request.state.user_id = ids[0]                        
      156          if end_all_sessions(*ids):
      157              log.info("Logout: user %s, all sessions ended", id
           s[0])
      158          else:

  Read 1 file (ctrl+o to expand)

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  main ok
  ⎿  Updated app/main.py +20 -1
      1  """FastAPI app: logging, sessions, error handling, the health ch
         eck and the API routers."""
      2  import logging
      3  import sys
      4 +import time                                                     
      5  import uuid
      6  from contextlib import asynccontextmanager
      7  from pathlib import Path
     ...
      24      datefmt="%Y-%m-%d %H:%M:%S%z",
      25  )
      26  log = logging.getLogger("app")
      27 +request_log = logging.getLogger("app.request")                 
      28  
      29  # Fail fast: without a stable secret every restart would silent
          ly log everyone out, and a short one
      30  # could be guessed, letting someone forge a cookie for any user
           id.
     ...
      68      """Wraps every request (registered last, so it is the outer
          most middleware):
      69      - an exception no route handled becomes a friendly 500 with
           an error id; the traceback goes to the
      70        log only, under the same id, so a user's report can be ma
          tched to it;
      69 -    - every response, error or not, gets the security headers."
         -""                                                             
      71 +    - every response, error or not, gets the security headers; 
      72 +    - one log line per request: method, path, status, milliseco
         +nds, user id (or '-'). The path only:                          
      73 +      never the query string, the body or cookies, which could 
         +hold tokens or passwords."""                                   
      74 +    started = time.perf_counter()                              
      75      try:
      76          response = await call_next(request)
      77      except Exception:
     ...
      87          )
      88      response.headers["Content-Security-Policy"] = CONTENT_SECUR
          ITY_POLICY
      89      response.headers["X-Content-Type-Options"] = "nosniff"  # b
          rowsers must trust our Content-Type, not guess
      90 +    request_log.info(                                          
      91 +        "%s %s %s %dms user=%s", request.method, request.url.pa
         +th, response.status_code,                                      
      92 +        (time.perf_counter() - started) * 1000, getattr(request
         +.state, "user_id", None) or "-",                               
      93 +    )                                                          
      94      return response
      95  
      96  
     ...
      102      return JSONResponse(status_code=exc.status_code, content={
           "error": exc.detail}, headers=exc.headers)
      103  
      104  
      105 +@app.exception_handler(psycopg.OperationalError)              
      106 +async def database_unavailable(request: Request, exc: psycopg.
          +OperationalError):                                            
     … +11 lines (ctrl+o to expand)

⏺ Now the upload route. Every refusal made before the body is read (401, 403,
  413 by Content-Length, 422 not multipart) first discards up to 5 MB of the
  body:

  Searched for 1 pattern (ctrl+o to expand)

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  pos ok
     ..........................
        [100%]
     386 passed in 10.40s
  ⎿  Updated app/pos.py +27 -8
      13  from starlette.concurrency import run_in_threadpool
      14  from starlette.datastructures import UploadFile
      15  from starlette.formparsers import MultiPartException, MultiPart
          Parser
      16 +from starlette.requests import ClientDisconnect                
      17  
      18  from app import checks, db, extract, permissions, storage
      19  from app.auth import User, current_user
     ...
      256  
      257  # --- Upload -------------------------------------------------
           --------------------------------------
      258  
      259 +async def discard_body(request: Request) -> None:             
      260 +    """Read and throw away (at most 5 MB of) an upload we are 
          +refusing before looking at it.                                
      261 +    If the server answers while the browser is still sending, 
          +it closes the connection with data unread,                    
      262 +    and the browser may report "connection reset" instead of s
          +howing our 401/403/413. Bodies over the                       
      263 +    limit still can't be fully drained; the upload page refuse
          +s those files before sending them."""                         
      264 +    try:                                                      
      265 +        async for _ in read_limited(request, MAX_BODY_BYTES): 
      266 +            pass                                              
      267 +    except (BodyTooLarge, ClientDisconnect):                  
      268 +        pass                                                  
      269 +                                                              
      270 +                                                              
      271  def clean_filename(name: str | None) -> str:
      272      """Only for display; the stored object gets a random name.
            Drop any folder part a browser sends."""
      273      name = (name or "").replace("\\", "/").rsplit("/", 1)[-1].
           strip()
     ...
      275  
      276  
      277  @router.post("/pos", status_code=201)
      265 -async def upload_po(request: Request, user: User = Depends(cur
          -rent_user)):                                                  
      278 +async def upload_po(request: Request):                        
      279      """Order of checks: 401 (current_user) -> 403 -> 413 -> 41
           5 -> 422 -> 502.
      280      This route is async only so it can read the upload as a st
           ream. The database and storage calls
      281      block, so they run in a worker thread (run_in_threadpool) 
           instead of stalling the server."""
      269 -    permissions.require_creator(user)                         
      270 -                                                              
      271 -    declared = request.headers.get("content-length", "")      
      272 -    if declared.isdigit() and int(declared) > MAX_BODY_BYTES: 
      273 -        raise HTTPException(status_code=413, detail=TOO_LARGE)
          -  # refused without reading the body                          
      282 +    try:                                                      
      283 +        # The same current_user as everywhere else, called her
          +e rather than as a dependency so that a                       
     … +17 lines (ctrl+o to expand)

⏺ Write(tests/test_hardening.py)
  ⎿  Wrote 96 lines to tests/test_hardening.py
      1 """Phase 6: request log line, database-down 503, draining refused
         uploads, production cookie flags."""
      2 import logging
      3 import os
      4 import subprocess
      5 import sys
      6 from pathlib import Path
      7 
      8 import psycopg
      9 import pytest
     … +87 lines (ctrl+o to expand)

  Ran 1 shell command (ctrl+o to expand)

⏺ That's my test, not the app: caplog keeps records from the whole test, so the
  login request's line was counted too. I'm clearing it before the measured
  request and simplifying the anonymous test:

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  9 passed in 0.95s
     395 passed in 11.50s
  ⎿  Updated tests/test_hardening.py +3 -2
      20  
      21  def test_one_log_line_per_request_with_method_path_status_ms_an
          d_user(client, users, caplog):
      22      login(client, "approver1")
      23 +    caplog.clear()  # only the request below                   
      24      with caplog.at_level(logging.INFO, logger="app.request"):
      25          client.get("/api/me")
      26      [line] = request_lines(caplog)
     ...
      31  def test_anonymous_requests_log_a_dash(client, users, caplog):
      32      with caplog.at_level(logging.INFO, logger="app.request"):
      33          client.get("/api/me")
      33 -    assert request_lines(caplog) == [request_lines(caplog)[0]] 
         -and request_lines(caplog)[0].endswith(" 401 " +                
      34 -           request_lines(caplog)[0].split()[3] + " user=-")    
      34 +    [line] = request_lines(caplog)                             
      35 +    assert line.startswith("GET /api/me 401 ") and line.endswit
         +h(" user=-")                                                   
      36  
      37  
      38  def test_the_log_line_never_has_the_query_string_body_or_cookie
          (client, users, caplog):

⏺ 395 pass. Next, the exposure sweep over the whole repo (excluding .venv and
  .git):

  Ran 4 shell commands (ctrl+o to expand)

⏺ Bash(grep -n '"Smoke Test Vendor", "190"' scripts/smoke_permissions.py && sed
      -i '' 's/("creator1", "Smoke Test Vendor", "190")/("creator1", "Smoke Test
      Vendor", "19…)
  ⎿  222:               not any(word in message for word in ("creator1", "S
     moke Test Vendor", "190")))
     159:    fixed = po_body(a_number, total="190.00")
     … +9 lines (ctrl+o to expand)
  ⎿  Updated scripts/smoke_permissions.py +1 -1
      219          expect(f"creator2 PUT creator1's PO number ({label})",
            (409, f"PO number {a_number} already exists."),
      220                 (status, message))
      221          expect("  ...and the message names no user or contents
           ", True,
      222 -               not any(word in message for word in ("creator1"
          -, "Smoke Test Vendor", "190")))                               
      222 +               not any(word in message for word in ("creator1"
          +, "Smoke Test Vendor", "190.00", "₹")))                       
      223  
      224      # --- 9. A PO id that doesn't exist: role first for approv
           e ---------------------------------------
      225      expect("approver1 approves a PO that doesn't exist", 404,

  Ran 2 shell commands (ctrl+o to expand)

⏺ Stop Task
  ⎿  mkdir -p /tmp/claude_p6 && APP_ENV=development .venv/bin/uvicorn
     app.main:app --port 8000 > /tmp/claude_p6/server.log 2>&1 · stopped

⏺ Stop Task
  ⎿  APP_ENV=development DATABASE_URL=postgresql://nobody@127.0.0.1:1/none
     .venv/bin/uvicorn app.main:app --port 8004 > /tmp/claude_p6/down.log
     2>&1 · stopped

  Ran 3 shell commands (ctrl+o to expand)

⏺ Write(docs/RUNBOOK.md)
  ⎿  Wrote 28 lines to docs/RUNBOOK.md
       1 # Runbook: "Approve is failing on Monday, and 12 POs need cleari
         ng by noon"
       2 
       3 1. **Open `https://<app>.onrender.com/health`.**
       4    - 200: the app and the database are up. Go to 3.
       5    - 503 or a long wait: go to 2. The free tier sleeps, so the f
         irst request can take about 60 s; retry once.
       6 2. **Database (503).** In the Supabase dashboard:
       7    - Project paused (free projects pause after about a week idle
         ): click Restore and wait for `/health` to
     … +21 lines (ctrl+o to expand)

  Ran 1 shell command (ctrl+o to expand)
⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  ok
     9
  ⎿  Updated docs/PLAN.md +35 -9
      49  ### Core A (25)
      50  - [ ] **Login (4):** username + password, bcrypt. Seed four use
          rs: creator1, creator2 (Creator), approver1
      51    (Approver), lead1 (Creator + Approver). Logins in the README.
      52 -- [ ] **Server-side role and own-data checks (9):**            
      52 +- [x] **Server-side role and own-data checks (9):**            
      53    - No session -> 401.
      54    - Anyone who isn't an Approver gets 403 on approve/reject.
      55    - Nobody can approve or reject a PO they created.
      56    - A Creator can list, open, edit and submit only their own PO
          s. Someone else's PO by id -> 404.
      57    - Approvers see SUBMITTED POs from all creators and never edi
          t them.
      58 -- [ ] **Status flow (8):**                                     
      58 +- [x] **Status flow (8):**                                     
      59    - DRAFT -> SUBMITTED -> APPROVED or REJECTED; REJECTED -> SUB
          MITTED on resubmit.
      60    - Edits are allowed only in DRAFT or REJECTED. After a reject
          ion the same PO is fixed and resubmitted,
      61      not uploaded again. APPROVED is final.
      62    - A second approve -> 409. A reject needs a non-empty reason.
      63    - The decision is atomic (row lock).
      64 -- [ ] **History (4):** one entry per submit, resubmit, approve 
         -and reject: who, action, server time, remark.                  
      64 +- [x] **History (4):** one entry per submit, resubmit, approve 
         +and reject: who, action, server time, remark.                  
      65    Shown on the PO page. Append-only.
      66  
      67  ### Core B (20)
      68  - [ ] **Public URL + hosted DB (6):** Render + Supabase Postgre
          s. `UNIQUE (po_number)` in the database.
      69 -- [ ] **Object storage (4):** PDFs in Supabase Storage, not on 
         -the server's disk. The PDF reopens from the                    
      69 +- [x] **Object storage (4):** PDFs in Supabase Storage, not on 
         +the server's disk. The PDF reopens from the                    
      70    PO page. Private bucket + signed URLs (bonus).
      71 -- [ ] **Health, errors, logs (4):** `/health` returns 200 only 
         -when the DB answers, 503 otherwise. Users                      
      71 +- [x] **Health, errors, logs (4):** `/health` returns 200 only 
         +when the DB answers, 503 otherwise. Users                      
      72    never see a stack trace. Errors are logged with a timestamp, 
          message and error id to stdout (Render logs).
      73 -- [ ] **Secrets (2):** env vars only. `.env.example` has names 
         -only. Clean git history.                                       
      73 +- [x] **Secrets (2):** env vars only. `.env.example` has names 
         +only. Clean git history.                                       
      74  - [ ] **Request journey (4):** README: browser -> API -> storag
          e -> DB -> response, plus a diagram.
      75  
      76  ### Part 1 (15)
      77 -- [ ] **L1 (8):**                                              
      77 +- [x] **L1 (8):**                                              
      78    - Upload one PDF of up to 5 MB and read the text layer for PO
           number, date, vendor and PO total.
      79    - Show an editable form. Save and show `extraction_method`.
      80    - If the PDF is a scan or has a garbled text layer, show "can
          't be read automatically" and leave the
     ...
      88      - Duplicates are stopped by the DB unique constraint, with 
          a message that doesn't reveal whose PO it is.
     … +41 lines (ctrl+o to expand)

⏺ Adding the README limitations collected so far to the plan, so Phase 7 doesn't
  lose them. Then reset, run the final tests and commit.

⏺ Bash(cat >> docs/PLAN.md <<'EOF'…)
  ⎿    lead1: created
     Reset: removed 12 PDFs from the storage bucket
     after reset: {'users': 4, 'purchase_orders': 0, 'line_items': 0, 'po_a
     … +11 lines (ctrl+o to expand)
  ⎿  Updated docs/PLAN.md +16
      413  | AI transcript (5) | Missing | export both sessions + share l
           inks |
      414  | Submission | Missing | admission number for the repo name; c
           ommits made after every phase |
      415  | UI in a real browser | Open | `docs/UI_TEST.md` (A-M) for Ar
           jun; the HTTP walkthrough passed 47/47 |
      416 +                                                              
      417 +### Known limitations to list in the README (collected so far)
      418 +                                                              
      419 +- **PDF link after the session expires.** "Open original PDF" 
          +is a plain link. If the session has expired, the              
      420 +  new tab shows `{"error":"Please log in."}` instead of the lo
          +gin page.                                                     
      421 +- **Extraction:**                                             
      422 +  - A two-word right-hand label (`Payment Terms :`) leaves its
          + first word in the vendor value.                              
      423 +  - SKUs must start with letters and contain a digit.         
      424 +  - Totals that include tax or discounts fail the PO-maths che
          +ck.                                                           
      425 +  - x positions are the next step for all of these.           
      426 +- **No OCR:** scanned PDFs are typed in by hand.              
      427 +- **Draining refused uploads:** up to 5 MB of a refused upload
          + is read and discarded. A client that sends more              
      428 +  than that can still see a connection reset (the upload page 
          +refuses files over 5 MB before sending).                      
      429 +- **Free tiers:** Render sleeps when idle, so the first reques
          +t takes about 60 s. Supabase pauses after a week              
      430 +  idle. The database is in Tokyo, so the first connection is s
          +low.                                                          
      431 +- **Shared PO numbers:** the first reviewer to upload sample 1
          + uses up PO-2026-001, so later reviewers get 409.             

  Ran 1 shell command (ctrl+o to expand)

⏺ Phase 6 is committed as 870f444. From a fresh DB everything passes: pytest
  395, smoke_permissions 70/70, smoke_auth 12/12 and check_db 16/16. The DB and
  bucket are back to the four users.

  Phase 6 results
  - Drain: refused uploads of 4 MB (401, 403, 422) and 6 MB (413) now return
    their JSON reply through plain Python urllib, the client that crashed in
    Phase 4.
  - Request log: lines look like POST /api/pos 403 812ms user=3; tests prove the
    query string, body and cookie never appear.
  - DB-down 503: this was on the plan's Phase 6 list, not yours. With the DB
    unreachable, /health and login answer 503 within 5.0 s, each with one clear
    log line.
  - Exposure sweep: 0.0.0.0 appears only in the Render start command
    (docs/DEPLOY.md:26) and the docs pointing to it, and uvicorn's default is
    127.0.0.1. A new test confirms the production Set-Cookie carries HttpOnly,
    Secure, SameSite=Lax, Max-Age=28800.
  - Secrets: 10 commits audited. .env was never committed. The 5 pattern matches
    are all placeholders or test fakes: the os.environ.get reads in
    app/config.py, the format hint in app/db.py, and fake test passwords and
    URLs in tests/conftest.py, tests/test_auth.py and tests/test_init_db.py.
  - A bug in my own smoke script: the "no contents in the message" check matched
    190 inside the time-based run id at 19:05. It now looks for 190.00.
  - Runbook: docs/RUNBOOK.md follows the order you gave.

  Definition of done (also written into docs/PLAN.md §7 with file:line evidence)

  Item: A Login (4)
  Status: Partial
  Evidence / gap: bcrypt auth.py:47, the same 401 for unknown user and wrong
    password, 4 users seeded, $2b$12$ hashes. Logins not in a README yet
  ────────────────────────────────────────
  Item: A Role / own-data checks (9)
  Status: Done
  Evidence / gap: permissions.py:61; 96-case matrix test; smoke 404/403 cases
  ────────────────────────────────────────
  Item: A Status flow (8)
  Status: Done
  Evidence / gap: permissions.py:22; row lock pos.py:57 and the status guard
    in the UPDATE (pos.py:481); smoke: concurrent approves give [200, 409],
    second approve 409, ' ' reason 422
  ────────────────────────────────────────
  Item: A History (4)
  Status: Done
  Evidence / gap: pos.py:476; append-only trigger schema.sql:88, refusal
    proven by check_db; shown at app.js:459
  ────────────────────────────────────────
  Item: B Public URL + hosted DB (6)
  Status: Partial
  Evidence / gap: Supabase plus UNIQUE (po_number) schema.sql:36. No public
    URL: Render not deployed
  ────────────────────────────────────────
  Item: B Object storage (4)
  Status: Done
  Evidence / gap: private bucket, 60 s signed URLs storage.py:56, link created
    only after the permission check
  ────────────────────────────────────────
  Item: B Health, errors, logs (4)
  Status: Done locally
  Evidence / gap: main.py:139, :79, :106, :90. Render log viewer unseen
  ────────────────────────────────────────
  Item: B Secrets (2)
  Status: Done
  Evidence / gap: .env.example, clean history. Render env vars still to set
  ────────────────────────────────────────
  Item: B Request journey (4)
  Status: Missing
  Evidence / gap: README
  ────────────────────────────────────────
  Item: P1 L1 (8)
  Status: Done
  Evidence / gap: extract.py, checks.py:30, pos.py:371/:495, app.js:495
  ────────────────────────────────────────
  Item: P1 L2 (7)
  Status: Done
  Evidence / gap: extract.py:233; MC-027 joined (test)
  ────────────────────────────────────────
  Item: P1 Messiness / S1–S4
  Status: Done
  Evidence / gap: test_extract.py; the messiness list still goes in the README
  ────────────────────────────────────────
  Item: P1 OCR
  Status: Not attempted (decision)
  Evidence / gap: README explanation pending
  ────────────────────────────────────────
  Item: README (5)
  Status: Missing
  Evidence / gap: Phase 7
  ────────────────────────────────────────
  Item: AI transcript (5)
  Status: Missing
  Evidence / gap: export both sessions + share links
  ────────────────────────────────────────
  Item: Submission
  Status: Missing
  Evidence / gap: admission number for the repo name

  Still open
  1. Render deploy. Set the env vars, then:
     - check /health gives 503 then 200;
     - run smoke_auth and smoke_permissions against the live URL;
     - check the Secure cookie and the log lines in Render;
     - reset the live DB again afterwards, since it's the same Supabase project.
  2. README (Phase 7). Logins, journey diagram, OCR plan, 401/403/404 choices,
     and the limitations list now in PLAN.md.
  3. Arjun runs docs/UI_TEST.md in a browser. The UI has only been checked over
     HTTP so far.
  4. AI transcript exports, and the admission number.

❯ Reviewed and pushed Phase 6. The checklist is clear. The admission number is  
  23JE0147, the name is Arjun Bhandary, and the repo is                         
  github.com/Arjun-bhandary/23JE0147_mCaffeine_FDE. Render isn't up yet, so use 
  <LIVE_URL> as a placeholder.                                                  
                                                                                
  Phase 7: README.md, about two pages, in the brief's order:                    
  1. Admission number and full name at the top.                                 
  2. Live URL (placeholder) and the four test logins. The password is the demo  
  SEED_PASSWORD, but leave it as <PASSWORD> for Arjun to fill in. Note that the 
  first request after idle can take 30–60 s (Render free tier).                 
  3. What works:                                                                
     - Part 1 L1 and L2 both work. OCR was not attempted.                       
     - The sample POs are NOT preloaded, so reviewers can upload them           
  themselves. If PO-2026-001 already exists because another reviewer uploaded   
  it, that is the duplicate check working.                                      
     - Point to tests/fixtures as the POs we made ourselves.                    
  4. How to run locally.                                                        
  5. A Mermaid architecture diagram, plus the request journey for Upload:       
  browser → FastAPI (auth → permissions → size/type checks → pdfplumber →       
  readability gate → parse + checks) → Postgres INSERT (a duplicate stops here, 
  with nothing stored) → Supabase Storage upload → COMMIT → response. Also      
  cover what happens for an unreadable PDF.                                     
  6. How a readable PDF is told from an unreadable one: the actual thresholds   
  and why sample_4 fails them. Then, in a few lines, how OCR would be added:    
  Docker + Tesseract only when the gate fails, the same parser and checks       
  afterwards, what OCR gets wrong (0/O, 1/l, dropped commas and decimals, skew) 
  and which checks catch each.                                                  
  7. The 401/403/404/409/422 choices, with the precedence, and where each check 
  lives (real file:line references). Explain why 404 rather than 403 for other  
  people's POs, and why non-approvers get 403 before 404 on approve/reject.     
  8. Key decisions and libraries (no starter template). Include:                
     - session_version for real logout                                          
     - row lock + status guard for atomic decisions                             
     - money as Decimal and as strings in JSON                                  
     - RLS on, because Supabase exposes public over REST                        
     - Render's health check deliberately unset                                 
     - the connection pool                                                      
  9. Known limitations and next steps:                                          
     - the limitations list from PLAN.md                                        
     - the PDF link after session expiry                                        
     - a signed copy can't replace an unsigned draft                            
     - totals with tax or discounts                                             
     - OCR                                                                      
     - x-position parsing                                                       
     - no rate limiting on login                                                
     - Supabase pauses after a week idle (how to resume it)                     
  10. Operations: link docs/RUNBOOK.md.                                         
  11. AI usage:                                                                 
      - The project was built in this one Claude Code session; the unedited     
  export is in /ai-session/.                                                    
      - The prompts were written by a separate coordinating Claude session      
  acting on Arjun's direction. Arjun made the account, secret and scope         
  decisions. This session's first message says so.                              
      - Claude Code has no share link.                                          
      - Leave "Inline autocomplete: <YES/NO>" for Arjun.                        
                                                                                
  Plain language and no overselling: if something isn't done, say so. Keep the  
  README to roughly two printed pages. Detail can link to docs/. Commit.        

⏺ Re-reading both files first, as the phase start requires. Then I'll get the
  current line numbers for the README's file:line references and the exact
  readability figures for the four samples.

  Ran 1 shell command (ctrl+o to expand)

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  ok
     app/pos.py:279:    """Order of checks 401 (current_user) -> 403 -> 413
      -> 415 -> 422 -> 502.
     … +17 lines (ctrl+o to expand)
  ⎿  Updated app/extract.py +4 -4
      27  # --- Readability thresholds: every number that decides "real t
          ext or not", in one place -----------
      28  
      29  MIN_TEXT_CHARS = 50
      30 -# Non-space characters needed to count as a text layer at all. 
         -Our samples have 578-712; a scanned page                       
      30 +# Non-space characters needed to count as a text layer at all. 
         +Samples 1-3 have 509-636; a scanned page                       
      31  # may still carry a few stray characters (a page number, a stam
          p), which is not a text layer.
      32  
      33  MIN_SENSIBLE_SHARE = 0.80
      34  # Share of those characters that must be ordinary: ASCII letter
          s, digits, punctuation, or ₹. Samples 1-3
      35 -# score 98-100%; the garbled sample 4 scores about 22% (it is m
         -ostly symbols such as ¿ ¶ ± ¦). 80% leaves                     
      36 -# room for accented vendor names and odd symbols without lettin
         -g noise through. This is the "does the                         
      37 -# text make sense" test: how much text there is alone would pas
         -s sample 4 (374 characters).                                   
      35 +# score 100%; the garbled sample 4 scores 11% (it is mostly sym
         +bols such as ¿ ¶ ± ¦). 80% leaves room for                     
      36 +# accented vendor names and odd symbols without letting noise t
         +hrough. This is the "does the text make                        
      37 +# sense" test: how much text there is alone would pass sample 4
         + (328 non-space characters).                                   
      38  
      39  MIN_ANCHOR_WORDS = 2
      40  # Of the three word groups every PO has (PO/Order, Date, Total)
          , at least two must appear. A text layer

  Ran 1 shell command (ctrl+o to expand)

⏺ I have all the references. Writing the README:

⏺ Write(README.md)
  ⎿  Wrote 242 lines to README.md
       1 # PEP Brands Purchase Order tool
       2 
       3 **Admission number:** 23JE0147 · **Name:** Arjun Bhandary · **Re
         po:** github.com/Arjun-bhandary/23JE0147_mCaffeine_FDE
       4 
       5 A small internal web app that replaces the email-and-spreadsheet
          PO process:
       6 
       7 1. A creator uploads a PO PDF.
       8 2. The app reads digital PDFs and checks the maths and duplicate
     … +235 lines (~13 KB) (ctrl+o to expand)

  Ran 1 shell command (ctrl+o to expand)

⏺ All 25 file:line references point at the right code. But at 2,175 words the
  README is well over two printed pages, so I'm tightening every section without
  dropping any required content:

⏺ Write(README.md)
  ⎿  Added 112 lines, removed 168 lines
        2  
        3  **Admission number:** 23JE0147 · **Name:** Arjun Bhandary · **
           Repo:** github.com/Arjun-bhandary/23JE0147_mCaffeine_FDE
        4  
        5 -A small internal web app that replaces the email-and-spreadshe
          -et PO process:                                                
        5 +This replaces the email-and-spreadsheet PO process. A creator 
          +uploads a PO PDF, and the app reads it and                    
        6 +checks the maths and duplicates. The creator fixes what is fla
          +gged and submits. An approver who didn't create               
        7 +the PO approves it, or rejects it with a reason. Every action 
          +is recorded.                                                  
        8  
        7 -1. A creator uploads a PO PDF.                                
        8 -2. The app reads digital PDFs and checks the maths and duplica
          -tes.                                                          
        9 -3. The creator fixes whatever is flagged and submits.         
       10 -4. An approver who didn't create the PO approves it, or reject
          -s it with a reason.                                           
       11 -5. Every action is recorded.                                  
       12 -                                                              
        9  ## 1. Live app and test logins
       10  
       15 -**Live URL:** <LIVE_URL>. This is Render's free tier, so the f
          -irst request after the app has been idle can                  
       16 -take 30–60 s.                                                 
       11 +**Live URL:** <LIVE_URL>. This is Render's free tier, so the f
          +irst request after idle can take 30–60 s.                     
       12  
       13  | Username | Role | Password |
       14  |---|---|---|
       15  | creator1 | Creator | <PASSWORD> |
       21 -| creator2 | Creator (tests that creators can't see each other
          -'s POs) | <PASSWORD> |                                        
       16 +| creator2 | Creator | <PASSWORD> |                           
       17  | approver1 | Approver | <PASSWORD> |
       23 -| lead1 | Creator + Approver (tests that nobody can approve th
          -eir own PO) | <PASSWORD> |                                    
       18 +| lead1 | Creator + Approver | <PASSWORD> |                   
       19  
       20  ## 2. What works
       21  
       27 -- **Core A:** login, roles, the status flow and the action his
          -tory, all enforced by the server.                             
       28 -- **Core B:** hosted database, private file storage, `/health`
          -, friendly errors and request logs, secrets                   
       29 -  only in env vars.                                           
       30 -- **Part 1:** **L1** (header, total, checks, review form) and 
          -**L2** (line items in an editable table) both                 
       31 -  work. **OCR was not attempted.** `sample_4` is recognised as
          - unreadable and its details are typed in by hand.             
       22 +- **Core A and Core B** are complete.                         
       23 +- **Part 1:** **L1** and **L2** both work. **OCR was not attem
          +pted**, so `sample_4` is recognised as                        
       24 +  unreadable and typed in by hand.                            
       25  - **The sample POs are not preloaded.** Upload them yourself. 
           If `PO-2026-001` already exists because another
       33 -  reviewer uploaded it first, the 409 "already exists" you see
          - is the duplicate check working.                              
       34 -- **Our own test POs** are in [`tests/fixtures/`](tests/fixtur
          -es), made by `scripts/make_fixtures.py`. They                 
       35 -  cover:                                                      
       36 -  - `Order No.` and `Purchase Order No.` labels;              
       37 -  - dates `15/11/2026` and `05.11.2026`;                      
       38 -  - amounts `Rs. 124500` and `124,500`;                       
       39 -  - a `Total Amount` footer;                                  
       40 -  - a wrapped description;                                    
       41 -  - a line-maths error;                                       
       42 -  - a PO with no line items;                                  
       43 -  - a `Sr.` column.                                           
       26 +  reviewer uploaded it, that 409 is the duplicate check workin
          +g.                                                            
       27 +- **Our own test POs** are in [`tests/fixtures/`](tests/fixtur
          +es) (made by `scripts/make_fixtures.py`). They                
       28 +  cover `Order No.` and `Purchase Order No.` labels, `15/11/20
          +26` and `05.11.2026`, `Rs. 124500` and                        
       29 +  `124,500`, `Total Amount`, a wrapped description, a line-mat
          +hs error, no line items, and a `Sr.` column.                  
       30  - **Tests:**
       31    - 395 pytest tests, including a 96-case user × status × acti
           on matrix;
       46 -  - `scripts/smoke_permissions.py`: 70 permission and workflow
          - cases over real HTTP, including two approvals                
       47 -    at the same moment;                                       
       48 -  - [`docs/UI_TEST.md`](docs/UI_TEST.md): a click-by-click bro
          -wser test.                                                    
       32 +  - `scripts/smoke_permissions.py`: 70 cases over real HTTP, i
          +ncluding two approvals at the same moment;                    
       33 +  - a click-by-click browser test in [`docs/UI_TEST.md`](docs/
          +UI_TEST.md).                                                  
       34  
       35  ## 3. Run it locally
       36  
       37  ```
       38  python3.12 -m venv .venv && .venv/bin/pip install -r requireme
           nts-dev.txt
       54 -cp .env.example .env              # fill in: Supabase session-
          -pooler URL, secret key, bucket, SESSION_SECRET, SEED_PASSWORD 
       55 -.venv/bin/python scripts/init_db.py                        # t
          -ables + the four users (safe to re-run)                       
       56 -.venv/bin/uvicorn app.main:app --reload                    # h
          -ttp://127.0.0.1:8000                                          
       57 -.venv/bin/pytest                                           # u
          -nit tests; never touch the database                           
       58 -.venv/bin/python scripts/smoke_permissions.py http://127.0.0.1
          -:8000                                                         
       39 +cp .env.example .env                       # fill in the Supab
          +ase and secret values (names only in the example)             
       40 +.venv/bin/python scripts/init_db.py        # tables + the four
          + users; safe to re-run                                        
       41 +.venv/bin/uvicorn app.main:app --reload    # http://127.0.0.1:
          +8000                                                          
       42 +.venv/bin/pytest && .venv/bin/python scripts/smoke_permissions
          +.py http://127.0.0.1:8000                                     
       43  ```
       44 +Render and Supabase setup: [`docs/DEPLOY.md`](docs/DEPLOY.md).
       45  
       61 -Render and Supabase setup is in [`docs/DEPLOY.md`](docs/DEPLOY
          -.md).                                                         
       46 +## 4. Architecture and the upload journey                     
       47  
       63 -## 4. Architecture and the request journey                    
       64 -                                                              
       48  ```mermaid
       49  flowchart LR
       67 -  B["Browser<br/>static HTML + app.js"] -- "fetch /api + signe
          -d session cookie" --> F["FastAPI on Render<br/>auth → permissi
          -ons → checks"]                                                
       68 -  F -- "SQL (connection pool)" --> P[("Supabase Postgres<br/>R
          -LS on, append-only history")]                                 
       69 -  F -- "upload / make signed URL" --> S[("Supabase Storage<br/
          ->private bucket")]                                            
       50 +  B["Browser: static HTML + app.js"] -- "fetch /api, signed se
          +ssion cookie" --> F["FastAPI on Render"]                      
       51 +  F -- "SQL, connection pool" --> P[("Supabase Postgres")]    
       52 +  F -- "upload, signed URL" --> S[("Supabase Storage, private"
          +)]                                                            
       53    B -. "302 to a 60 s signed URL" .-> S
       54  ```
       55  
       73 -**Upload, step by step** (`POST /api/pos`, `app/pos.py:278`): 
       74 -                                                              
       75 -1. The browser sends the PDF as multipart. The page itself alr
          -eady refuses files over 5 MB.                                 
       76 -2. FastAPI checks, in order:                                  
       56 +**Upload** (`POST /api/pos`, `app/pos.py:278`):               
       57 +1. **FastAPI checks, in order:**                              
       58     - logged in (401);
       59     - a creator (403);
       79 -   - at most 5 MB, by `Content-Length` and again while the bod
          -y streams in (413);                                           
       60 +   - ≤ 5 MB, by header and while streaming (413);             
       61     - starts with `%PDF-` (415);
       62     - opens as a PDF (422).
       63     A refusal made before the body is read first discards up to
            5 MB of it, so the browser gets the reply.
       83 -3. pdfplumber reads the text layer. The readability gate (sect
          -ion 5) decides whether it is real text. If it                 
       84 -   is, the header fields and line items are found and every va
          -lue goes through `app/parse.py`.                              
       85 -4. One database transaction: INSERT the PO, its lines and a CR
          -EATE history entry. **A duplicate PO number                   
       86 -   fails here** (409 "PO number X already exists.", `app/pos.p
          -y:390`), the transaction rolls back and nothing               
       87 -   is stored.                                                 
       88 -5. The PDF is uploaded to Supabase Storage under a random name
          -. If that fails, it's a 502 and the INSERT is                 
       89 -   rolled back, so there is never a PO without its PDF.       
       90 -6. COMMIT. The response (201) holds the PO, its check results 
          -and a short note for the page.                                
       64 +2. **Reading:** pdfplumber reads the text layer, and the **rea
          +dability gate** (section 5) decides whether it                
       65 +   is real text. If it is, labels and line items are found and
          + parsed by `app/parse.py`.                                    
       66 +3. **One transaction** INSERTs the PO, its lines and a CREATE 
          +history entry. A **duplicate PO number fails                  
       67 +   here**, at the `UNIQUE` constraint: 409 "PO number X alread
          +y exists.", rollback, and nothing is stored.                  
       68 +4. **Storage:** the PDF is uploaded under a random name. If th
          +at fails, it's a 502 and the INSERT rolls back.               
       69 +5. **COMMIT**, then 201 with the PO, its check results and a n
          +ote for the page.                                             
       70  
       92 -**An unreadable PDF** (a scan, or a garbled text layer) still 
          -becomes a DRAFT, with                                         
       93 -`extraction_method = manual`, every field empty, and the PDF s
          -tored. The page says "We couldn't read this                   
       94 -PDF automatically. Please type the details in." The required-f
          -ield checks stay red, and submit is refused,                  
       95 -until the details are typed in.                               
       71 +**An unreadable PDF** still becomes a DRAFT with `extraction_m
          +ethod = manual`, empty fields, and the PDF                    
       72 +stored. The page says "We couldn't read this PDF automatically
          +. Please type the details in." The red                        
       73 +required-field checks block submit until the details are typed
          + in.                                                          
       74  
       75  ## 5. Readable or not, and how OCR would fit
       76  
       99 -The gate is in `app/extract.py:29-43`, with every threshold in
          - one place and a comment on each value. A text                
      100 -layer counts as readable only if it has all of:               
       77 +The thresholds are in one place: `app/extract.py:29-43`. A tex
          +t layer is readable only if it passes all three:              
       78  
       79  | Test | Threshold | Samples 1–3 | sample_4 |
       80  |---|---|---|---|
      104 -| Non-space characters | ≥ 50 | 509–636 | 328 (passes; quantit
          -y alone isn't enough) |                                       
      105 -| Ordinary characters (ASCII letters, digits, punctuation, ₹) 
          -| ≥ 80% | 100% | **11%** (mostly `¿ ¶ ± ¦ «`) |               
       81 +| Non-space characters | ≥ 50 | 509–636 | 328 (passes) |      
       82 +| Ordinary chars (ASCII letters, digits, punctuation, ₹) | ≥ 8
          +0% | 100% | **11%** (`¿ ¶ ± ¦ «`…) |                          
       83  | Anchor words: PO/Order, Date, Total | ≥ 2 of 3 | 3 | **0** |
       84  
      108 -sample_4 also has a 1653×2338 px image covering the whole page
          -, so the reason is recorded as "scanned"                      
      109 -rather than "garbled".                                        
       85 +sample_4 has enough text to pass a "how much?" test. It fails 
          +because its text doesn't make sense. Its page is              
       86 +a full-page image (1653×2338 px), so the reason recorded is "s
          +canned".                                                      
       87  
      111 -**How OCR would be added.**                                   
      112 -- **Where it would run:** OCR would run only when the gate fai
          -ls. Tesseract is a system program, which                      
      113 -  Render's native Python runtime can't install, so it needs a 
          -Docker deploy.                                                
      114 -- **The steps:** render each page at 300 dpi (pypdfium2, alrea
          -dy installed with pdfplumber), deskew it, OCR                 
      115 -  it, and pass the text through the same gate, parser and chec
          -ks. It would be marked `extraction_method = ocr`              
      116 -  so the reviewer knows to look closely.                      
       88 +**How OCR would be added:**                                   
       89 +- **When:** only when the gate fails.                         
       90 +- **Where:** in a Docker deploy with Tesseract, since Render's
          + native Python runtime can't install it.                      
       91 +- **Steps:** render each page at 300 dpi (pypdfium2 comes with
          + pdfplumber), deskew, OCR, then pass the text                 
       92 +  through the same gate, parser and checks, marked `extraction
          +_method = ocr`.                                               
       93  
      118 -What OCR gets wrong, and what catches it:                     
      119 -- **`O` for `0` or `l` for `1` inside amounts:** `parse_money`
          - refuses them, so the field is left blank and                 
      120 -  flagged.                                                    
      121 -- **The same mix-up in a PO number or SKU:** no check catches 
          -this. The person has to compare it with the PDF.              
      122 -- **Dropped or extra commas:** bad grouping like `12,34` is re
          -fused. A dropped comma (`124500`) still reads                 
      123 -  correctly.                                                  
      124 -- **A dropped decimal point** (`12000` for `120.00`), **or a m
          -isread digit:** caught by the line maths                      
      125 -  (qty × price = total) and the PO maths.                     
      126 -- **Skew that splits or merges rows:** the row isn't recognise
          -d, so the line totals no longer add up and the                
      127 -  PO maths fails.                                             
       94 +Typical OCR errors, and what catches them:                    
       95 +- **`O`/`0` and `l`/`1` inside amounts:** `parse_money` refuse
          +s them, so the field is left blank and flagged.               
       96 +- **The same in a PO number or SKU:** nothing catches it autom
          +atically. The person compares with the PDF.                   
       97 +- **Bad comma grouping** (`12,34`): refused.                  
       98 +- **A dropped decimal point** (`12000` for `120.00`) or a misr
          +ead digit: caught by the line maths or PO maths.              
       99 +- **Skew that splits rows:** the lost row makes the PO maths f
          +ail.                                                          
      100  
      101  ## 6. Status codes, and where each check lives
      102  
     ...
      106  
      107  | Code | When | Where |
      108  |---|---|---|
      137 -| 401 | Not logged in, session expired, or logged out (cookie 
          -copies too) | `app/auth.py:102` `current_user` (the only 401) 
          -|                                                             
      138 -| 403 | You can see the PO, but the action isn't yours: a non-
          -approver deciding, your own PO, an approver editing, a non-cre
          -ator uploading | `app/permissions.py:66`, `:70`, `:78`, `:54` 
          -|                                                             
      139 -| 404 | You may not see the PO, or it doesn't exist (the same 
          -message for both) | `app/permissions.py:47` `require_view` |  
      140 -| 409 | Wrong status (edit while SUBMITTED, a second approve),
          - or a duplicate PO number | `app/permissions.py:72`, `:82`; `a
          -pp/pos.py:363` + `UNIQUE` at `db/schema.sql:36` |             
      141 -| 422 | Unreadable value (every bad field named), failing chec
          -ks on submit, blank reject reason, unopenable PDF | `app/pos.p
          -y:253`, `:504`, `:527`, `:321` |                              
      109 +| 401 | Not logged in, expired, or logged out (copied cookies 
          +too) | `app/auth.py:102` `current_user`, the only 401 |       
      110 +| 403 | You can see the PO but the action isn't yours: a non-a
          +pprover deciding, your own PO, an approver editing, a non-crea
          +tor uploading | `app/permissions.py:66`, `:70`, `:78`, `:54` |
      111 +| 404 | You may not see the PO, or it doesn't exist (the same 
          +message) | `app/permissions.py:47` |                          
      112 +| 409 | Wrong status (edit while SUBMITTED, a second approve);
          + duplicate PO number | `app/permissions.py:72`, `:82`; `app/po
          +s.py:363`; `db/schema.sql:36` |                               
      113 +| 422 | Unreadable value (each field named), failing checks on
          + submit, blank reject reason | `app/pos.py:253`, `:504`, `:527
          +` |                                                           
      114  
      143 -**All authorization rules are in `app/permissions.py`** (`chec
          -k()` at `:61`, with the brief's status table                  
      144 -as `TRANSITIONS` at `:22`). Routes lock the PO row first, then
          - call `check()`. The buttons in the UI come                   
      145 -from `allowed_actions()`, which calls the same `check()`.     
      115 +- **All authorization rules are in `app/permissions.py`**: `ch
          +eck()` at `:61`, and the brief's status table                 
      116 +  as `TRANSITIONS` at `:22`.                                  
      117 +- **Routes** lock the PO row, then call `check()`.            
      118 +- **The UI's buttons** come from `allowed_actions()`, which ca
          +lls the same `check()`.                                       
      119 +- **Why 404 rather than 403** for someone else's PO: ids are s
          +equential, so a 403 would confirm which POs                   
      120 +  exist.                                                      
      121 +- **Why a non-approver gets 403 before 404** on approve/reject
          +: brief rule 2 says "403 for anyone else". The                
      122 +  refusal is about who you are, not the PO, so it is the same 
          +for any id.                                                   
      123  
      147 -- **Why 404 and not 403 for someone else's PO:** PO ids are se
          -quential. A 403 would confirm that a PO with                  
      148 -  that id exists, which leaks how many POs there are and which
          - ids are real.                                                
      149 -- **Why a non-approver gets 403 before 404 on approve/reject:*
          -* the brief's rule 2 says "403 for anyone                     
      150 -  else". The refusal is about who you are, not about the PO, s
          -o a creator gets 403 for any id, even one that                
      151 -  doesn't exist.                                              
      152 -                                                              
      124  ## 7. Key decisions and libraries
      125  
      155 -No starter template.                                          
      126 +No starter template. **Libraries:** FastAPI, uvicorn, Starlett
          +e `SessionMiddleware` (with itsdangerous),                    
      127 +python-multipart, psycopg 3 with psycopg_pool, bcrypt, supabas
          +e (Storage only), pdfplumber and python-dotenv.               
      128 +Tests only: pytest and fpdf2.                                 
      129  
      157 -**Libraries:**                                                
      158 -- FastAPI and uvicorn;                                        
      159 -- Starlette's `SessionMiddleware` (with itsdangerous);        
      160 -- python-multipart;                                           
      161 -- psycopg 3 with psycopg_pool;                                
      162 -- bcrypt;                                                     
      163 -- supabase (Storage only);                                    
      164 -- pdfplumber;                                                 
      165 -- python-dotenv;                                              
      166 -- for tests only: pytest and fpdf2.                           
      130 +- **Real logout.** The signed cookie holds only the user id an
          +d `session_version`. Logout increments the                    
      131 +  version (`app/auth.py:75`), so every earlier cookie dies, co
          +pies included, on every device.                               
      132 +- **Atomic decisions.** `SELECT … FOR UPDATE`, then `check()`,
          + then `UPDATE … WHERE status = <checked                       
      133 +  status>` (`app/pos.py:481`), with the history row in the sam
          +e transaction. Two simultaneous approves give                 
      134 +  one 200 and one 409.                                        
      135 +- **Money.** `Decimal` / `NUMERIC`, and strings in JSON both w
          +ays (FastAPI would send floats). The page only                
      136 +  formats text (₹1,24,500.00). "Within ₹1" includes ₹1.00.    
      137 +- **Dates.** Stored ISO, shown DD-MM-YYYY, parsed day-first wi
          +th `strptime`. The form uses a text box, since a              
      138 +  date picker can show MM/DD.                                 
      139 +- **Append-only history.** Database triggers refuse UPDATE, DE
          +LETE and TRUNCATE (`db/schema.sql:88`).                       
      140 +- **RLS on, with no policies** (`db/schema.sql:98`). Supabase 
          +exposes `public` over its REST API, and this                  
      141 +  makes that API see nothing (checked by `scripts/check_db.py`
          +). The app connects as the table owner.                       
      142 +- **Render's health check is deliberately unset.** Render woul
          +d use it to gate deploys and restart the app,                 
      143 +  so a database outage would become a restart loop showing Ren
          +der's error page. `/health` (200 only if the                  
      144 +  database answers) is for us and an uptime monitor.          
      145 +- **Connection pool** (`app/db.py:18`). A new connection to To
          +kyo takes 1–3 s. The pool holds at most 4                     
      146 +  connections and opens lazily, so the app starts even with th
          +e database down. Each connection is checked on                
      147 +  checkout. With the database down, calls answer 503 within 5 
          +s.                                                            
      148 +- **Errors and logs.** Users see a sentence, never a trace. A 
          +500 carries an error id matching its logged                   
      149 +  traceback. Each request logs one line (`POST /api/pos/12/app
          +rove 409 812ms user=3`). The CSP is                           
      150 +  `default-src 'self'`, and PDF and user text is inserted as t
          +ext, never HTML.                                              
      151  
      168 -**Decisions:**                                                
      169 -- **Real logout.** The signed cookie holds only the user id an
          -d `session_version`. Logout adds 1 to the                     
      170 -  version (`app/auth.py:75`), so every earlier cookie stops wo
          -rking, copies included, on every device.                      
      171 -- **Atomic decisions.** Each change does `SELECT … FOR UPDATE`
          -, checks, then runs                                           
      172 -  `UPDATE … WHERE status = <the status just checked>` (`app/po
          -s.py:481`). The history row is written in the                 
      173 -  same transaction. Two simultaneous approves give exactly one
          - 200 and one 409 (smoke-tested).                              
      174 -- **Money.** `Decimal` in Python, `NUMERIC` in Postgres, and s
          -trings in JSON in both directions. FastAPI                    
      175 -  would otherwise send floats. The page only formats the text 
          -(₹1,24,500.00) and never calculates.                          
      176 -  "Within ₹1" includes exactly ₹1.00.                         
      177 -- **Dates.** Stored as ISO, shown as DD-MM-YYYY, read day-firs
          -t with `strptime` over a fixed list of formats.               
      178 -  The form uses a text box, because a date picker may show MM/
          -DD.                                                           
      179 -- **History is append-only in the database itself.** Triggers 
          -refuse UPDATE, DELETE and TRUNCATE                            
      180 -  (`db/schema.sql:88`).                                       
      181 -- **RLS is on for every table, with no policies** (`db/schema.
          -sql:98`). Supabase publishes the `public`                     
      182 -  schema over its REST API; with RLS on, that API sees no rows
          - (checked by `scripts/check_db.py`). The app                  
      183 -  connects as the tables' owner, which RLS skips.             
      184 -- **Render's health check path is deliberately unset.** Render
          - uses it to decide whether a deploy succeeded                 
      185 -  and whether to restart the app. A database outage would then
          - turn into failed deploys and a restart loop,                 
      186 -  showing Render's error page instead of our messages. `/healt
          -h` (200 only if the database answers) is for                  
      187 -  us and an uptime monitor.                                   
      188 -- **A connection pool** (`app/db.py:18`). The database is in T
          -okyo, where opening a connection takes 1–3 s.                 
      189 -  The pool keeps at most 4 connections (the free session poole
          -r allows few) and opens lazily, so the app                    
      190 -  starts even with the database down. Each connection is check
          -ed when handed out. With the database down,                   
      191 -  `/health` and every API call answer 503 within about 5 s.   
      192 -- **Errors and logs.**                                        
      193 -  - Users get a sentence, never a trace. An unexpected error r
          -eturns an error id, and the traceback is                      
      194 -    logged under the same id.                                 
      195 -  - Every request writes one line: `POST /api/pos/12/approve 4
          -09 812ms user=3`.                                             
      196 -  - A Content-Security-Policy of `default-src 'self'` applies,
          - and text from PDFs and users is only ever                    
      197 -    inserted as text, never HTML.                             
      198 -                                                              
      152  ## 8. Known limitations and next steps
      153  
      201 -- **No OCR**, so scans are typed in by hand (section 5).      
      202 -- **Extraction is regex over text lines.**                    
      203 -  - A two-word right-hand label (`Payment Terms :`) leaves a w
          -ord in the vendor name.                                       
      204 -  - SKUs must start with letters and contain a digit.         
      205 -  - Next step: use word x positions (`scripts/inspect_pdf.py -
          --words` shows them).                                          
      206 -- **Totals that include tax, freight or discounts** fail the P
          -O-maths check, which compares the line totals                 
      207 -  with the printed total. Next: read Sub Total, GST and discou
          -nt lines.                                                     
      208 -- **A signed copy can't replace an unsigned draft:** re-upload
          -ing the same number gives 409. Next: an                       
      209 -  "attach signed copy" action on the existing PO.             
      210 -- **History records** the upload and the four transitions, not
          - field-level edits.                                           
      211 -- **"Open original PDF" after the session expires** opens a ta
          -b showing `{"error":"Please log in."}`                        
      212 -  instead of the login page.                                  
      213 -- **No rate limiting on login.** bcrypt slows guessing, but no
          -thing locks an account. Next: per-IP and                      
      214 -  per-user limits.                                            
      215 -- **Refused uploads:** only the first 5 MB of a refused upload
          - is read. A client sending more can still                     
      216 -  see a connection reset (the page never sends files that big)
          -.                                                             
      217 -- **Free tiers:**                                             
      218 -  - Render sleeps when idle: the first request takes 30–60 s. 
      219 -  - **Supabase pauses a project after about a week idle.** To 
          -resume: Supabase dashboard → the project →                    
      154 +- **No OCR:** scans are typed in by hand (section 5).         
      155 +- **Extraction is regex over text lines.** A two-word right-ha
          +nd label (`Payment Terms :`) leaves a word in                 
      156 +  the vendor name, and SKUs must start with letters and contai
          +n a digit. Next: word x positions                             
      157 +  (`scripts/inspect_pdf.py --words`).                         
      158 +- **Totals with tax, freight or discounts** fail the PO maths.
          + Next: read Sub Total, GST and discount lines.                
      159 +- **A signed copy can't replace an unsigned draft** (409). Nex
          +t: an "attach signed copy" action.                            
      160 +- **History** records the upload and transitions, not field-le
          +vel edits.                                                    
      161 +- **"Open original PDF" after the session expires** shows `{"e
          +rror":"Please log in."}` in the new tab.                      
      162 +- **No rate limiting on login** (bcrypt only slows guessing). 
          +Next: per-IP and per-user limits.                             
      163 +- **Only 5 MB of a refused upload is drained.** A bigger one m
          +ay still see a connection reset; the page never               
      164 +  sends one.                                                  
      165 +- **Free tiers.**                                             
      166 +  - Render sleeps when idle (30–60 s first request).          
      167 +  - **Supabase pauses a project after about a week idle.** Res
          +ume it in the Supabase dashboard → the project →              
      168      **Restore**, then wait for `/health` to return 200.
      221 -- **Shared demo data:** sample PO numbers can only be used onc
          -e on the live app.                                            
      169 +- **Shared demo data:** each sample's PO number can be used on
          +ce on the live app.                                           
      170  
      171  ## 9. Operations
      172  
      225 -When something breaks: [`docs/RUNBOOK.md`](docs/RUNBOOK.md) ("
          -Approve is failing on Monday"). It covers                     
      226 -`/health`, then the Render logs by error id, the env vars, Sup
          -abase pause or connection limits, and rollback.               
      173 +- **When something breaks:** [`docs/RUNBOOK.md`](docs/RUNBOOK.
          +md), for "Approve is failing on Monday". It                   
      174 +  goes `/health`, then Render logs by error id, env vars, Supa
          +base paused or out of connections, then                       
      175 +  rollback.                                                   
      176 +- **Checks you can run:** `scripts/check_db.py`, `scripts/smok
          +e_auth.py`, `scripts/smoke_permissions.py`.                   
      177 +- **The plan and definition-of-done status:** [`docs/PLAN.md`]
          +(docs/PLAN.md).                                               
      178  
      228 -Checks you can run:                                           
      229 -- `scripts/check_db.py`: RLS, bcrypt, append-only history;    
      230 -- `scripts/smoke_auth.py`;                                    
      231 -- `scripts/smoke_permissions.py`.                             
      232 -                                                              
      233 -The full plan and the definition-of-done status are in [`docs/
          -PLAN.md`](docs/PLAN.md).                                      
      234 -                                                              
      179  ## 10. AI usage
      180  
      181  - The project was built in one Claude Code session. Its unedit
           ed export is in [`/ai-session/`](ai-session).
      238 -- That session's prompts were written by a separate coordinati
          -ng Claude session acting on Arjun's                           
      239 -  direction. The coordinating session also reviewed each phase
          -'s output and pushed it to GitHub. Arjun made                 
      240 -  the account, secret and scope decisions. The build session's
          - first message says this.                                     
      182 +- That session's prompts were written by a separate coordinati
          +ng Claude session acting on Arjun's direction,                
      183 +  which also reviewed each phase and pushed to GitHub. Arjun m
          +ade the account, secret and scope decisions. The              
      184 +  build session's first message says this.                    
      185  - Claude Code has no share link.
      186  - Inline autocomplete: <YES/NO>

  Searched for 1 pattern (ctrl+o to expand)

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  words outside code blocks, table pipes removed: 1604
  ⎿  Updated README.md +13 -14
       85  sample_4 has enough text to pass a "how much?" test. It fails 
           because its text doesn't make sense. Its page is
       86  a full-page image (1653×2338 px), so the reason recorded is "s
           canned".
       87  
       88 -**How OCR would be added:**                                   
       89 -- **When:** only when the gate fails.                         
       90 -- **Where:** in a Docker deploy with Tesseract, since Render's
          - native Python runtime can't install it.                      
       91 -- **Steps:** render each page at 300 dpi (pypdfium2 comes with
          - pdfplumber), deskew, OCR, then pass the text                 
       92 -  through the same gate, parser and checks, marked `extraction
          -_method = ocr`.                                               
       93 -                                                              
       94 -Typical OCR errors, and what catches them:                    
       95 -- **`O`/`0` and `l`/`1` inside amounts:** `parse_money` refuse
          -s them, so the field is left blank and flagged.               
       96 -- **The same in a PO number or SKU:** nothing catches it autom
          -atically. The person compares with the PDF.                   
       97 -- **Bad comma grouping** (`12,34`): refused.                  
       98 -- **A dropped decimal point** (`12000` for `120.00`) or a misr
          -ead digit: caught by the line maths or PO maths.              
       99 -- **Skew that splits rows:** the lost row makes the PO maths f
          -ail.                                                          
       88 +**How OCR would be added:** only when the gate fails. It needs
          + a Docker deploy with Tesseract, since                        
       89 +Render's native runtime can't install it. Render each page at 
          +300 dpi (pypdfium2 comes with pdfplumber),                    
       90 +deskew, OCR, then pass the text through the same gate, parser 
          +and checks, marked `extraction_method = ocr`.                 
       91 +                                                              
       92 +| OCR mistake | What catches it |                             
       93 +|---|---|                                                     
       94 +| `O`/`0`, `l`/`1` inside an amount | `parse_money` refuses it
          +, so the field is left blank and flagged |                    
       95 +| The same inside a PO number or SKU | Nothing automatic. The 
          +person compares with the PDF |                                
       96 +| Bad comma grouping (`12,34`) | Refused by the parser |      
       97 +| A dropped decimal point (`12000` for `120.00`), a misread di
          +git | Line maths (qty × price) or PO maths |                  
       98 +| Skew that splits or merges rows | The lost row makes the PO 
          +maths fail |                                                  
       99  
      100  ## 6. Status codes, and where each check lives
      101  
     ...
      145    connections and opens lazily, so the app starts even with th
           e database down. Each connection is checked on
      146    checkout. With the database down, calls answer 503 within 5 
           s.
      147  - **Errors and logs.** Users see a sentence, never a trace. A 
           500 carries an error id matching its logged
      149 -  traceback. Each request logs one line (`POST /api/pos/12/app
          -rove 409 812ms user=3`). The CSP is                           
      150 -  `default-src 'self'`, and PDF and user text is inserted as t
          -ext, never HTML.                                              
      148 +  traceback. Each request logs one line (`POST /api/pos/12/app
          +rove 409 812ms user=3`).                                      
      149 +- **Page security.** The CSP is `default-src 'self'`, and PDF 
          +and user text is inserted as text, never HTML.                
      150  
      151  ## 8. Known limitations and next steps
      152  

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  placeholders left in PLAN: 0
     395 passed in 11.38s
     A  README.md
     … +5 lines (ctrl+o to expand)
  ⎿  Updated docs/PLAN.md +8 -8
      1  # PO approval tool: build plan
      2  
      3 -Candidate: Arjun Bhandary · Admission number: `<ADMISSION_NUMBER
        ->` · Repo: `<ADMISSION_NUMBER>_mCaffeine_FDE`                   
      3 +Candidate: Arjun Bhandary · Admission number: 23JE0147 · Repo: g
        +ithub.com/Arjun-bhandary/23JE0147_mCaffeine_FDE                 
      4  Deadline: 28-11-2026, 22:00 IST. Brief: `_brief/brief.pdf` (giti
         gnored, not for the repo).
      5  
      6  A creator uploads a PO PDF. The app reads digital PDFs, checks t
         he maths and duplicates, the creator fixes
     ...
      119    one line explaining why there are two sessions.
      120  
      121  ### Submission
      122 -- [ ] Public repo `<ADMISSION_NUMBER>_mCaffeine_FDE`, committe
          -d at the end of every phase, before 28-11-2026                
      122 +- [ ] Public repo `23JE0147_mCaffeine_FDE`, committed at the e
          +nd of every phase, before 28-11-2026                          
      123    22:00 IST.
      124  
      125  ## 2. Data model (`db/schema.sql`, safe to re-run)
     ...
      395  
      396  | Item | Status | Evidence |
      397  |---|---|---|
      398 -| A Login (4) | Partial | bcrypt `app/auth.py:47`; same 401 fo
          -r unknown user and wrong password `app/auth.py:22` and `:30`; 
          -4 users `scripts/init_db.py:24`; `$2b$12$` in `check_db.py`; `
          -test_auth.py` (22 tests); `smoke_auth.py` 12/12. **Logins not 
          -yet in the README.** |                                        
      398 +| A Login (4) | Done (password placeholder) | bcrypt `app/auth
          +.py:47`; same 401 for unknown user and wrong password `app/aut
          +h.py:22` and `:30`; 4 users `scripts/init_db.py:24`; `$2b$12$`
          + in `check_db.py`; `test_auth.py` (22 tests); `smoke_auth.py` 
          +12/12. Logins in `README.md` §1 (password left as `<PASSWORD>`
          +). |                                                          
      399  | A Role / own-data checks (9) | Done | `app/permissions.py:61
           ` `check()`, approver first `:66`, own PO `:69`, visibility `:
           37`/`:42`; `test_permissions.py::test_matrix` (96 cases); smok
           e: creator2 GET/PUT/submit 404, creator2 approves 403, lead1 o
           wn 403, approver1 approves DRAFT 404 |
      400  | A Status flow (8) | Done | `TRANSITIONS` `app/permissions.py
           :22`, `EDITABLE` `:27`; row lock `app/pos.py:57`, status guard
            `app/pos.py:481`; smoke: approve again 409, approver1 + lead1
            approve at once [200, 409], PUT on SUBMITTED/APPROVED 409, re
           ject `'   '` 422; DB CHECK `db/schema.sql:72` |
      401  | A History (4) | Done | `record_transition` `app/pos.py:476`;
            append-only trigger `db/schema.sql:88` (check_db: UPDATE/DELE
           TE/TRUNCATE refused); shown on the PO page `static/app.js:459`
           ; smoke: "history: actions in order / who did each / reject re
           ason kept" |
     ...
      403  | B Object storage (4) | Done | private bucket, random keys `a
           pp/storage.py:47`, 60 s signed URLs `:16`/`:56`, link after th
           e permission check `app/pos.py:437`; Phase 2 evidence: public 
           URL denied, expired link refused, storage failure leaves no ro
           w |
      404  | B Health, errors, logs (4) | Done locally | `/health` `app/m
           ain.py:139` (503 in 5.0 s with the DB down); friendly 500 + er
           ror id `:79`; DB-down 503 `:106`; timestamped stdout `:24`; on
           e line per request `:90`; `test_phase0.py`, `test_hardening.py
           `. **Render log viewer not yet seen.** |
      405  | B Secrets (2) | Done | env only (`app/config.py`); names onl
           y `.env.example:8`; `.gitignore:2`; full-history audit: no `.e
           nv`, no real key or connection string. **Render env vars still
            to set.** |
      406 -| B Request journey in README (4) | Missing | Phase 7 |       
      406 +| B Request journey in README (4) | Done | `README.md` §4: Mer
          +maid diagram + the upload journey, including duplicate and unr
          +eadable cases |                                               
      407  | P1 L1 (8) | Done | `app/extract.py` (gate `:29`/`:132`, labe
           ls `:154`); DRAFT + method `app/pos.py:371`; checks `app/check
           s.py:30` (tolerance `:15`, warning `:16`); money `app/parse.py
           :43`; field highlights `static/app.js:495`; submit re-checks `
           app/pos.py:495`; duplicate 409 `app/pos.py:363` |
      408  | P1 L2 (7) | Done | `find_line_items` `app/extract.py:233`, c
           ontinuation `:223`; editable table `static/po.html:39`; `test_
           extract.py::test_extracted_values` (MC-027 joined) |
      409 -| P1 Messiness | Done (README list pending) | `DATE_FORMATS` `
          -app/parse.py:60`; `test_extract.py::test_po_number_labels` / `
          -test_date_labels` / `test_total_labels`; 4 fixtures |         
      409 +| P1 Messiness | Done | `DATE_FORMATS` `app/parse.py:60`; `tes
          +t_extract.py::test_po_number_labels` / `test_date_labels` / `t
          +est_total_labels`; 4 fixtures |                               
      410  | P1 Acceptance S1-S4 | Done | `test_extract.py::test_extracte
           d_values` + `test_checks_on_extracted_values`; Phase 4 HTTP: S
           3 409, nothing stored |
      411 -| P1 OCR (optional) | Not attempted, by decision | README expl
          -anation pending |                                             
      412 -| README (5) | Missing | Phase 7 |                            
      411 +| P1 OCR (optional) | Not attempted, by decision | `README.md`
          + §5: how it would be added + which checks catch OCR errors |  
      412 +| README (5) | Done, with placeholders | `README.md` §1-§10 in
          + the brief's order; to fill in: `<LIVE_URL>`, `<PASSWORD>`, `<
          +YES/NO>` |                                                    
      413  | AI transcript (5) | Missing | export both sessions + share l
           inks |
      414 -| Submission | Missing | admission number for the repo name; c
          -ommits made after every phase |                               
      414 +| Submission | Partial | repo `23JE0147_mCaffeine_FDE`; commit
          +s after every phase; live URL, transcript export pending |    
     … +3 lines (ctrl+o to expand)

⏺ The README is written in the brief's order and committed as 4c7ae14. All 395
  tests still pass.

  - Placeholders for Arjun: <LIVE_URL>, <PASSWORD> (×4) and Inline autocomplete:
    <YES/NO>.
  - References: all 25 file:line references point at the right code.
  - Readability figures: the section 5 numbers were measured on the four
    samples, not estimated. Samples 1–3 have 509–636 non-space characters, 100%
    ordinary and all 3 anchor words; sample_4 has 328, 11% and none.
  - A correction in the code: the threshold comments I wrote in extract.py in
    Phase 4 counted spaces (they said 578–712 characters and 22%). They now
    quote the same numbers as the README.

  For you to decide
  1. Length: about 1,600 words, so roughly two and a half printed pages once the
     tables render. Getting to two pages would mean dropping something on your
     list. The best candidates are the OCR-mistakes table and the libraries
     line, which could move to docs.
  2. The transcript: the README says only this session's export goes in
     /ai-session/. PLAN.md's checklist, and my Phase 0 advice, said to export
     both sessions. The brief asks for "every session", and graders read the
     transcript to see how the candidate checked the AI. In this setup most of
     that checking happened in your coordinating session. I'd add your session's
     export too, plus one line in section 10 saying so.
  3. "Core A and Core B are complete" assumes the Render deploy happens. Until
     it does, the public URL item is still open.

  Still open: the Render deploy and a live smoke run, followed by resetting the
  live DB; Arjun's browser run of docs/UI_TEST.md; the transcript exports; and
  filling in the three placeholders.

❯ The app is live on Render now, and Arjun has been clicking through it. His    
  feedback, plus one bug he found:                                              
                                                                                
  1. "Make the front end a little better." It works but looks bare. Polish it   
  with plain CSS. Still no CDN, framework or inline styles, because the CSP     
  stays as it is.                                                               
     - A top bar: app name, the user with their role, and Log out, on every     
  page.                                                                         
     - Content in cards with consistent spacing. System font stack, readable    
  sizes, and a calm colour palette with one accent colour.                      
     - Coloured status badges: Draft grey, Waiting for approval amber, Approved 
  green, Rejected red. The same badge is used in lists and on the PO page.      
     - Tables: aligned headers, zebra rows, numbers right-aligned, and a hover  
  state on clickable rows.                                                      
     - Buttons: one obvious primary action per screen (Submit / Approve),       
  secondary styling for the others, and Reject in danger red.                   
     - Empty states, e.g. "No POs yet. Upload your first PO." with the upload   
  link.                                                                         
     - Busy states: while a request is running, disable the button and show     
  "Reading the PDF…" / "Saving…". Reading a PDF on Render takes a few seconds   
  and people will double-click.                                                 
     - Upload: a large drop zone (drag-and-drop plus click), showing the chosen 
  file's name and size before upload.                                           
     - PO page: the header fields in a two-column grid. Check messages stay     
  next to their fields. The action buttons sit together in one bar.             
     - Visible keyboard focus, labels tied to inputs, and acceptable colour     
  contrast.                                                                     
     - Usable from about 1024 px wide down to tablet width.                     
  2. A misleading message. Arjun uploaded his CV (a normal digital PDF, not a   
  PO) and was told "We couldn't read this PDF automatically", which isn't true. 
  The text is perfectly readable; it just isn't a PO. Separate the two cases:   
     - Text unreadable (scan, garbled, no text): the current message.           
     - Text readable but it doesn't look like a PO (high ordinary-character     
  share, but fewer than 2 anchor words): "This PDF's text doesn't look like a   
  purchase order. No PO number, date or total was found. Check you picked the   
  right file, or type the details in."                                          
       Both still create a manual DRAFT, so the user can type the details in.   
  Add a test using a fixture of a non-PO document; generate one with fpdf2,     
  don't use the CV.                                                             
                                                                                
  Constraints for this phase:                                                   
  - Arjun is testing on the live app, which uses the same Supabase DB. Don't    
  write to or reset the DB in this phase, and don't run the smoke scripts.      
  pytest with its fakes is fine; I'll run the live tests myself.                
  - Keep every existing behaviour, id and test. If you rename an element id,    
  update app.js and the UI tests together.                                      
  - When you're done, update docs/UI_TEST.md where wording changed, run pytest  
  and node --check, commit, and list what changed visually in about 10 bullets. 

⏺ Re-reading both files first, as the phase start requires:

  Ran 2 shell commands (ctrl+o to expand)

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  ok
     61:REASONS = {
     62-    "scanned": "It looks like a scanned page: the PDF is a picture
     … +7 lines (ctrl+o to expand)
  ⎿  Updated app/extract.py +20 -3
      54  )
      55  
      56  UNREADABLE_NOTE = "We couldn't read this PDF automatically. Ple
          ase type the details in."
      57 +# Readable text that isn't a PO (a CV, a letter): saying "could
         +n't read" would be untrue.                                     
      58 +NOT_A_PO_NOTE = ("This PDF's text doesn't look like a purchase 
         +order. No PO number, date or total was found. "                
      59 +                 "Check you picked the right file, or type the 
         +details in.")                                                  
      60  READ_NOTE = "Filled in from the PDF's text layer. Please check 
          every value before submitting."
      61  REASONS = {
      62      "scanned": "It looks like a scanned page: the PDF is a pict
          ure of the PO, so its text can't be read "
     ...
      133  
      134  
      135  def unreadable_reason(text: str, image_coverage: float) -> str
            | None:
      133 -    """None if the text layer looks like a real PO's text; oth
          -erwise 'scanned', 'garbled' or 'no_text'."""                  
      136 +    """None if the text layer looks like a real PO's text. Oth
          +erwise why not:                                               
      137 +    'not_a_po' (real text, but not a PO's words), or 'scanned'
          +, 'garbled', 'no_text' (no usable text)."""                   
      138      visible = [c for c in text if not c.isspace()]
      139      ordinary_share = sum(c in ORDINARY_CHARS for c in visible)
            / len(visible) if visible else 0.0
      140      anchors = sum(1 for pattern in ANCHORS if pattern.search(t
           ext))
      137 -    if len(visible) >= MIN_TEXT_CHARS and ordinary_share >= MI
          -N_SENSIBLE_SHARE and anchors >= MIN_ANCHOR_WORDS:             
      138 -        return None                                           
      141 +    if len(visible) >= MIN_TEXT_CHARS and ordinary_share >= MI
          +N_SENSIBLE_SHARE:                                             
      142 +        return None if anchors >= MIN_ANCHOR_WORDS else "not_a
          +_po"                                                          
      143      if image_coverage >= SCAN_IMAGE_COVERAGE:
      144          return "scanned"
      145      return "no_text" if len(visible) < MIN_TEXT_CHARS else "ga
           rbled"
     ...
      274      Raises UnreadablePDF if the file can't be opened at all.""
           "
      275      text, image_coverage = read_text(data)
      276      reason = unreadable_reason(text, image_coverage)
      277 +    if reason == "not_a_po":                                  
      278 +        return manual("not_a_po")                             
      279      if reason:
      280          return {**EMPTY, "line_items": [], "extraction_method"
           : "manual", "reason": reason,
      281                  "note": UNREADABLE_NOTE, "detail": REASONS[rea
           son]}
      282  
      283      found = parse_po_text(text)
      284 +    if all(found[key] is None for key, _ in FIELD_NAMES) and n
          +ot found["line_items"]:                                       
      285 +        # The PO words were there (a CV has "Date of birth", "
          +Total experience"), but not one field was                     
      286 +        # found: this is not a PO either, and "Filled in from 
          +the PDF" would be untrue.                                     
      287 +        return manual("not_a_po")                             
      288      missing = [label for key, label in FIELD_NAMES if found[ke
           y] is None]
     … +15 lines (ctrl+o to expand)
  ⎿  Updated app/pos.py +6 -1
      374      fails, the INSERTs are rolled back, so there is never a PO
            without its PDF."""
      375      header, lines = fit_for_database(extraction)
      376      method = extraction["extraction_method"]
      377 -    how = "read from its text layer" if method == "text_layer"
          - else f"not readable ({extraction['reason']})"                
      377 +    if method == "text_layer":                                
      378 +        how = "read from its text layer"                      
      379 +    elif extraction["reason"] == "not_a_po":                  
      380 +        how = "its text doesn't look like a PO, so nothing was
          + filled in"                                                   
      381 +    else:                                                     
      382 +        how = f"not readable ({extraction['reason']})"        
      383      key = storage.new_key()
      384      uploaded = False
      385      try:

⏺ Simplifying: both early exits can use the new manual() helper.

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  ok
     FAILED tests/test_extract.py::test_unreadable_reason[Lorem ipsum dolor
      sit amet, consectetur adipiscing elit, sed do eiusmod tempor.-0.0-gar
     … +2 lines (ctrl+o to expand)
  ⎿  Updated app/extract.py +1 -4
      274      Raises UnreadablePDF if the file can't be opened at all.""
           "
      275      text, image_coverage = read_text(data)
      276      reason = unreadable_reason(text, image_coverage)
      277 -    if reason == "not_a_po":                                  
      278 -        return manual("not_a_po")                             
      277      if reason:
      280 -        return {**EMPTY, "line_items": [], "extraction_method"
          -: "manual", "reason": reason,                                 
      281 -                "note": UNREADABLE_NOTE, "detail": REASONS[rea
          -son]}                                                         
      278 +        return manual(reason)                                 
      279  
      280      found = parse_po_text(text)
      281      if all(found[key] is None for key, _ in FIELD_NAMES) and n
           ot found["line_items"]:

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  ok
     wrote tests/fixtures/fixture_5_not_a_po.pdf
     fixtures 1-4 unchanged (byte-identical)
     … +5 lines (ctrl+o to expand)
  ⎿  Updated scripts/make_fixtures.py +19 -4
      73          ],
      74          "footer": [("Grand Total :", "Rs.1,26,000")],
      75      },
      76 +    # Not a PO at all: a CV, a normal digital PDF with perfectl
         +y readable text. It has "Date of birth" and                    
      77 +    # "Total experience", so it even passes the 2-anchor-word t
         +est, but no PO field can be found in it.                       
      78 +    "fixture_5_not_a_po.pdf": {                                
      79 +        "title": "CURRICULUM VITAE - PRIYA NAIR",              
      80 +        "body": ["Packaging engineer, Pune. priya.nair@example.
         +com",                                                          
      81 +                 "Date of birth: 14 March 1994",               
      82 +                 "Total experience: 7 years",                  
      83 +                 "2021 - now: Senior packaging engineer, a pers
         +onal care brand.",                                             
      84 +                 "Led the move to recycled PET bottles across t
         +hree product lines.",                                          
      85 +                 "2017 - 2021: Packaging engineer, a contract m
         +anufacturer.",                                                 
      86 +                 "Education: B.Tech in Polymer Engineering, 201
         +6.",                                                           
      87 +                 "Skills: material testing, supplier audits, la
         +bel artwork review."],                                         
      88 +        "signature": False,                                    
      89 +    },                                                         
      90  }
      91  
      92  
     ...
      105      pdf.add_page()
      106      pdf.set_font("Helvetica", "B", 14)
      107      pdf.set_xy(15, 15)
       94 -    pdf.cell(text="PEP BRANDS - PURCHASE ORDER")              
      108 +    pdf.cell(text=spec.get("title", "PEP BRANDS - PURCHASE ORD
          +ER"))                                                         
      109  
      110      y = 30
       97 -    for left, right in spec["header"]:                        
      111 +    for left, right in spec.get("header", []):                
      112          put(pdf, 15, y, left)
      113          put(pdf, 195, y, right, right=True)
      114          y += 7
     ...
      143              y += ROW_HEIGHT
      144  
      145      y += 4
      132 -    for label, value in spec["footer"]:                       
      146 +    for label, value in spec.get("footer", []):               
      147          put(pdf, 130, y, label, bold=True)
      148          put(pdf, AMOUNT_RIGHT, y, value, right=True, bold=True
           )
      149          y += 7
     … +6 lines (ctrl+o to expand)
  ⎿  Created tests/fixtures/fixture_5_not_a_po.pdf +86
       1 +%PDF-1.3                                                       
       2 +%���                                                           
       3 +1 0 obj                                                        
       4 +<<                                                             
       5 +/Count 1                                                       
       6 +/Kids [3 0 R]                                                  
       7 +/MediaBox [0 0 595.28 841.89]                                  
       8 +/Type /Pages                                                   
       9 +>>                                                             
      10 +endobj                                                         
      11 +2 0 obj                                                        
      12 +<<                                                             
      13 +/OpenAction [3 0 R /FitH null]                                 
      14 +/PageLayout /OneColumn                                         
      15 +/Pages 1 0 R                                                   
      16 +/Type /Catalog                                                 
      17 +>>                                                             
      18 +endobj                                                         
      19 +3 0 obj                                                        
      20 +<<                                                             
      21 +/Contents 4 0 R                                                
      22 +/Parent 1 0 R                                                  
      23 +/Resources 7 0 R                                               
      24 +/Type /Page                                                    
      25 +>>                                                             
      26 +endobj                                                         
      27 +4 0 obj                                                        
      28 +<<                                                             
      29 +/Filter /FlateDecode                                           
      30 +/Length 415                                                    
      31 +>>                                                             
      32 +stream                                                         
      33 +x�m��n�0��y�9���H�~,��                                         
      34 +�")G.�#-�c�4)PT�}7�Q�NK,8����M ����w�!�X����'b� [,D��n��a�^�6O�
         +g�Z����֫�K�\��_Q���#��k�t1�*��2� Å��P�:��R��7z��N�h��?����.�#���
         +�V9�/x<K���y|�K�X�������ޑSd*��L��ע,a2��                        
      35 +yqcO^�(��M�"���6h�#l�4��'\��D-��p�oo�97��UYck���C6��=�sD��m��C�
         +g?��'"N/C���c�S�K4�x'�v�f��ap�&�a"�h��l.�������W���#9�4���7L�QI
         +                   V�~-��!�?Yw�������{�є�(�:�~�ޏ���%ޞ�}���7����
      36 +endstream                                                      
      37 +endobj                                                         
      38 +5 0 obj                                                        
      39 +<<                                                             
      40 +/BaseFont /Helvetica-Bold                                      
     … +46 lines (ctrl+o to expand)
  ⎿  Updated tests/test_extract.py +2 -1
      131      ("", 1.0, "scanned"),
      132      ("", 0.0, "no_text"),
      133      ("Page 1", 0.0, "no_text"),
      134 -    ("Lorem ipsum dolor sit amet, consectetur adipiscing elit,
          - sed do eiusmod tempor.", 0.0, "garbled"),  # no PO words     
      134 +    ("Lorem ipsum dolor sit amet, consectetur adipiscing elit,
          + sed do eiusmod tempor.", 0.0, "not_a_po"),  # real text, no P
          +O words                                                       
      135 +    ("Lorem ipsum dolor sit amet, consectetur adipiscing elit,
          + sed do eiusmod tempor.", 1.0, "not_a_po"),  # even over an im
          +age                                                           
      136  ])
      137  def test_unreadable_reason(text, coverage, reason):
      138      assert extract.unreadable_reason(text, coverage) == reason

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  ok
     71 passed in 0.48s
  ⎿  Updated tests/test_extract.py +32
      73                             ("LD-050", "Metal Lid 50g Gold Pack 
          of 6", "200", "90.00", "18000.00")),
      74          "document_total": "126000.00", "calculated_total": "126
          000.00", "totals_match": True,
      75          "extraction_method": "text_layer"},
      76 +    # Not a PO: a CV. Readable text, so not "couldn't read"; no
         +thing filled in, typed in by hand if wanted.                   
      77 +    "tests/fixtures/fixture_5_not_a_po.pdf": {                 
      78 +        "po_number": None, "po_date": None, "vendor_name": None
         +, "line_items": [], "document_total": None,                    
      79 +        "calculated_total": None, "totals_match": None, "extrac
         +tion_method": "manual"},                                       
      80  }
      81  
      82  # What app/checks.py says about each, afterwards: (field, level
          ) pairs.
     ...
      90      "tests/fixtures/fixture_2_purchase_order_no.pdf": [("lines.
          1.line_total", "error")],   # 30 x 95 != 28,500
      91      "tests/fixtures/fixture_3_no_lines.pdf": [("lines", "warnin
          g")],                    # Line items not checked
      92      "tests/fixtures/fixture_4_serial_column.pdf": [],
      93 +    "tests/fixtures/fixture_5_not_a_po.pdf": [("po_number", "er
         +ror"), ("po_date", "error"), ("vendor_name", "error"),         
      94 +                                              ("document_total"
         +, "error"), ("lines", "warning")],                             
      95  }
      96  
      97  
     ...
      118      assert "scanned page" in result["detail"]
      119  
      120  
      121 +def test_a_readable_non_po_says_so_instead_of_couldnt_read(): 
      122 +    """A CV is perfectly readable: it must not be told "We cou
          +ldn't read this PDF automatically"."""                        
      123 +    result = extract_file("tests/fixtures/fixture_5_not_a_po.p
          +df")   # has "Date of birth", "Total experience"              
      124 +    assert result["reason"] == "not_a_po" and result["extracti
          +on_method"] == "manual"                                       
      125 +    assert result["note"] == ("This PDF's text doesn't look li
          +ke a purchase order. No PO number, date or total "            
      126 +                              "was found. Check you picked the
          + right file, or type the details in.")                        
      127 +    assert "couldn't read" not in result["note"]              
      128 +                                                              
      129 +                                                              
      130 +def test_readable_text_without_po_words_gets_the_not_a_po_note
          +():                                                           
      131 +    """The other way in: real text with fewer than 2 of PO/Ord
          +er, Date, Total (made on the fly with fpdf2)."""              
      132 +    from fpdf import FPDF                                     
      133 +    pdf = FPDF()                                              
      134 +    pdf.add_page()                                            
      135 +    pdf.set_font("Helvetica", size=11)                        
      136 +    for line in ["Dear Sir, thank you for the meeting last wee
          +k about the new bottle range.",                               
      137 +                 "We look forward to working with your team on
          + the samples for the next season."]:                          
      138 +        pdf.cell(text=line, new_x="LMARGIN", new_y="NEXT")    
      139 +    result = extract.extract_po(bytes(pdf.output()))          
     … +10 lines (ctrl+o to expand)

⏺ Write(static/style.css)
  ⎿  Added 161 lines, removed 56 lines
        1 -/* PEP Brands PO tool. Plain CSS; no inline styles anywhere (t
          -he Content-Security-Policy forbids them). */                  
        1 +/* PEP Brands PO tool. Plain CSS, no framework. No inline styl
          +es anywhere (the Content-Security-Policy                      
        2 +   forbids them), so every look is a class here. Text colours 
          +are chosen for at least 4.5:1 contrast. */                    
        3  
        4 +:root {                                                       
        5 +  --bg: #f3f5f8;                                              
        6 +  --card: #ffffff;                                            
        7 +  --text: #1b2430;                                            
        8 +  --muted: #556171;          /* 6:1 on white */               
        9 +  --border: #d8dee6;                                          
       10 +  --row-alt: #f8fafc;                                         
       11 +  --accent: #1f5fbf;         /* the one accent colour: 5.9:1 o
          +n white */                                                    
       12 +  --accent-dark: #174a96;                                     
       13 +  --accent-soft: #e9f0fc;                                     
       14 +  --danger: #b42318;         /* 6.4:1 on white */             
       15 +  --danger-dark: #8f1d14;                                     
       16 +  --danger-soft: #fdecea;                                     
       17 +  --success-text: #146c2e;                                    
       18 +  --success-soft: #e6f4ea;                                    
       19 +  --warning-text: #7a4f01;                                    
       20 +  --warning-soft: #fff6dc;                                    
       21 +  --radius: 8px;                                              
       22 +  --shadow: 0 1px 2px rgba(16, 24, 40, 0.06), 0 1px 3px rgba(1
          +6, 24, 40, 0.08);                                             
       23 +}                                                             
       24 +                                                              
       25  * { box-sizing: border-box; }
        4 -body { margin: 0; font: 15px/1.45 system-ui, -apple-system, "S
          -egoe UI", Roboto, sans-serif; color: #1d2430; background: #f5f
          -6f8; }                                                        
        5 -main { max-width: 1100px; margin: 0 auto; padding: 20px; }    
        6 -main.narrow { max-width: 420px; padding-top: 60px; }          
        7 -h1 { font-size: 1.5em; margin: 0.2em 0 0.6em; }               
        8 -h2 { font-size: 1.15em; margin: 1.4em 0 0.5em; }              
        9 -a { color: #1f5fbf; }                                         
       26 +html { -webkit-text-size-adjust: 100%; }                      
       27 +body {                                                        
       28 +  margin: 0; color: var(--text); background: var(--bg);       
       29 +  font: 15px/1.5 system-ui, -apple-system, "Segoe UI", Roboto,
          + "Helvetica Neue", Arial, sans-serif;                         
       30 +}                                                             
       31 +main { max-width: 1120px; margin: 0 auto; padding: 24px 24px 4
          +8px; }                                                        
       32 +main.narrow { max-width: 440px; padding-top: 72px; }          
       33 +h1 { font-size: 1.45rem; line-height: 1.25; margin: 0; }      
       34 +h2 { font-size: 1.1rem; margin: 0 0 12px; }                   
       35 +p { margin: 0 0 12px; }                                       
       36 +a { color: var(--accent); }                                   
       37 +a:hover { color: var(--accent-dark); }                        
       38  [hidden] { display: none !important; }
       39  
       12 -/* Top bar */                                                 
       13 -#topbar { display: flex; align-items: center; gap: 18px; paddi
          -ng: 10px 20px; background: #1d2430; color: #fff; }            
       14 -#topbar a { color: #fff; text-decoration: none; }             
       15 -#topbar .brand { font-weight: 600; margin-right: auto; }      
       16 -#topbar .who { opacity: 0.8; }                                
       17 -#topbar button { background: none; border: 1px solid #fff6; co
          -lor: #fff; padding: 4px 10px; }                               
       40 +/* Keyboard focus is always visible. */                       
       41 +:focus-visible { outline: 3px solid var(--accent); outline-off
          +set: 2px; }                                                   
       42 +.visually-hidden {                                            
       43 +  position: absolute !important; width: 1px; height: 1px; padd
          +ing: 0; margin: -1px;                                         
       44 +  overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; 
          +border: 0;                                                    
       45 +}                                                             
       46  
       19 -/* Forms */                                                   
       20 -label { display: block; font-weight: 600; margin: 0 0 4px; }  
       21 -input, textarea, select { font: inherit; padding: 7px 9px; bor
          -der: 1px solid #b8bfca; border-radius: 4px; background: #fff; 
          -width: 100%; }                                                
       22 -input[readonly] { background: #eef0f3; border-color: #dde1e6; 
          -}                                                             
       23 -textarea { min-height: 70px; }                                
       24 -.field { margin-bottom: 14px; }                               
       25 -.grid { display: grid; grid-template-columns: repeat(auto-fit,
          - minmax(220px, 1fr)); gap: 0 18px; }                          
       26 -.hint { color: #5b6573; font-size: 0.9em; font-weight: normal;
          - }                                                            
       27 -button { font: inherit; padding: 8px 16px; border-radius: 4px;
          - border: 1px solid #1f5fbf; background: #1f5fbf; color: #fff; 
          -cursor: pointer; }                                            
       28 -a.button { display: inline-block; padding: 8px 16px; border-ra
          -dius: 4px; background: #1f5fbf; color: #fff; text-decoration: 
          -none; }                                                       
       29 -button.secondary { background: #fff; color: #1f5fbf; }        
       30 -button.danger { background: #b3261e; border-color: #b3261e; } 
       31 -button.small { padding: 3px 9px; font-size: 0.85em; }         
       32 -button:disabled { opacity: 0.55; cursor: default; }           
       33 -.actions { display: flex; flex-wrap: wrap; gap: 10px; align-it
          -ems: center; margin: 14px 0; }                                
       34 -.panel { background: #fff; border: 1px solid #dde1e6; border-r
          -adius: 6px; padding: 16px 18px; margin-bottom: 16px; }        
       47 +/* ---------- Top bar: app name, the user and their role, log 
          +out ---------- */                                             
       48 +#topbar {                                                     
       49 +  display: flex; flex-wrap: wrap; align-items: center; gap: 8p
          +x 20px;                                                       
       50 +  padding: 12px 24px; background: #1b2430; color: #fff;       
       51 +}                                                             
       52 +#topbar a { color: #fff; text-decoration: none; padding: 4px 2
          +px; border-bottom: 2px solid transparent; }                   
       53 +#topbar a:hover { border-bottom-color: #9cc0ff; color: #fff; }
       54 +#topbar .brand { font-weight: 700; margin-right: auto; font-si
          +ze: 1.02rem; }                                                
       55 +#topbar .who { display: inline-flex; align-items: center; gap:
          + 8px; color: #e3e8ef; }                                       
       56 +#topbar .role { background: #33415a; color: #fff; border-radiu
          +s: 999px; padding: 2px 10px; font-size: 0.8rem; }             
       57 +#topbar button { background: transparent; border: 1px solid #8
          +796ab; color: #fff; padding: 5px 12px; }                      
       58 +#topbar button:hover { background: #2b374b; }                 
       59 +#topbar :focus-visible { outline-color: #9cc0ff; }            
       60  
       61 +/* ---------- Cards and page layout ---------- */             
       62 +.panel {                                                      
       63 +  background: var(--card); border: 1px solid var(--border); bo
          +rder-radius: var(--radius);                                   
       64 +  box-shadow: var(--shadow); padding: 20px 22px; margin-bottom
          +: 20px;                                                       
       65 +}                                                             
       66 +.page-head { display: flex; flex-wrap: wrap; align-items: cent
          +er; gap: 10px 16px; margin-bottom: 16px; }                    
       67 +.page-head h1, .page-head h2 { margin: 0; margin-right: auto; 
          +}                                                             
       68 +.count { color: var(--muted); font-weight: 500; font-size: 0.9
          +em; margin-left: 6px; }                                       
       69 +.back { display: inline-block; margin-bottom: 12px; }         
       70 +.note, .hint { color: var(--muted); font-size: 0.9rem; font-we
          +ight: normal; }                                               
       71 +                                                              
       72 +/* ---------- Forms ---------- */                             
       73 +label { display: block; font-weight: 600; margin: 0 0 5px; }  
       74 +input, textarea, select {                                     
       75 +  font: inherit; color: var(--text); width: 100%; padding: 8px
          + 10px;                                                        
       76 +  border: 1px solid #b6c0cc; border-radius: 6px; background: #
          +fff;                                                          
       77 +}                                                             
       78 +input:hover, textarea:hover, select:hover { border-color: #8f9
          +cad; }                                                        
       79 +input[readonly] { background: #f1f4f8; border-color: var(--bor
          +der); color: #2c3644; }                                       
       80 +select { width: auto; min-width: 240px; }                     
       81 +textarea { min-height: 76px; resize: vertical; }              
       82 +.field { margin-bottom: 16px; }                               
       83 +.grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0 
          +22px; }   /* the PO header: two columns */                    
       84 +                                                              
       85  /* Problems found by the server's checks, shown on the field i
           tself */
       37 -.invalid { border: 2px solid #c0392b !important; background: #
          -fff6f5; }                                                     
       38 -.field-error { color: #b3261e; font-size: 0.85em; margin-top: 
          -3px; }                                                        
       39 -.field-warning { color: #8a5a00; font-size: 0.9em; margin-top:
          - 6px; }                                                       
       86 +.invalid { border: 2px solid var(--danger) !important; backgro
          +und: #fff7f6; }                                               
       87 +.field-error { color: var(--danger); font-size: 0.86rem; margi
          +n-top: 4px; }                                                 
       88 +.field-warning { color: var(--warning-text); font-size: 0.9rem
          +; margin-top: 8px; }                                          
       89  
       41 -/* Banners */                                                 
       42 -.banner { padding: 10px 14px; border-radius: 5px; margin: 0 0 
          -12px; border: 1px solid; }                                    
       43 -.banner.info { background: #eef4fd; border-color: #b9d0f2; }  
       44 -.banner.success { background: #ecf7ee; border-color: #a9d8b2; 
          -}                                                             
       45 -.banner.warning { background: #fff7e6; border-color: #f0cf8a; 
          -}                                                             
       46 -.banner.error { background: #fdecea; border-color: #f0b4ae; co
          -lor: #7a1712; }                                               
       47 -.banner strong { display: block; }                            
       90 +/* ---------- Buttons: one primary per screen, secondary for t
          +he rest, danger for Reject ---------- */                      
       91 +button, a.button {                                            
       92 +  display: inline-flex; align-items: center; gap: 6px; font: i
          +nherit; font-weight: 600;                                     
       93 +  padding: 9px 18px; border-radius: 6px; border: 1px solid var
          +(--accent);                                                   
       94 +  background: var(--accent); color: #fff; cursor: pointer; tex
          +t-decoration: none; line-height: 1.2;                         
       95 +}                                                             
       96 +button:hover, a.button:hover { background: var(--accent-dark);
          + border-color: var(--accent-dark); color: #fff; }             
       97 +button.secondary { background: #fff; color: var(--accent); }  
       98 +button.secondary:hover { background: var(--accent-soft); color
          +: var(--accent-dark); }                                       
       99 +button.danger { background: var(--danger); border-color: var(-
          +-danger); }                                                   
      100 +button.danger:hover { background: var(--danger-dark); border-c
          +olor: var(--danger-dark); }                                   
      101 +button.small { padding: 4px 10px; font-size: 0.85rem; font-wei
          +ght: 500; }                                                   
      102 +button:disabled, button:disabled:hover { opacity: 0.6; cursor:
          + progress; }                                                  
      103 +.action-bar {                                                 
      104 +  display: flex; flex-wrap: wrap; align-items: center; gap: 10
          +px; justify-content: flex-end;                                
      105 +  border-top: 1px solid var(--border); padding-top: 14px; marg
          +in-top: 4px;                                                  
      106 +}                                                             
      107 +.actions { display: flex; flex-wrap: wrap; gap: 10px; align-it
          +ems: center; margin: 12px 0 0; }                              
      108  
       49 -/* Tables */                                                  
       50 -table { width: 100%; border-collapse: collapse; background: #f
          -ff; }                                                         
       51 -th, td { text-align: left; padding: 7px 8px; border-bottom: 1p
          -x solid #e3e6ea; vertical-align: top; }                       
       52 -th { font-size: 0.85em; color: #5b6573; font-weight: 600; }   
       53 -td.number, th.number { text-align: right; }                   
       54 -td input { min-width: 70px; }                                 
       55 -td.number input { text-align: right; }                        
       56 -.empty { color: #5b6573; padding: 12px 8px; }                 
      109 +/* ---------- Banners ---------- */                           
      110 +.banner { padding: 11px 14px; border-radius: 6px; margin: 0 0 
          +14px; border: 1px solid; border-left-width: 5px; }            
      111 +.banner.info { background: var(--accent-soft); border-color: #
          +bcd1f3; border-left-color: var(--accent); }                   
      112 +.banner.success { background: var(--success-soft); border-colo
          +r: #b5dcc0; border-left-color: var(--success-text); color: #0f
          +4f22; }                                                       
      113 +.banner.warning { background: var(--warning-soft); border-colo
          +r: #efd48d; border-left-color: #c58a00; color: #5c3b00; }     
      114 +.banner.error { background: var(--danger-soft); border-color: 
          +#f1b8b2; border-left-color: var(--danger); color: #7a1712; }  
      115 +.banner strong { display: block; margin-bottom: 2px; }        
      116  
       58 -/* Badges */                                                  
       59 -.badge { display: inline-block; padding: 2px 9px; border-radiu
          -s: 10px; font-size: 0.8em; font-weight: 600; vertical-align: m
          -iddle; margin-left: 6px; }                                    
       60 -.badge.DRAFT { background: #e7e9ed; color: #384252; }         
       61 -.badge.SUBMITTED { background: #fff1cc; color: #7a5300; }     
       62 -.badge.APPROVED { background: #d9f2df; color: #145a26; }      
       63 -.badge.REJECTED { background: #fbdcd9; color: #7a1712; }      
       64 -.badge.method { background: #e6eefb; color: #1f4f99; }        
       65 -.badge.method.manual { background: #f3e8ff; color: #5b2a8c; } 
       66 -.note { color: #5b6573; font-size: 0.9em; }                   
      117 +/* ---------- Tables ---------- */                            
      118 +.table-wrap { overflow-x: auto; border: 1px solid var(--border
          +); border-radius: var(--radius); background: #fff; }          
      119 +table { width: 100%; border-collapse: collapse; }             
      120 +th, td { text-align: left; padding: 9px 12px; border-bottom: 1
          +px solid #e6eaf0; vertical-align: middle; }                   
      121 +th { background: #f1f4f8; color: #3e4a5a; font-size: 0.82rem; 
          +font-weight: 700; text-transform: uppercase;                  
      122 +     letter-spacing: 0.02em; white-space: nowrap; }           
      123 +tbody tr:nth-child(even) td { background: var(--row-alt); }   
      124 +tbody tr:last-child td { border-bottom: 0; }                  
      125 +tr.clickable { cursor: pointer; }                             
      126 +tr.clickable:hover td { background: var(--accent-soft); }     
      127 +td.number, th.number { text-align: right; white-space: nowrap;
          + }                                                            
      128 +td.line-no { color: var(--muted); width: 2.5em; }             
      129 +#lines td { padding: 6px 8px; vertical-align: top; }          
      130 +#lines input { min-width: 80px; padding: 6px 8px; }           
      131 +#lines td.number input { text-align: right; }                 
      132 +#lines { min-width: 760px; }                                  
      133 +.empty { color: var(--muted); padding: 14px 12px; }           
      134 +                                                              
      135 +/* Empty states: what is missing and what to do about it */   
      136 +.empty-state { text-align: center; padding: 34px 20px; color: 
          +var(--muted); }                                               
      137 +.empty-state p { margin-bottom: 14px; font-size: 1rem; }      
      138 +                                                              
      139 +/* ---------- Status and extraction badges (the same in lists 
          +and on the PO page) ---------- */                             
      140 +.badge {                                                      
      141 +  display: inline-block; padding: 3px 10px; border-radius: 999
          +px; font-size: 0.78rem; font-weight: 700;                     
      142 +  vertical-align: middle; margin-left: 8px; white-space: nowra
          +p; border: 1px solid transparent;                             
      143 +}                                                             
      144 +td .badge { margin-left: 0; }                                 
      145 +.badge.DRAFT { background: #eceff3; color: #3a4554; border-col
          +or: #d5dbe3; }                                                
      146 +.badge.SUBMITTED { background: #fff1c7; color: #6e4700; border
          +-color: #f0d58a; }                                            
      147 +.badge.APPROVED { background: #dcf3e3; color: #12622b; border-
          +color: #aedcbc; }                                             
      148 +.badge.REJECTED { background: #fde2df; color: #8f1d14; border-
          +color: #f3b9b2; }                                             
      149 +.badge.method { background: #e9f0fc; color: #1a4f9c; border-co
          +lor: #c7d8f4; }                                               
      150 +.badge.method.manual { background: #f2eafc; color: #5a2d8c; bo
          +rder-color: #dccbf2; }                                        
      151 +                                                              
      152 +/* ---------- Upload: a large drop zone ---------- */         
      153 +.drop-zone {                                                  
      154 +  display: block; text-align: center; cursor: pointer; padding
          +: 44px 20px; margin-bottom: 16px;                             
      155 +  border: 2px dashed #9fb1c8; border-radius: var(--radius); ba
          +ckground: #f8fafd; font-weight: normal;                       
      156 +}                                                             
      157 +.drop-zone:hover, .drop-zone.dragover { border-color: var(--ac
          +cent); background: var(--accent-soft); }                      
      158 +.drop-zone:focus-within { outline: 3px solid var(--accent); ou
          +tline-offset: 2px; }                                          
      159 +.drop-zone .big { display: block; font-size: 1.12rem; font-wei
          +ght: 700; color: var(--text); margin-bottom: 4px; }           
      160 +.drop-zone.has-file { border-style: solid; border-color: var(-
          +-accent); background: #fff; }                                 
      161 +#file-info { display: block; margin-top: 10px; color: var(--te
          +xt); font-weight: 600; }                                      
      162 +                                                              
      163 +/* ---------- Narrower screens (tablets): one column, wrapping
          + bars ---------- */                                           
      164 +@media (max-width: 860px) {                                   
      165 +  main { padding: 18px 14px 40px; }                           
      166 +  .grid { grid-template-columns: 1fr; }                       
      167 +  #topbar { padding: 10px 14px; }                             
      168 +  #topbar .brand { width: 100%; }                             
      169 +  .action-bar { justify-content: flex-start; }                
      170 +  select { min-width: 0; width: 100%; }                       
      171 +}                                                             
⏺ Now the pages. Every existing id stays; the new ones are the count spans,
  drop-zone and file-info.

⏺ Write(static/index.html)
  ⎿  Added 11 lines, removed 7 lines
      12    <main>
      13      <p id="message" class="banner error" hidden></p>
      14  
      15 -    <section id="mine" hidden>                                 
      16 -      <div class="actions">                                    
      17 -        <h1>My POs</h1>                                        
      15 +    <section id="mine" class="panel" hidden>                   
      16 +      <div class="page-head">                                  
      17 +        <h1>My POs <span id="mine-count" class="count"></span><
         +/h1>                                                           
      18          <a id="upload-link" class="button" href="/upload.html">
          Upload a PO</a>
      19        </div>
      20        <div class="field">
     ...
      30        <div id="mine-list"></div>
      31      </section>
      32  
      33 -    <section id="waiting" hidden>                              
      34 -      <h1>Waiting for my decision</h1>                         
      33 +    <section id="waiting" class="panel" hidden>                
      34 +      <div class="page-head">                                  
      35 +        <h1>Waiting for my decision <span id="waiting-count" cl
         +ass="count"></span></h1>                                       
      36 +      </div>                                                   
      37        <div id="waiting-list"></div>
      38      </section>
      39  
      38 -    <section id="decided" hidden>                              
      39 -      <h2>Decided</h2>                                         
      40 +    <section id="decided" class="panel" hidden>                
      41 +      <div class="page-head">                                  
      42 +        <h2>Decided <span id="decided-count" class="count"></sp
         +an></h2>                                                       
      43 +      </div>                                                   
      44        <div id="decided-list"></div>
      45      </section>
      46    </main>

⏺ Write(static/upload.html)
  ⎿  Added 13 lines, removed 8 lines
      10  <body data-page="upload">
      11    <header id="topbar"></header>
      12    <main>
      13 -    <h1>Upload a PO</h1>                                       
      14 -    <p id="message" class="banner error" hidden></p>           
      13 +    <a class="back" href="/">&larr; Back to the list</a>       
      14      <form id="upload-form" class="panel">
      16 -      <div class="field">                                      
      17 -        <label for="file">PO file <span class="hint">PDF only, 
         -up to 5 MB</span></label>                                      
      18 -        <input id="file" name="file" type="file" accept=".pdf,a
         -pplication/pdf" required>                                      
      19 -      </div>                                                   
      15 +      <div class="page-head"><h1>Upload a PO</h1></div>        
      16 +      <p id="message" class="banner error" hidden></p>         
      17 +                                                               
      18 +      <label id="drop-zone" class="drop-zone" for="file">      
      19 +        <span class="big">Drop the PO PDF here, or click to cho
         +ose a file</span>                                              
      20 +        <span class="hint">PDF only, up to 5 MB</span>         
      21 +        <span id="file-info">No file chosen yet.</span>        
      22 +        <input id="file" name="file" type="file" accept=".pdf,a
         +pplication/pdf" class="visually-hidden" required>              
      23 +      </label>                                                 
      24 +                                                               
      25        <p class="note">We read the PO number, date, vendor, line
           items and total from the PDF for you.
      26          You can check and correct everything on the next page b
          efore submitting it for approval.</p>
      27        <p id="status" class="banner info" hidden></p>
      23 -      <div class="actions">                                    
      24 -        <button type="submit">Upload and read</button>         
      28 +      <div class="action-bar">                                 
      29          <a href="/">Cancel</a>
      30 +        <button type="submit">Upload and read</button>         
      31        </div>
      32      </form>
      33    </main>

⏺ Write(static/po.html)
  ⎿  Added 28 lines, removed 20 lines
      10  <body data-page="po">
      11    <header id="topbar"></header>
      12    <main>
      13 -    <p><a href="/">&larr; Back to the list</a></p>             
      14 -    <h1 id="title">Purchase Order</h1>                         
      13 +    <a class="back" href="/">&larr; Back to the list</a>       
      14 +    <div class="page-head">                                    
      15 +      <h1 id="title">Purchase Order</h1>                       
      16 +      <a id="pdf-link" target="_blank" rel="noopener" hidden>Op
         +en original PDF</a>                                            
      17 +    </div>                                                     
      18      <div id="banners"></div>
      19  
      20      <div id="po" hidden>
      21        <form id="po-form" class="panel" novalidate>
      22 +        <h2>PO details</h2>                                    
      23          <div class="grid">
      24            <div class="field">
      25              <label for="po_number">PO number</label>
     ...
      40          </div>
      41  
      42          <h2>Line items</h2>
      39 -        <table id="lines">                                     
      40 -          <thead>                                              
      41 -            <tr>                                               
      42 -              <th>#</th><th>SKU</th><th>Description</th>       
      43 -              <th class="number">Qty</th><th class="number">Uni
         -t price</th><th class="number">Line total</th><th></th>        
      44 -            </tr>                                              
      45 -          </thead>                                             
      46 -          <tbody></tbody>                                      
      47 -        </table>                                               
      43 +        <div class="table-wrap">                               
      44 +          <table id="lines">                                   
      45 +            <thead>                                            
      46 +              <tr>                                             
      47 +                <th>#</th><th>SKU</th><th>Description</th>     
      48 +                <th class="number">Qty</th><th class="number">U
         +nit price</th><th class="number">Line total</th><th></th>      
      49 +              </tr>                                            
      50 +            </thead>                                           
      51 +            <tbody></tbody>                                    
      52 +          </table>                                             
      53 +        </div>                                                 
      54          <div id="lines-message"></div>
      55          <div class="actions">
      56            <button id="add-line" type="button" class="secondary 
          small">+ Add line</button>
     ...
      63            <label for="comment">Comment <span class="hint">requi
          red if you reject</span></label>
      64            <textarea id="comment" data-field="reason"></textarea
          >
      65          </div>
      60 -        <div class="actions">                                  
      66 +        <div class="action-bar">                               
      67            <button id="save" type="button" class="secondary" hid
          den>Save changes</button>
      68 +          <button id="reject" type="button" class="danger" hidd
         +en>Reject</button>                                             
      69            <button id="submit" type="button" hidden>Submit for a
          pproval</button>
      70            <button id="approve" type="button" hidden>Approve</bu
          tton>
      64 -          <button id="reject" type="button" class="danger" hidd
         -en>Reject</button>                                             
      71          </div>
      72        </div>
      73  
      68 -      <p><a id="pdf-link" target="_blank" rel="noopener">Open o
         -riginal PDF</a></p>                                            
      69 -                                                               
      70 -      <h2>History</h2>                                         
      71 -      <table id="history">                                     
      72 -        <thead><tr><th>When (IST)</th><th>Who</th><th>What</th>
         -<th>Remark</th></tr></thead>                                   
      73 -        <tbody></tbody>                                        
      74 -      </table>                                                 
      74 +      <section class="panel">                                  
      75 +        <h2>History</h2>                                       
      76 +        <div class="table-wrap">                               
      77 +          <table id="history">                                 
      78 +            <thead><tr><th>When (IST)</th><th>Who</th><th>What<
         +/th><th>Remark</th></tr></thead>                               
      79 +            <tbody></tbody>                                    
      80 +          </table>                                             
      81 +        </div>                                                 
      82 +      </section>                                               
      83      </div>
      84    </main>
      85  </body>

⏺ Write(static/login.html)
  ⎿  Added 5 lines, removed 2 lines
       9  </head>
      10  <body data-page="login">
      11    <main class="narrow">
      12 -    <h1>PEP Brands · Purchase Orders</h1>                      
      12      <form id="login-form" class="panel">
      13 +      <h1>PEP Brands · Purchase Orders</h1>                    
      14 +      <p class="note">Log in to upload, check and approve purch
         +ase orders.</p>                                                
      15        <div class="field">
      16          <label for="username">Username</label>
      17          <input id="username" name="username" autocomplete="user
          name" required autofocus>
     ...
      21          <input id="password" name="password" type="password" au
          tocomplete="current-password" required>
      22        </div>
      23        <p id="message" class="banner error" hidden></p>
      23 -      <button type="submit">Log in</button>                    
      24 +      <div class="action-bar">                                 
      25 +        <button type="submit">Log in</button>                  
      26 +      </div>                                                   
      27      </form>
      28    </main>
      29  </body>

⏺ Bash(sed -i '' 's| class="visually-hidden" required>|
      class="visually-hidden">|' static/upload.html && grep -c
      'visually-hidden">' static/upload.html; grep -n "funct…)
  ⎿  1
     195:async function startPage() {
     196-  const me = await api("GET", "/api/me");
     … +19 lines (ctrl+o to expand)
  ⎿  Updated static/upload.html +1 -1
      19          <span class="big">Drop the PO PDF here, or click to cho
          ose a file</span>
      20          <span class="hint">PDF only, up to 5 MB</span>
      21          <span id="file-info">No file chosen yet.</span>
      22 -        <input id="file" name="file" type="file" accept=".pdf,a
         -pplication/pdf" class="visually-hidden" required>              
      22 +        <input id="file" name="file" type="file" accept=".pdf,a
         +pplication/pdf" class="visually-hidden">                       
      23        </label>
      24  
      25        <p class="note">We read the PO number, date, vendor, line
           items and total from the PDF for you.

⏺ Patching app.js section by section. Shared helpers come first: busy() swaps a
  button's label while its request runs, and formatBytes() uses integer maths
  only, so the no-float test still holds.

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  ok
     269:function poTable(pos, me, { showCreator = false, queue = false } =
      {}) {
     … +52 lines (ctrl+o to expand)
  ⎿  Updated static/app.js +26 -5
      111      detail ? el("strong", {}, title) : title, detail || null);
      112  }
      113  
      114 +/**                                                           
      115 + * While `work` runs, the button is disabled and says what is 
          +happening ("Saving..."), so a slow request                    
      116 + * (reading a PDF on Render takes a few seconds) can't be clic
          +ked twice.                                                    
      117 + */                                                           
      118 +async function busy(button, label, work) {                    
      119 +  const original = button.textContent;                        
      120 +  button.disabled = true;                                     
      121 +  button.textContent = label;                                 
      122 +  try {                                                       
      123 +    return await work();                                      
      124 +  } finally {                                                 
      125 +    button.disabled = false;                                  
      126 +    if (button.textContent === label) button.textContent = ori
          +ginal;                                                        
      127 +  }                                                           
      128 +}                                                             
      129 +                                                              
      130 +/** 2411724 -> "2.3 MB"; 48213 -> "48 KB". Integer maths only;
          + it is just for display. */                                   
      131 +function formatBytes(bytes) {                                 
      132 +  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(by
          +tes / 1024))} KB`;                                            
      133 +  const tenths = Math.round((bytes * 10) / (1024 * 1024));    
      134 +  return `${Math.floor(tenths / 10)}.${tenths % 10} MB`;      
      135 +}                                                             
      136 +                                                              
      137  function showMessage(id, text) {
      138    const box = byId(id);
      139    box.textContent = text;
     ...
      223      el("a", { href: "/", class: "brand" }, "PEP Brands · Purch
           ase Orders"),
      224      el("a", { href: "/" }, "PO list"),
      225      me.isCreator ? el("a", { href: "/upload.html" }, "Upload a
            PO") : null,
      203 -    el("span", { class: "who" }, `${me.username} (${roleLabel(
          -me)})`),                                                      
      226 +    el("span", { class: "who" }, me.username, el("span", { cla
          +ss: "role" }, roleLabel(me))),                                
      227      el("button", { type: "button", onclick: logout }, "Log out
           "),
      228    );
      229    return me;
     ...
      249    form.addEventListener("submit", async (event) => {
      250      event.preventDefault();
      251      showMessage("message", "");
     … +13 lines (ctrl+o to expand)

⏺ The lists next: empty states that say what to do, whole rows clickable (the
  PO-number link stays for keyboard users), and counts in the headings.

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  ok
     348:async function uploadPage() {
     349-  const me = await startPage();
     … +39 lines (ctrl+o to expand)
  ⎿  Updated static/app.js +35 -9
      265    return `/po.html?id=${encodeURIComponent(id)}`;
      266  }
      267  
      268 -/** A table of POs. In the approval queue, a PO the viewer cre
          -ated gets a note instead of a decision. */                    
      269 -function poTable(pos, me, { showCreator = false, queue = false
          - } = {}) {                                                    
      270 -  if (!pos.length) return el("p", { class: "panel empty" }, "N
          -othing here.");                                               
      268 +/** What a list shows when it has nothing in it: what is missi
          +ng, and what to do about it. */                               
      269 +function emptyState(text, action) {                           
      270 +  return el("div", { class: "empty-state" }, el("p", {}, text)
          +, action || null);                                            
      271 +}                                                             
      272 +                                                              
      273 +/**                                                           
      274 + * A table of POs. The whole row opens the PO; the PO number s
          +tays a real link for keyboard users.                          
      275 + * In the approval queue, a PO the viewer created gets a note 
          +instead of a decision.                                        
      276 + */                                                           
      277 +function poTable(pos, me, { showCreator = false, queue = false
          +, empty = "Nothing here." } = {}) {                           
      278 +  if (!pos.length) return typeof empty === "string" ? emptySta
          +te(empty) : empty;                                            
      279    const head = el("tr", {},
      280      el("th", {}, "PO number"), el("th", {}, "Vendor"), el("th"
           , {}, "PO date"),
      281      el("th", { class: "number" }, "PO total"), el("th", {}, "S
           tatus"),
      282      showCreator ? el("th", {}, "Created by") : null, el("th", 
           {}, "Last change (IST)"));
      275 -  const rows = pos.map((po) => el("tr", {},                   
      283 +  const open = (event, po) => {                               
      284 +    if (!event.target.closest("a")) location.href = poUrl(po.i
          +d);                                                           
      285 +  };                                                          
      286 +  const rows = pos.map((po) => el("tr", { class: "clickable", 
          +onclick: (event) => open(event, po) },                        
      287      el("td", {}, el("a", { href: poUrl(po.id) }, po.po_number 
           || "(no number yet)")),
      288      el("td", {}, po.vendor_name || "-"),
      289      el("td", {}, formatDate(po.po_date) || "-"),
     ...
      294          : null),
      295      showCreator ? el("td", {}, po.created_by_username) : null,
      296      el("td", {}, formatWhen(po.updated_at))));
      286 -  return el("table", {}, el("thead", {}, head), el("tbody", {}
          -, rows));                                                     
      297 +  return el("div", { class: "table-wrap" }, el("table", {}, el
          +("thead", {}, head), el("tbody", {}, rows)));                 
      298 +}                                                             
      299 +                                                              
      300 +function setCount(id, count) {                                
      301 +  byId(id).textContent = `(${count})`;                        
      302  }
      303  
     … +32 lines (ctrl+o to expand)

⏺ The upload page next: a drop zone (drag and drop, or click), the chosen file's
  name and size shown before upload, and "Reading the PDF..." on the button
  while it runs.

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  ok
     433:async function poPage() {
     434-  current.me = await startPage();
     … +25 lines (ctrl+o to expand)
  ⎿  Updated static/app.js +36 -6
      353      showMessage("message", "Only creators can upload POs.");
      354      return;
      355    }
      356 +  const input = byId("file");                                 
      357 +  const zone = byId("drop-zone");                             
      358 +                                                              
      359 +  // Show which file is chosen, and its size, before anything 
          +is sent.                                                      
      360 +  const showChosen = () => {                                  
      361 +    const file = input.files[0];                              
      362 +    byId("file-info").textContent = file ? `${file.name} (${fo
          +rmatBytes(file.size)})` : "No file chosen yet.";              
      363 +    zone.classList.toggle("has-file", Boolean(file));         
      364 +    showMessage("message", "");                               
      365 +  };                                                          
      366 +  input.addEventListener("change", showChosen);               
      367 +                                                              
      368 +  // Drag and drop onto the zone puts the file into the same f
          +ile input.                                                    
      369 +  for (const name of ["dragenter", "dragover"]) {             
      370 +    zone.addEventListener(name, (event) => { event.preventDefa
          +ult(); zone.classList.add("dragover"); });                    
      371 +  }                                                           
      372 +  for (const name of ["dragleave", "drop"]) zone.addEventListe
          +ner(name, () => zone.classList.remove("dragover"));           
      373 +  zone.addEventListener("drop", (event) => {                  
      374 +    event.preventDefault();                                   
      375 +    if (event.dataTransfer.files.length) {                    
      376 +      input.files = event.dataTransfer.files;                 
      377 +      showChosen();                                           
      378 +    }                                                         
      379 +  });                                                         
      380 +  // A file dropped next to the zone must not make the browser
          + leave the page to open it.                                   
      381 +  window.addEventListener("dragover", (event) => event.prevent
          +Default());                                                   
      382 +  window.addEventListener("drop", (event) => event.preventDefa
          +ult());                                                       
      383 +                                                              
      384    form.addEventListener("submit", async (event) => {
      385      event.preventDefault();
      386      showMessage("message", "");
      359 -    const file = byId("file").files[0];                       
      387 +    const file = input.files[0];                              
      388      if (!file) return showMessage("message", "Choose a PDF fil
           e first.");
      361 -    if (file.size > MAX_PDF_BYTES) return showMessage("message
          -", "That file is larger than 5 MB. Please choose a smaller PDF
          -.");                                                          
      389 +    if (!/\.pdf$/i.test(file.name) && file.type !== "applicati
          +on/pdf") {                                                    
      390 +      return showMessage("message", "That isn't a PDF file. Pl
          +ease choose the PO as a PDF.");                               
     … +23 lines (ctrl+o to expand)

⏺ API Error: Connection dropped (ECONNRESET)

❯ Your last run was cut off partway by an API credentials error on our side,    
  not by anything you did. Uncommitted changes are in the working tree:         
  app/extract.py, app/pos.py, scripts/make_fixtures.py, static/*,               
  tests/test_extract.py, and a new tests/fixtures/fixture_5_not_a_po.pdf.       
                                                                                
  Run git diff --stat, check which items from my last message are done and      
  which aren't, and finish the rest. The same constraints apply: no DB writes   
  or resets, no smoke scripts, CSP unchanged.                                   
                                                                                
  One more item. Arjun asked about a sign-up page, and we decided against it.   
  The brief specifies four fixed users, and self-service sign-up would let      
  anyone on the internet create accounts and upload files, or with a role       
  picker grant themselves approval rights, which is exactly the control gap the 
  brief is about. Add one line to the README under key decisions: no self       
  sign-up by design; accounts are created by an admin (scripts/init_db.py),     
  like an internal tool would do.                                               
                                                                                
  Then pytest, node --check, commit, and about 10 bullets on what changed       
  visually.                                                                     

⏺ Checking what's in the working tree before finishing:

  Ran 3 shell commands (ctrl+o to expand)

⏺ Making the PO-page changes:

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  ok
     node --check: OK
     0
  ⎿  Updated static/app.js +49 -28
      419    { key: "unit_price", label: "Unit price", number: true, form
           at: formatMoney },
      420    { key: "line_total", label: "Line total", number: true, form
           at: formatMoney },
      421  ];
      422 -const MANUAL_NOTE = "We couldn't read this PDF automatically. 
          -Please type the details in.";                                 
      422 +// Shown for a manual PO when the upload's own note ("couldn't
          + read", "doesn't look like a PO") is gone:                    
      423 +// the reason isn't stored, so these say only what is true in 
          +every case.                                                   
      424 +const MANUAL_EDIT_NOTE = "These details weren't filled in from
          + the PDF. Please type them in from the original PDF.";        
      425 +const MANUAL_READONLY_NOTE = "These details were typed in by h
          +and from the original PDF.";                                  
      426  const current = { me: null, po: null, busy: false };
      427  
      428  function poPath() {
     ...
      448    }
      449    byId("po-form").addEventListener("submit", (event) => event.
           preventDefault()); // Enter must not reload
      450    byId("add-line").addEventListener("click", () => {
      448 -    byId("lines").tBodies[0].append(lineRow({}, true));       
      451 +    const body = byId("lines").tBodies[0];                    
      452 +    body.querySelectorAll(".empty-row").forEach((row) => row.r
          +emove());                                                     
      453 +    body.append(lineRow({}, true));                           
      454      numberLines();
      455    });
      451 -  byId("save").addEventListener("click", () => run(save));    
      452 -  byId("submit").addEventListener("click", () => run(submit));
      453 -  byId("approve").addEventListener("click", () => run(approve)
          -);                                                            
      454 -  byId("reject").addEventListener("click", () => run(reject));
      456 +  byId("save").addEventListener("click", () => run(save, byId(
          +"save"), "Saving..."));                                       
      457 +  byId("submit").addEventListener("click", () => run(submit, b
          +yId("submit"), "Submitting..."));                             
      458 +  byId("approve").addEventListener("click", () => {           
      459 +    if (!window.confirm(`Approve PO ${current.po.po_number} fo
          +r ${formatMoney(current.po.document_total)}?`)) return;       
      460 +    run(approve, byId("approve"), "Approving...");            
      461 +  });                                                         
      462 +  byId("reject").addEventListener("click", () => {            
      463 +    if (!byId("comment").value.trim()) { // the server refuses
          + this too; saying so here saves a round trip                  
      464 +      showFailure(new ApiError(422, "Please say why you are re
          +jecting this PO.",                                            
      465 +        [{ field: "reason", level: "error", message: "A reason
          + is required to reject a PO." }]));                           
      466 +      return;                                                 
      467 +    }                                                         
      468 +    if (!window.confirm(`Reject PO ${current.po.po_number}?`))
          + return;                                                      
      469 +    run(reject, byId("reject"), "Rejecting...");              
      470 +  });                                                         
      471    renderPo();
     … +91 lines (ctrl+o to expand)

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  ok
     ......................................................................
     .. [ 89%]
     … +3 lines (ctrl+o to expand)
  ⎿  Updated tests/test_ui_static.py +15 -1
      114  def test_every_element_id_app_js_looks_up_exists_in_a_page():
      115      html = " ".join((STATIC / page).read_text() for page in PA
           GES)
      116      ids_in_html = set(re.findall(r'\bid="([^"]+)"', html))
      117 -    used = set(re.findall(r'byId\("([^"]+)"\)', APP_JS_CODE)) 
          -| set(re.findall(r'showMessage\("([^"]+)"', APP_JS_CODE))     
      117 +    used = (set(re.findall(r'byId\("([^"]+)"\)', APP_JS_CODE))
          + | set(re.findall(r'showMessage\("([^"]+)"', APP_JS_CODE))    
      118 +            | set(re.findall(r'setCount\("([^"]+)"', APP_JS_CO
          +DE)))                                                         
      119      assert used and used <= ids_in_html, sorted(used - ids_in_
           html)
      120  
      121  
     ...
      123      po_html = (STATIC / "po.html").read_text()
      124      fields = set(re.findall(r'data-field="([^"]+)"', po_html))
      125      assert {"po_number", "po_date", "vendor_name", "document_t
           otal", "reason"} <= fields
      126 +                                                              
      127 +                                                              
      128 +@needs_node                                                   
      129 +def test_file_sizes_are_shown_without_float_formatting():     
      130 +    assert run_js("[formatBytes(300), formatBytes(48213), form
          +atBytes(2411724), formatBytes(5 * 1024 * 1024)]") == \        
      131 +        ["1 KB", "47 KB", "2.3 MB", "5.0 MB"]                 
      132 +                                                              
      133 +                                                              
      134 +def test_upload_page_has_a_drop_zone_around_a_real_file_input(
          +):                                                            
      135 +    html = (STATIC / "upload.html").read_text()               
      136 +    zone = re.search(r'<label id="drop-zone"[^>]*for="file"[^>
          +]*>(.*?)</label>', html, re.S)                                
      137 +    assert zone and 'type="file"' in zone.group(1) and 'id="fi
          +le-info"' in zone.group(1)                                    
      138 +    assert "up to 5 MB" in zone.group(1)                      

⏺ 403 tests pass. Now updating docs/UI_TEST.md where the wording changed.
  Finding the affected lines first:

  Searched for 1 pattern (ctrl+o to expand)

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  ok
     2
  ⎿  Updated docs/UI_TEST.md +18 -7
      31  | A1 | Open the app. | You land on the login page. |
      32  | A2 | Log in as `creator1` with a wrong password. | Red messag
          e "Wrong username or password." |
      33  | A3 | Log in as `nobody` with any password. | The same message
          , word for word. |
      34 -| A4 | Log in as `creator1` properly. | "My POs" (empty). The t
         -op bar shows `creator1 (Creator)` and an "Upload a PO" link. Th
         -ere is no "Waiting for my decision" section. |                 
      34 +| A4 | Log in as `creator1` properly. | "My POs (0)" with the e
         +mpty state "No POs yet. Upload your first PO." and an **Upload 
         +a PO** button. The dark top bar shows the app name, `creator1` 
         +with a "Creator" chip, "Upload a PO" and **Log out**. There is 
         +no "Waiting for my decision" section. |                        
      35  
      36  ## B. creator1: a clean digital PO (sample 1)
      37  
      38  | # | Do | Expect |
      39  |---|---|---|
      40 -| B1 | Upload a PO → choose `sample_1_digital.pdf` → Upload and
         - read. | The PO page opens. Blue note "Filled in from the PDF's
         - text layer…". Badges **Draft** and **Read from the PDF**. |   
      40 +| B1 | Upload a PO → drag `sample_1_digital.pdf` onto the dashe
         +d drop zone (or click it and choose the file) → **Upload and re
         +ad**. | Before uploading, the zone shows `sample_1_digital.pdf 
         +(43 KB)`. While it works, the button reads "Reading the PDF..."
         + and can't be clicked again. Then the PO page opens. Blue note 
         +"Filled in from the PDF's text layer…". Badges **Draft** and **
         +Read from the PDF**. |                                         
      41  | B2 | Check the header. | PO number `PO-2026-001`, date `15-11
          -2026`, vendor `ABC Industries`, total `₹2,54,200.00`. |
      42  | B3 | Check the line items. | 5 rows. Row 4 is `MC-027`, "Coff
          ee Body Scrub with Arabica Extract and Walnut Shell 250g" (the 
          wrapped line is joined), qty `150`, `₹210.00`, `₹31,500.00`. No
           red fields. "The line totals add up to ₹2,54,200.00, which mat
          ches the PO total." |
      43  | B4 | Click **Open original PDF**. | The PDF opens in a new ta
          b. |
      44 -| B5 | Click **Save changes** without changing anything. | Gree
         -n "Saved." All values unchanged. |                             
      44 +| B5 | Click **Save changes** without changing anything. | The 
         +button reads "Saving..." for a moment, then green "Saved." All 
         +values unchanged. |                                            
      45  | B6 | History table. | One row: you, "Uploaded", "Uploaded sam
          ple_1_digital.pdf, read from its text layer", with today's time
           in IST. |
      46  | B7 | Back to the list. | PO-2026-001 shown as **Draft**. |
      47  
     ...
      85  |---|---|---|
      86  | F1 | Home. | "My POs" is empty. creator1's POs are not listed
          . |
      87  | F2 | Paste creator1's PO page address (e.g. `/po.html?id=1`) 
          into the address bar. | Red "PO not found." (the same answer as
           for a PO that doesn't exist). |
      88 -| F3 | Upload `sample_4_garbled.pdf`. | Yellow banner "We could
         -n't read this PDF automatically. Please type the details in.", 
         -with the detail that it looks like a scanned page. Badge **Type
         -d in by hand**. All four header fields are empty and red. Under
         - the table: "Line items not checked". |                        
      88 +| F3 | Upload `sample_4_garbled.pdf`. Then reload the page. | Y
         +ellow banner "We couldn't read this PDF automatically. Please t
         +ype the details in.", with the detail that it looks like a scan
         +ned page. After the reload it says "These details weren't fille
         +d in from the PDF. Please type them in from the original PDF." 
         +Badge **Typed in by hand**. All four header fields are empty an
         +d red. Under the table: "Line items not checked". |            
      89  | F4 | **Open original PDF** and type the details from it: PO n
          umber `PO-2026-005`, date `22/11/2026`, vendor `Green Leaf Natu
          rals`, total `Rs. 1,91,400.00`. Add 4 lines: `HY-305` Niacinami
          de Face Toner 150ml, `600`, `88`, `52,800`; `HY-311` Ceramide M
          oisturiser 50g, `450`, `132`, `59,400`; `MC-042` Coffee Lip Bal
          m 4.5g, `1,200`, `28.50`, `34,200`; `HY-320` Hyaluronic Sheet M
          ask 25ml, `1,000`, `45`, `45,000`. Then **Save changes**. | Sav
          ed. No red. Date `22-11-2026`. The line totals add up to ₹1,91,
          400.00 and match. |
      90  | F5 | **Submit for approval**. | Waiting for approval, read-on
          ly. |
      91  
     ...
       95  
       96  | # | Do | Expect |
       97  |---|---|---|
       98 -| G1 | Home. | No "My POs" and no upload link. "Waiting for my
          - decision" lists PO-2026-003 (creator1) and PO-2026-005 (creat
          -or2), with a "Created by" column. Drafts are not listed. |    
       98 +| G1 | Home. | No "My POs" and no upload link. Rows have zebra
          + stripes and highlight on hover; clicking anywhere on a row op
          +ens the PO. "Waiting for my decision (2)" lists PO-2026-003 (c
          +reator1) and PO-2026-005 (creator2), with a "Created by" colum
          +n. Drafts are not listed. |                                   
       99  | G2 | Open PO-2026-003. | Read-only form, a comment box, **Ap
           prove** and **Reject**. No Save or Submit. |
      100  | G3 | Click **Reject** with the comment empty (or only spaces
           ). | Red on the comment box: "A reason is required to reject a
            PO." Nothing changes. |
      101  | G4 | Comment `Total was changed from 1,42,500. Confirm with 
           the vendor.` → **Reject** → OK. | "Rejected. The creator can n
           ow fix it and resubmit." Badge **Rejected**. |
      102 -| G5 | Open PO-2026-005 → **Approve** → OK (the confirm shows 
          -the PO number and ₹1,91,400.00). | "Approved." A green banner 
          -"Approved by approver1 on …". Read-only, no buttons. |        
      102 +| G5 | Open PO-2026-005 → **Approve** → OK (the confirm shows 
          +the PO number and ₹1,91,400.00). | Its banner says "These deta
          +ils were typed in by hand from the original PDF." The button r
          +eads "Approving..." for a moment, then "Approved." A green ban
          +ner "Approved by approver1 on …". Read-only, no buttons. |    
      103  | G6 | Home. | Both POs are now under "Decided". |
      104  
     … +32 lines (ctrl+o to expand)

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  ok
     135:- **No self sign-up, by design.** Accounts are created by an admin
      (`scripts
     … +2 lines (ctrl+o to expand)
  ⎿  Updated README.md +11 -2
      26    reviewer uploaded it, that 409 is the duplicate check working
          .
      27  - **Our own test POs** are in [`tests/fixtures/`](tests/fixture
          s) (made by `scripts/make_fixtures.py`). They
      28    cover `Order No.` and `Purchase Order No.` labels, `15/11/202
          6` and `05.11.2026`, `Rs. 124500` and
      29 -  `124,500`, `Total Amount`, a wrapped description, a line-math
         -s error, no line items, and a `Sr.` column.                    
      29 +  `124,500`, `Total Amount`, a wrapped description, a line-math
         +s error, no line items, a `Sr.` column, and a                  
      30 +  CV (a readable PDF that isn't a PO).                         
      31  - **Tests:**
      31 -  - 395 pytest tests, including a 96-case user × status × actio
         -n matrix;                                                      
      32 +  - 403 pytest tests, including a 96-case user × status × actio
         +n matrix;                                                      
      33    - `scripts/smoke_permissions.py`: 70 cases over real HTTP, in
          cluding two approvals at the same moment;
      34    - a click-by-click browser test in [`docs/UI_TEST.md`](docs/U
          I_TEST.md).
      35  
     ...
      86  sample_4 has enough text to pass a "how much?" test. It fails b
          ecause its text doesn't make sense. Its page is
      87  a full-page image (1653×2338 px), so the reason recorded is "sc
          anned".
      88  
      89 +Text that is readable but isn't a PO (a CV, a letter) gets a di
         +fferent note: "This PDF's text doesn't look like               
      90 +a purchase order…". It gets that note when it has fewer than 2 
         +anchor words, or when no PO field at all can be                
      91 +found. A CV can contain "Date of birth" and "Total experience".
         + Either way the result is a manual DRAFT to type               
      92 +into.                                                          
      93 +                                                               
      94  **How OCR would be added:** only when the gate fails. It needs 
          a Docker deploy with Tesseract, since
      95  Render's native runtime can't install it. Render each page at 3
          00 dpi (pypdfium2 comes with pdfplumber),
      96  deskew, OCR, then pass the text through the same gate, parser a
          nd checks, marked `extraction_method = ocr`.
     ...
      132  python-multipart, psycopg 3 with psycopg_pool, bcrypt, supabas
           e (Storage only), pdfplumber and python-dotenv.
      133  Tests only: pytest and fpdf2.
      134  
      135 +- **No self sign-up, by design.** Accounts are created by an a
          +dmin (`scripts/init_db.py`), as an internal                   
      136 +  tool would do. Open sign-up would let anyone on the internet
          + upload files, or, with a role picker, give                   
      137 +  themselves approval rights: the very control gap the brief i
          +s about.                                                      
      138  - **Real logout.** The signed cookie holds only the user id an
           d `session_version`. Logout increments the
      139    version (`app/auth.py:75`), so every earlier cookie dies, co
           pies included, on every device.
      140  - **Atomic decisions.** `SELECT … FOR UPDATE`, then `check()`,
            then `UPDATE … WHERE status = <checked
  ⎿  Updated docs/UI_TEST.md +2 -2
      13     On Render's free tier the first page can take up to a minute
           while the service wakes up.
      14  3. Use two browser windows: a normal one and a private one, so 
          two users can be logged in at once.
      15  4. Logins: `creator1`, `creator2`, `approver1`, `lead1`. Every 
          password is the `SEED_PASSWORD` value.
      16 -5. Files: `samples/sample_1..4_*.pdf` and `tests/fixtures/fixtu
         -re_1..4_*.pdf` (regenerate the fixtures with                   
      16 +5. Files: `samples/sample_1..4_*.pdf` and `tests/fixtures/fixtu
         +re_1..5_*.pdf` (regenerate the fixtures with                   
      17     `.venv/bin/python scripts/make_fixtures.py`).
      18  
      19  Throughout:
     ...
      37  
      38  | # | Do | Expect |
      39  |---|---|---|
      40 -| B1 | Upload a PO → drag `sample_1_digital.pdf` onto the dashe
         -d drop zone (or click it and choose the file) → **Upload and re
         -ad**. | Before uploading, the zone shows `sample_1_digital.pdf 
         -(43 KB)`. While it works, the button reads "Reading the PDF..."
         - and can't be clicked again. Then the PO page opens. Blue note 
         -"Filled in from the PDF's text layer…". Badges **Draft** and **
         -Read from the PDF**. |                                         
      40 +| B1 | Upload a PO → drag `sample_1_digital.pdf` onto the dashe
         +d drop zone (or click it and choose the file) → **Upload and re
         +ad**. | Before uploading, the zone shows `sample_1_digital.pdf 
         +(42 KB)`. While it works, the button reads "Reading the PDF..."
         + and can't be clicked again. Then the PO page opens. Blue note 
         +"Filled in from the PDF's text layer…". Badges **Draft** and **
         +Read from the PDF**. |                                         
      41  | B2 | Check the header. | PO number `PO-2026-001`, date `15-11
          -2026`, vendor `ABC Industries`, total `₹2,54,200.00`. |
      42  | B3 | Check the line items. | 5 rows. Row 4 is `MC-027`, "Coff
          ee Body Scrub with Arabica Extract and Walnut Shell 250g" (the 
          wrapped line is joined), qty `150`, `₹210.00`, `₹31,500.00`. No
           red fields. "The line totals add up to ₹2,54,200.00, which mat
          ches the PO total." |
      43  | B4 | Click **Open original PDF**. | The PDF opens in a new ta
          b. |

⏺ All 403 tests pass and node --check passes. Adding to pos.py has moved some
  lines, so I'm re-checking every file:line reference in the README:

  Ran 1 shell command (ctrl+o to expand)

⏺ Bash(grep -n '`app/pos.py:253`, `:504`, `:527`\|(`app/pos.py:481`)' README.md
      | cut -c1-60; sed -i '' 's/`app\/pos.py:253`, `:504`,
      `:527`/`app\/pos.py:253`, `:509`,…)
  ⎿  118:| 422 | Unreadable value (each field named), failing che
     141:  status>` (`app/pos.py:481`), with the history row in t
     2
     … +18 lines (ctrl+o to expand)
  ⎿  Updated README.md +2 -2
      115  | 403 | You can see the PO but the action isn't yours: a non-a
           pprover deciding, your own PO, an approver editing, a non-crea
           tor uploading | `app/permissions.py:66`, `:70`, `:78`, `:54` |
      116  | 404 | You may not see the PO, or it doesn't exist (the same 
           message) | `app/permissions.py:47` |
      117  | 409 | Wrong status (edit while SUBMITTED, a second approve);
            duplicate PO number | `app/permissions.py:72`, `:82`; `app/po
           s.py:363`; `db/schema.sql:36` |
      118 -| 422 | Unreadable value (each field named), failing checks on
          - submit, blank reject reason | `app/pos.py:253`, `:504`, `:527
          -` |                                                           
      118 +| 422 | Unreadable value (each field named), failing checks on
          + submit, blank reject reason | `app/pos.py:253`, `:509`, `:532
          +` |                                                           
      119  
      120  - **All authorization rules are in `app/permissions.py`**: `ch
           eck()` at `:61`, and the brief's status table
      121    as `TRANSITIONS` at `:22`.
     ...
      138  - **Real logout.** The signed cookie holds only the user id an
           d `session_version`. Logout increments the
      139    version (`app/auth.py:75`), so every earlier cookie dies, co
           pies included, on every device.
      140  - **Atomic decisions.** `SELECT … FOR UPDATE`, then `check()`,
            then `UPDATE … WHERE status = <checked
      141 -  status>` (`app/pos.py:481`), with the history row in the sam
          -e transaction. Two simultaneous approves give                 
      141 +  status>` (`app/pos.py:486`), with the history row in the sam
          +e transaction. Two simultaneous approves give                 
      142    one 200 and one 409.
      143  - **Money.** `Decimal` / `NUMERIC`, and strings in JSON both w
           ays (FastAPI would send floats). The page only
      144    formats text (₹1,24,500.00). "Within ₹1" includes ₹1.00.
  ⎿  Updated docs/PLAN.md +6 -2
      293    - at least 80% of them ordinary (ASCII letters, digits, punc
           tuation, or ₹),
      294    - at least 2 of the PO/Order, Date and Total word groups.
      295    Otherwise the result is `manual` with every field empty. If 
           an image also covers at least half the page,
      296 -  the reason is "scanned". The user always sees the same simpl
          -e note: "We couldn't read this PDF                            
      297 -  automatically. Please type the details in."                 
      296 +  the reason is "scanned". The user sees the simple note: "We 
          +couldn't read this PDF automatically. Please                  
      297 +  type the details in."                                       
      298 +- **Readable but not a PO** (e.g. a CV) has its own note: "Thi
          +s PDF's text doesn't look like a purchase                     
      299 +  order…". This applies when there are fewer than 2 anchor wor
          +ds, or none of the fields is found. It is still               
      300 +  a manual DRAFT. The reason isn't stored, so a later visit to
          + a manual PO shows a neutral note                             
      301 +  (`static/app.js`).                                          
      302  - **Header fields** are found by label regexes over `extract_t
           ext()` lines:
      303    - PO number: `PO Number`, `P.O. #`, `PO No.`, `Order No.`, `
           Purchase Order No.`. The value is one
      304      token containing a digit.

⏺ The README references are fixed, the change is noted in PLAN.md, and the
  secret scan is clean. Final test run, then the commit:
  Ran 1 shell command (ctrl+o to expand)

⏺ Everything from both messages is finished and committed as b214593. All 403
  tests pass and node --check is clean. Per your constraints, I made no DB
  writes or resets and ran no smoke scripts, and the CSP is unchanged. I haven't
  seen the result in a browser, so Arjun's pass on the live app is the visual
  check.

  What the interrupted run had left undone:
  - The PO page's busy buttons and banners.
  - The PDF link. The new page HTML hid it by default and nothing showed it
    again, so it would never have appeared.
  - The UI tests, UI_TEST.md and the README.

  The not-a-PO fix, the stylesheet, the pages and the rest of app.js were
  already in the working tree.

  The misleading message
  - A readable PDF that isn't a PO now gets: "This PDF's text doesn't look like
    a purchase order. No PO number, date or total was found. Check you picked
    the right file, or type the details in." It still creates a manual DRAFT.
  - One addition beyond your rule: the same message also applies when the PO
    words are there but no field at all is found. Without that, a CV with "Date
    of birth" and "Total experience" passes the 2-word test and says "Filled in
    from the PDF" with every field empty. The new fixture is a CV made with
    fpdf2, and it covers exactly that case.
  - One test expectation changed: a Phase 4 test asserted that readable
    Lorem-ipsum text was "garbled", which was the bug itself.
  - Revisiting a manual PO: the reason isn't stored, and storing it would need a
    DB column, so no writes this phase. Later visits now show "These details
    weren't filled in from the PDF. Please type them in from the original PDF."
    That's true for both cases; the old "couldn't read" wording would have been
    wrong for a CV.

  The README now says there's no self sign-up by design: accounts are created by
  an admin through scripts/init_db.py.

  What changed visually
  1. Top bar on every logged-in page: app name, navigation, the username with a
     role chip ("Creator", "Approver", "Creator and Approver"), and Log out.
  2. Cards and colours: content sits in white cards with even spacing on a light
     grey page, in the system font, with blue as the only accent.
  3. Status badges in lists and on the PO page: Draft grey, Waiting for approval
     amber, Approved green, Rejected red.
  4. Tables: uppercase grey headers, zebra rows, right-aligned money and
     quantities. Whole rows are clickable, with a hover highlight, and section
     headings show counts, e.g. "Waiting for my decision (2)".
  5. Empty states: "No POs yet. Upload your first PO." with an Upload button,
     "Nothing is waiting for your decision.", and "No line items yet…" on an
     editable PO.
  6. Upload drop zone: a large dashed area you can drag a file onto or click. It
     shows "name (42 KB)" before anything is sent, and refuses non-PDFs and
     files over 5 MB at once.
  7. Busy buttons: "Reading the PDF...", "Saving...", "Submitting...",
     "Approving...", "Rejecting...", "Logging in...", with every other button
     disabled meanwhile. The approve and reject confirmations now come before
     the busy label.
  8. PO page layout: the header fields are in two columns, check messages stay
     under their fields, and "Open original PDF" is next to the title. The
     action buttons sit together in one bar: Save outlined, Submit and Approve
     solid blue, Reject red.
  9. Keyboard: a clear blue focus ring on every control, including the drop
     zone.
  10. Tablet width: below 860 px the header grid becomes one column, the top bar
      wraps, and the line-items table scrolls sideways instead of squashing.

  docs/UI_TEST.md now covers the new wording, a J5 step for the not-a-PO
  fixture, and an M0 section for layout and keyboard checks.

❯ Pushed the UI polish; Render deployed it. The app is live at                  
  https://two3je0147-mcaffeine-fde.onrender.com.                                
                                                                                
  My own spot checks against it, all as expected:                               
  - /health → 200 in 0.8 s                                                      
  - CSP and nosniff headers present on /                                        
  - anonymous /api/me, /api/pos, /api/pos/1, /api/pos/1/pdf and POST approve    
  all → 401                                                                     
  - /.env and /app/main.py → 404                                                
  - the deployed app.js has the new wording                                     
  - the login Set-Cookie has HttpOnly, Secure, SameSite=Lax and Max-Age=28800   
  - a wrong password → 401 with the generic message                             
                                                                                
  Phase 8: production check, against the live URL. Writing to the DB is allowed 
  again in this phase; the live app and .env share one Supabase project, and    
  Arjun isn't testing right now.                                                
  1. scripts/smoke_auth.py and scripts/smoke_permissions.py against the live    
  URL. Show both tables.                                                        
  2. Upload through the live API as creator1:                                   
     - sample_1: extracted values match the expected ones                       
     - sample_3: 409 duplicate, nothing stored                                  
     - sample_2: the document_total issue                                       
     - sample_4: manual                                                         
     - fixture_5_not_a_po: the not-a-PO note                                    
     - a 6 MB file: 413                                                         
     - a renamed .txt: 415                                                      
       Then, as creator1, open the sample_1 PDF via /pdf and follow the signed  
  URL (it serves the PDF). The object's public URL with no token is denied.     
  creator2 asking for that PDF gets 404.                                        
  3. Time a few typical calls (login, list, get PO, upload sample_1) so the     
  README can state realistic latency.                                           
  4. Then reset the live DB and bucket to just the four users.                  
     - Arjun uploaded a personal CV earlier while testing, so confirm the       
  bucket is empty afterwards.                                                   
  5. Fill in the README placeholders:                                           
     - <LIVE_URL> becomes https://two3je0147-mcaffeine-fde.onrender.com         
     - <PASSWORD> becomes PoDemo2026, the demo password for all four users,     
  deliberately public as the brief requires                                     
     - Inline autocomplete becomes "No"                                         
       Also mark the Render items as done in PLAN.md's checklist.               
  6. Commit, and keep the reply short: the tables, the timings, and anything    
  that differed between live and local.                                         

⏺ Re-reading both files first, as the phase start requires, then checking the
  live DB's state before anything writes to it:

  Ran 2 shell commands (ctrl+o to expand)

⏺ The live DB is clean and the app is awake. Running both smoke scripts against
  the live URL:

  Ran 3 shell commands (ctrl+o to expand)

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  ok
     no placeholders left in README
     21
  ⎿  Updated README.md +14 -7
       8  
       9  ## 1. Live app and test logins
      10  
      11 -**Live URL:** <LIVE_URL>. This is Render's free tier, so the fi
         -rst request after idle can take 30–60 s.                       
      11 +The password is a demo password, public on purpose: the brief a
         +sks for the logins.                                            
      12 +                                                               
      13 +**Live URL:** https://two3je0147-mcaffeine-fde.onrender.com. Th
         +is is Render's free tier, so the first request after idle      
      14 +can take 30–60 s.                                              
      15 +                                                               
      16 +Measured from India against the awake live app: `/health` 0.8 s
         +, PO list 1.2 s, opening a PO 1.4 s, login 2.4 s               
      17 +(bcrypt on Render's small shared CPU), and upload with PDF read
         +ing 2.3–3.1 s. The database is in Tokyo.                       
      18  
      19  | Username | Role | Password |
      20  |---|---|---|
      15 -| creator1 | Creator | <PASSWORD> |                            
      16 -| creator2 | Creator | <PASSWORD> |                            
      17 -| approver1 | Approver | <PASSWORD> |                          
      18 -| lead1 | Creator + Approver | <PASSWORD> |                    
      21 +| creator1 | Creator | PoDemo2026 |                            
      22 +| creator2 | Creator | PoDemo2026 |                            
      23 +| approver1 | Approver | PoDemo2026 |                          
      24 +| lead1 | Creator + Approver | PoDemo2026 |                    
      25  
      26  ## 2. What works
      27  
     ...
      36    CV (a readable PDF that isn't a PO).
      37  - **Tests:**
      38    - 403 pytest tests, including a 96-case user × status × actio
          n matrix;
      33 -  - `scripts/smoke_permissions.py`: 70 cases over real HTTP, in
         -cluding two approvals at the same moment;                      
      39 +  - `scripts/smoke_permissions.py`: 70 cases over real HTTP, in
         +cluding two approvals at the same moment. All 70               
      40 +    pass against the live URL too;                             
      41    - a click-by-click browser test in [`docs/UI_TEST.md`](docs/U
          I_TEST.md).
      42  
      43  ## 3. Run it locally
     ...
      198    which also reviewed each phase and pushed to GitHub. Arjun m
           ade the account, secret and scope decisions. The
      199    build session's first message says this.
      200  - Claude Code has no share link.
      194 -- Inline autocomplete: <YES/NO>                               
      201 +- Inline autocomplete: No                                     
  ⎿  Updated docs/PLAN.md +18 -18
      47  ## 1. Definition of done
      48  
      49  ### Core A (25)
      50 -- [ ] **Login (4):** username + password, bcrypt. Seed four use
         -rs: creator1, creator2 (Creator), approver1                    
      50 +- [x] **Login (4):** username + password, bcrypt. Seed four use
         +rs: creator1, creator2 (Creator), approver1                    
      51    (Approver), lead1 (Creator + Approver). Logins in the README.
      52  - [x] **Server-side role and own-data checks (9):**
      53    - No session -> 401.
     ...
      65    Shown on the PO page. Append-only.
      66  
      67  ### Core B (20)
      68 -- [ ] **Public URL + hosted DB (6):** Render + Supabase Postgre
         -s. `UNIQUE (po_number)` in the database.                       
      68 +- [x] **Public URL + hosted DB (6):** Render + Supabase Postgre
         +s. `UNIQUE (po_number)` in the database.                       
      69  - [x] **Object storage (4):** PDFs in Supabase Storage, not on 
          the server's disk. The PDF reopens from the
      70    PO page. Private bucket + signed URLs (bonus).
      71  - [x] **Health, errors, logs (4):** `/health` returns 200 only 
          when the DB answers, 503 otherwise. Users
      72    never see a stack trace. Errors are logged with a timestamp, 
          message and error id to stdout (Render logs).
      73  - [x] **Secrets (2):** env vars only. `.env.example` has names 
          only. Clean git history.
      74 -- [ ] **Request journey (4):** README: browser -> API -> storag
         -e -> DB -> response, plus a diagram.                           
      74 +- [x] **Request journey (4):** README: browser -> API -> storag
         +e -> DB -> response, plus a diagram.                           
      75  
      76  ### Part 1 (15)
      77  - [x] **L1 (8):**
     ...
      104  - [ ] OCR (optional): not attempted. The README explains how w
           e would add it.
      105  
      106  ### README (5)
      107 -- [ ] Name + admission number at the top.                     
      108 -- [ ] Live URL + logins.                                      
      109 -- [ ] Which Part 1 levels work.                               
      110 -- [ ] How to run locally.                                     
      111 -- [ ] Diagram + request journey.                              
      112 -- [ ] How a readable PDF is told from an unreadable one, plus 
          -the OCR plan.                                                 
      113 -- [ ] The 401/403/404 choices and where each check lives.     
      114 -- [ ] Key decisions + libraries.                              
      115 -- [ ] Known limitations + next steps.                         
      107 +- [x] Name + admission number at the top.                     
      108 +- [x] Live URL + logins.                                      
      109 +- [x] Which Part 1 levels work.                               
      110 +- [x] How to run locally.                                     
      111 +- [x] Diagram + request journey.                              
     … +36 lines (ctrl+o to expand)

⏺ Checking the top of the README reads correctly after the edits:

  Ran 1 shell command (ctrl+o to expand)

⏺ The password note reads better next to the table than above the URL. Moving
  it, then the tests and the commit:

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  ## 1. Live app and test logins

     **Live URL:** https://two3je0147-mcaffeine-fde.onrender.com. This is R
     … +22 lines (ctrl+o to expand)
  ⎿  Updated README.md +2 -2
       8  
       9  ## 1. Live app and test logins
      10  
      11 -The password is a demo password, public on purpose: the brief a
         -sks for the logins.                                            
      12 -                                                               
      11  **Live URL:** https://two3je0147-mcaffeine-fde.onrender.com. Th
          is is Render's free tier, so the first request after idle
      12  can take 30–60 s.
      13  
     ...
      21  | approver1 | Approver | PoDemo2026 |
      22  | lead1 | Creator + Approver | PoDemo2026 |
      23  
      24 +The password is a demo password, public on purpose: the brief a
         +sks for the logins.                                            
      25 +                                                               
      26  ## 2. What works
      27  
      28  - **Core A and Core B** are complete.

⏺ I deleted the smoke_permissions output file before printing its full table,
  and you asked to see both tables. Re-running it against the live app, then
  resetting and re-checking as before:

  Ran 1 shell command (ctrl+o to expand)

⏺ The app checks out on the live URL. Both smoke scripts pass, all 11 upload and
  PDF checks pass, and the live DB and bucket are back to just the four users,
  with the bucket fully empty so Arjun's CV is gone. The README has the live
  URL, the demo password (which logs in all four live accounts) and "Inline
  autocomplete: No", and PLAN.md marks the Render items done. Committed as
  8f1f048.

  smoke_auth (live): 12/12

  ┌────────────────────────────────────────────────────────────────┬────────┐
  │                              Case                              │ Result │
  ├────────────────────────────────────────────────────────────────┼────────┤
  │ creator1, creator2, approver1, lead1 log in; /me shows the     │ PASS   │
  │ right roles                                                    │ ×4     │
  ├────────────────────────────────────────────────────────────────┼────────┤
  │ Wrong password and unknown user get the same 401 and body      │ PASS   │
  ├────────────────────────────────────────────────────────────────┼────────┤
  │ /me with no cookie → 401                                       │ PASS   │
  ├────────────────────────────────────────────────────────────────┼────────┤
  │ /me with a tampered cookie (other user's id; one signature     │ PASS   │
  │ character changed) → 401                                       │ ×2     │
  ├────────────────────────────────────────────────────────────────┼────────┤
  │ Logout → 204, then /me → 401                                   │ PASS   │
  ├────────────────────────────────────────────────────────────────┼────────┤
  │ Cookie copied before logout, replayed after → 401              │ PASS   │
  ├────────────────────────────────────────────────────────────────┼────────┤
  │ The same user's other browser after logout → 401               │ PASS   │
  ├────────────────────────────────────────────────────────────────┼────────┤
  │ A stale cookie's logout leaves newer sessions alone            │ PASS   │
  └────────────────────────────────────────────────────────────────┴────────┘

  smoke_permissions (live): 70/70

  ┌──────────────────────────────────────────────────────────────────┬───────┐
  │                              Group                               │ Cases │
  ├──────────────────────────────────────────────────────────────────┼───────┤
  │ Four logins; no cookie → 401 on all 9 protected routes           │ 13    │
  ├──────────────────────────────────────────────────────────────────┼───────┤
  │ creator2 GET / PUT / submit on creator1's PO, and PUT with       │ 4     │
  │ broken JSON → 404                                                │       │
  ├──────────────────────────────────────────────────────────────────┼───────┤
  │ approver1 approves a DRAFT → 404; creator1 approves own → 403    │ 2     │
  ├──────────────────────────────────────────────────────────────────┼───────┤
  │ Unreadable date + total on PUT → 422, both fields named          │ 1     │
  ├──────────────────────────────────────────────────────────────────┼───────┤
  │ While SUBMITTED: creator1 PUT → 409, approver1 PUT → 403,        │ 6     │
  │ creator1 approves → 403, creator2 approves and rejects → 403     │       │
  ├──────────────────────────────────────────────────────────────────┼───────┤
  │ Reject with '   ' or no reason → 422; reject → edit → resubmit → │ 8     │
  │  approve → 200; approve again → 409; PUT on APPROVED → 409       │       │
  ├──────────────────────────────────────────────────────────────────┼───────┤
  │ History in order (CREATE SUBMIT REJECT RESUBMIT APPROVE), right  │ 4     │
  │ actors, reason kept, server times                                │       │
  ├──────────────────────────────────────────────────────────────────┼───────┤
  │ lead1 approves or rejects own PO → 403, and gets no buttons;     │ 4     │
  │ approver1 approves lead1's PO → 200                              │       │
  ├──────────────────────────────────────────────────────────────────┼───────┤
  │ approver1 and lead1 approve at once → [200, 409], with exactly   │ 2     │
  │ one APPROVE in history                                           │       │
  ├──────────────────────────────────────────────────────────────────┼───────┤
  │ Failing PO maths → 422 on document_total; no lines → 200 with    │ 3     │
  │ "Line items not checked"                                         │       │
  ├──────────────────────────────────────────────────────────────────┼───────┤
  │ Duplicate PO number from creator2, exact and lower-case with     │ 4     │
  │ spaces → 409 with no user or contents named                      │       │
  ├──────────────────────────────────────────────────────────────────┼───────┤
  │ Nonexistent PO: approver1 → 404, creator1 → 403                  │ 2     │
  ├──────────────────────────────────────────────────────────────────┼───────┤
  │ Upload and PUT setup steps                                       │ 17    │
  └──────────────────────────────────────────────────────────────────┴───────┘

  Live uploads and PDF access (as creator1): 11/11
  - sample_1: 201. Every value equals the expected extraction: PO-2026-001,
    2026-11-15, ABC Industries, 254200.00, 5 lines with MC-027 joined.
  - sample_3: 409, with DB rows and bucket objects unchanged.
  - sample_2: document_total flagged (₹1,24,500.00 against ₹1,42,500.00).
  - sample_4: manual, with the "couldn't read" note.
  - fixture_5 (the CV): manual, with the not-a-PO note.
  - 6 MB file: 413, by urllib and by chunked curl.
  - Renamed .txt: 415.
  - PDF access: /pdf gives 302, and the signed URL serves the identical PDF as
    application/pdf. The public URL with no token gives 400, and creator2
    gets 404.

  Timings (from this laptop in India to Render, with the DB in Tokyo; medians)

  ┌────────────────────────────────┬────────┬─────────────┐
  │              Call              │ Median │    Range    │
  ├────────────────────────────────┼────────┼─────────────┤
  │ /health                        │ 0.81 s │ 0.79–0.81 s │
  ├────────────────────────────────┼────────┼─────────────┤
  │ PO list                        │ 1.21 s │ 1.20–1.29 s │
  ├────────────────────────────────┼────────┼─────────────┤
  │ Open a PO                      │ 1.42 s │ 1.40–1.71 s │
  ├────────────────────────────────┼────────┼─────────────┤
  │ Login                          │ 2.45 s │ 2.41–2.91 s │
  ├────────────────────────────────┼────────┼─────────────┤
  │ Upload sample_1 (read + store) │ 3.14 s │ one run     │
  ├────────────────────────────────┼────────┼─────────────┤
  │ Upload sample_4                │ 2.56 s │ 2.27–2.88 s │
  └────────────────────────────────┴────────┴─────────────┘

  Differences from local
  - Arjun's testing had already used PO-2026-001 and PO-2026-003, so I reset the
    live DB before the checks as well as after.
  - Faster overall: smoke_permissions took 1 min 40 s live against about 2 min
    locally, likely because Render is closer to Tokyo than this laptop is.
  - Login is the slowest call, at about 2.4 s. That's most likely bcrypt on
    Render's small shared CPU, since a call with a DB query and no bcrypt takes
    about 1.2 s. It's noted in the README.
  - The 6 MB upload got a clean 413 through Render's proxy from both clients.
  - Otherwise identical to local.
  - One extra run: I deleted the first smoke_permissions output before printing
    its table, so I ran it a second time against the live app (70/70 again) and
    reset once more.

  Still open: the AI transcript export(s) for ai-session/.

❯ Pushed Phase 8; the live app is healthy and clean. Arjun wants the UI a       
  little better still. The deadline is 22:00 IST and it's 19:45, so this is a   
  strict 25-minute pass: presentation only, with no change to API behaviour,    
  ids the tests rely on, or the CSP. If an item risks breaking something, skip  
  it and say so.                                                                
                                                                                
  1. Login page: a centred card with the title "PEP Brands · Purchase Orders"   
  and a one-line subtitle ("Upload, check and approve POs"). Below the form, a  
  small muted hint: "Demo accounts: creator1, creator2, approver1, lead1. The   
  password is in the README."                                                   
  2. Home: a row of four small summary tiles above the lists (Draft, Waiting    
  for approval, Approved, Rejected), counting the POs this user can see.        
  Compute the counts from the list response already fetched; no new endpoint.   
  3. PO page:                                                                   
     - An "Issues to fix" summary at the top when checks fail: a short list     
  where each item focuses its field when clicked.                               
     - A totals box under the line items: "Lines add up to ₹X · PO total ₹Y",   
  with a green tick when they match and a red cross when they don't. Use the    
  server's calculated_total and totals_match; don't do the maths in JS.         
  4. History: a simple vertical timeline instead of a plain table. Keep who,    
  what, when (IST) and the remark.                                              
  5. A small favicon: static/favicon.svg, linked from every page. The CSP       
  already allows same-origin.                                                   
                                                                                
  Same constraints as before: no DB writes, no smoke scripts. Then run pytest   
  and node --check, update docs/UI_TEST.md where wording changed, commit, and   
  give me 5 bullets.                                                            

⏺ Re-reading the rules first (a quick pass, given the time). I'm also pulling up
  the app.js lines this pass touches:

  Ran 1 shell command (ctrl+o to expand)

⏺ HTML first: login text, the home tiles container, the totals box, the history
  timeline, and the favicon link on every page.

⏺ Bash(cat > static/favicon.svg <<'EOF'
      <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">…)
  ⎿  html ok
  ⎿  Updated static/404.html +1
       4    <meta charset="utf-8">
       5    <meta name="viewport" content="width=device-width, initial-sc
          ale=1">
       6    <title>Page not found · PEP Brands</title>
       7 +  <link rel="icon" href="/favicon.svg" type="image/svg+xml">   
       8    <link rel="stylesheet" href="/style.css">
       9  </head>
      10  <body>
  ⎿  Created static/favicon.svg +6
      1 +<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">    
      2 +  <rect width="32" height="32" rx="7" fill="#1f5fbf"/>          
      3 +  <path d="M9 8h10l5 5v11a1 1 0 0 1-1 1H9a1 1 0 0 1-1-1V9a1 1 0 
        +0 1 1-1z" fill="#ffffff"/>                                      
      4 +  <path d="M19 8v5h5" fill="none" stroke="#1f5fbf" stroke-width=
        +"1.6"/>                                                         
      5 +  <path d="M11.5 18.5l2.6 2.6 5.4-5.6" fill="none" stroke="#146c
        +2e" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="r
        +ound"/>                                                         
      6 +</svg>                                                          
  ⎿  Updated static/index.html +2
       4    <meta charset="utf-8">
       5    <meta name="viewport" content="width=device-width, initial-sc
          ale=1">
       6    <title>Purchase Orders · PEP Brands</title>
       7 +  <link rel="icon" href="/favicon.svg" type="image/svg+xml">   
       8    <link rel="stylesheet" href="/style.css">
       9    <script src="/app.js" defer></script>
      10  </head>
     ...
      12    <header id="topbar"></header>
      13    <main>
      14      <p id="message" class="banner error" hidden></p>
      15 +    <div id="summary" class="tiles" hidden></div>              
      16  
      17      <section id="mine" class="panel" hidden>
      18        <div class="page-head">
  ⎿  Updated static/login.html +3 -1
       4    <meta charset="utf-8">
       5    <meta name="viewport" content="width=device-width, initial-sc
          ale=1">
       6    <title>Log in · PEP Brands Purchase Orders</title>
       7 +  <link rel="icon" href="/favicon.svg" type="image/svg+xml">   
       8    <link rel="stylesheet" href="/style.css">
       9    <script src="/app.js" defer></script>
      10  </head>
     ...
      12    <main class="narrow">
      13      <form id="login-form" class="panel">
      14        <h1>PEP Brands · Purchase Orders</h1>
      14 -      <p class="note">Log in to upload, check and approve purch
         -ase orders.</p>                                                
      15 +      <p class="subtitle">Upload, check and approve POs</p>    
      16        <div class="field">
      17          <label for="username">Username</label>
      18          <input id="username" name="username" autocomplete="user
          name" required autofocus>
     ...
      25        <div class="action-bar">
      26          <button type="submit">Log in</button>
      27        </div>
      28 +      <p class="hint demo">Demo accounts: creator1, creator2, a
         +pprover1, lead1. The password is in the README.</p>            
      29      </form>
      30    </main>
      31  </body>
  ⎿  Updated static/po.html +3 -7
       4    <meta charset="utf-8">
       5    <meta name="viewport" content="width=device-width, initial-sc
          ale=1">
       6    <title>Purchase Order · PEP Brands</title>
       7 +  <link rel="icon" href="/favicon.svg" type="image/svg+xml">   
       8    <link rel="stylesheet" href="/style.css">
       9    <script src="/app.js" defer></script>
      10  </head>
     ...
      53            </table>
      54          </div>
      55          <div id="lines-message"></div>
      56 +        <div id="totals" class="totals-box" hidden></div>      
      57          <div class="actions">
      58            <button id="add-line" type="button" class="secondary 
          small">+ Add line</button>
      57 -          <span id="totals" class="note"></span>               
      59          </div>
      60        </form>
      61  
     ...
      74  
      75        <section class="panel">
      76          <h2>History</h2>
      76 -        <div class="table-wrap">                               
      77 -          <table id="history">                                 
      78 -            <thead><tr><th>When (IST)</th><th>Who</th><th>What<
         -/th><th>Remark</th></tr></thead>                               
      79 -            <tbody></tbody>                                    
      80 -          </table>                                             
      81 -        </div>                                                 
      77 +        <ol id="history" class="timeline"></ol>                
      78        </section>
      79      </div>
      80    </main>
  ⎿  … +1 file changed
     static/upload.html

⏺ Now app.js: the tiles, the clickable issue summary, the totals box and the
  timeline.

  Ran 1 shell command (ctrl+o to expand)

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  js ok
     node --check: OK
  ⎿  Updated static/app.js +34 -12
      311      return;
      312    }
      313  
      314 +  const summary = byId("summary");                            
      315 +  summary.replaceChildren(...["DRAFT", "SUBMITTED", "APPROVED"
          +, "REJECTED"].map((status) => el("div", { class: `tile ${statu
          +s}` },                                                        
      316 +    el("span", { class: "tile-count" }, String(pos.filter((po)
          + => po.status === status).length)),                           
      317 +    el("span", { class: "tile-label" }, STATUS_LABELS[status])
          +)));                                                          
      318 +  summary.hidden = false;                                     
      319 +                                                              
      320    if (me.isCreator) {
      321      const mine = pos.filter((po) => po.created_by === me.id);
      322      const filter = byId("status-filter");
     ...
      523        ? "You created this PO, so another approver must decide 
           it."
      524        : "Waiting for an approver's decision. It can't be chang
           ed until then."));
      525    }
      520 -  const errors = po.checks.filter((issue) => issue.level === "
          -error").length;                                               
      521 -  if (editable && errors) {                                   
      522 -    banners.push(banner("warning", `${errors} ${errors === 1 ?
          - "thing needs" : "things need"} fixing before this PO can be s
          -ubmitted. They are marked in red below.`));                   
      523 -  }                                                           
      526 +  const errors = po.checks.filter((issue) => issue.level === "
          +error");                                                      
      527 +  if (editable && errors.length) banners.push(issuesSummary(er
          +rors));                                                       
      528    byId("banners").replaceChildren(...banners);
      529  
      530    // Header fields and line items: editable only if the server
            allows "edit".
     ...
      541    }
      542    numberLines();
      543    byId("add-line").hidden = !editable;
      540 -  byId("totals").textContent = po.totals_match === null       
      541 -    ? ""                                                      
      542 -    : `The line totals add up to ${formatMoney(po.calculated_t
          -otal)}, which ${po.totals_match ? "matches" : "does NOT match"
          -} the PO total.`;                                             
      544 +  const totals = byId("totals");                              
      545 +  totals.hidden = po.totals_match === null; // no lines (or a 
          +line without a total): nothing to compare                     
      546 +  totals.className = `totals-box ${po.totals_match ? "match" :
          + "mismatch"}`;                                                
      547 +  totals.replaceChildren(                                     
      548 +    el("span", { class: "mark", "aria-hidden": "true" }, po.to
          +tals_match ? "\u2713" : "\u2717"),                            
      549 +    `Lines add up to ${formatMoney(po.calculated_total)} · PO 
          +total ${formatMoney(po.document_total) || "-"}`,              
      550 +    el("span", { class: "visually-hidden" }, po.totals_match ?
          + " (they match)" : " (they don't match)"));                   
      551    showIssues(po.checks);
      552  
      553    // Buttons: only the actions the server says this user may t
           ake now.
     … +33 lines (ctrl+o to expand)

⏺ node --check passes. Now the CSS for the new pieces:

⏺ Bash(cat >> static/style.css <<'EOF'…)
  ⎿  405 passed in 9.51s
     node --check: OK
  ⎿  Updated static/style.css +58
      169    .action-bar { justify-content: flex-start; }
      170    select { min-width: 0; width: 100%; }
      171  }
      172 +                                                              
      173 +/* ---------- Login: subtitle and the demo-accounts hint -----
          +----- */                                                      
      174 +.subtitle { color: var(--muted); margin: 4px 0 20px; }        
      175 +.hint.demo { margin: 16px 0 0; font-size: 0.85rem; text-align:
          + center; }                                                    
      176 +                                                              
      177 +/* ---------- Home: four summary tiles ---------- */          
      178 +.tiles { display: grid; grid-template-columns: repeat(4, 1fr);
          + gap: 14px; margin-bottom: 20px; }                            
      179 +.tile {                                                       
      180 +  background: var(--card); border: 1px solid var(--border); bo
          +rder-top-width: 4px; border-radius: var(--radius);            
      181 +  box-shadow: var(--shadow); padding: 14px 16px; display: flex
          +; flex-direction: column; gap: 2px;                           
      182 +}                                                             
      183 +.tile-count { font-size: 1.7rem; font-weight: 700; line-height
          +: 1.1; }                                                      
      184 +.tile-label { color: var(--muted); font-size: 0.9rem; }       
      185 +.tile.DRAFT { border-top-color: #9aa5b4; }                    
      186 +.tile.SUBMITTED { border-top-color: #d99a00; }                
      187 +.tile.APPROVED { border-top-color: #2f9e55; }                 
      188 +.tile.REJECTED { border-top-color: var(--danger); }           
      189 +                                                              
      190 +/* ---------- PO page: "Issues to fix", each one a link to its
          + field ---------- */                                          
      191 +.banner.issues ul { margin: 6px 0 0; padding-left: 20px; }    
      192 +.banner.issues li { margin: 2px 0; }                          
      193 +button.link {                                                 
      194 +  background: none; border: 0; padding: 0; color: #5c3b00; fon
          +t-weight: normal; text-align: left;                           
      195 +  text-decoration: underline; cursor: pointer; display: inline
          +;                                                             
      196 +}                                                             
      197 +button.link:hover { background: none; color: var(--text); }   
      198 +                                                              
      199 +/* ---------- PO page: the totals box (server's numbers, tick 
          +or cross) ---------- */                                       
      200 +.totals-box {                                                 
      201 +  display: flex; align-items: center; gap: 10px; margin-top: 1
          +2px; padding: 10px 14px;                                      
      202 +  border-radius: 6px; border: 1px solid; font-weight: 600;    
      203 +}                                                             
      204 +.totals-box.match { background: var(--success-soft); border-co
          +lor: #b5dcc0; color: #0f4f22; }                               
      205 +.totals-box.mismatch { background: var(--danger-soft); border-
          +color: #f1b8b2; color: #7a1712; }                             
      206 +.totals-box .mark {                                           
      207 +  display: inline-flex; align-items: center; justify-content: 
          +center; width: 24px; height: 24px;                            
      208 +  border-radius: 50%; color: #fff; font-size: 0.9rem; flex: no
          +ne;                                                           
     … +21 lines (ctrl+o to expand)
  ⎿  Updated tests/test_ui_static.py +13
      136      zone = re.search(r'<label id="drop-zone"[^>]*for="file"[^>
           ]*>(.*?)</label>', html, re.S)
      137      assert zone and 'type="file"' in zone.group(1) and 'id="fi
           le-info"' in zone.group(1)
      138      assert "up to 5 MB" in zone.group(1)
      139 +                                                              
      140 +                                                              
      141 +def test_favicon_is_served_and_every_page_links_it():         
      142 +    r = client.get("/favicon.svg")                            
      143 +    assert r.status_code == 200 and r.headers["content-type"].
          +startswith("image/svg+xml")                                   
      144 +    assert "<script" not in r.text and "style=" not in r.text 
      145 +    for page in PAGES:                                        
      146 +        assert '<link rel="icon" href="/favicon.svg"' in (STAT
          +IC / page).read_text(), page                                  
      147 +                                                              
      148 +                                                              
      149 +def test_po_page_totals_and_history_containers_exist():       
      150 +    html = (STATIC / "po.html").read_text()                   
      151 +    assert 'id="totals" class="totals-box"' in html and '<ol i
          +d="history" class="timeline">' in html                        

⏺ 405 tests pass and node --check passes. Updating the UI_TEST.md lines whose
  wording changed:

  Searched for 1 pattern (ctrl+o to expand)

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  ok
     45:| B6 | History timeline. | One entry with a grey dot: today's date
     and time in IST, "**Uploaded** by creator1", and the remark "Uploaded
     sample_1_digital.pdf
  ⎿  Updated docs/UI_TEST.md +5 -5
      28  
      29  | # | Do | Expect |
      30  |---|---|---|
      31 -| A1 | Open the app. | You land on the login page. |           
      31 +| A1 | Open the app. | You land on the login page: a centred ca
         +rd "PEP Brands · Purchase Orders", the subtitle "Upload, check 
         +and approve POs", and under the form "Demo accounts: creator1, 
         +creator2, approver1, lead1. The password is in the README." The
         + tab shows the blue PO icon. |                                 
      32  | A2 | Log in as `creator1` with a wrong password. | Red messag
          e "Wrong username or password." |
      33  | A3 | Log in as `nobody` with any password. | The same message
          , word for word. |
      34 -| A4 | Log in as `creator1` properly. | "My POs (0)" with the e
         -mpty state "No POs yet. Upload your first PO." and an **Upload 
         -a PO** button. The dark top bar shows the app name, `creator1` 
         -with a "Creator" chip, "Upload a PO" and **Log out**. There is 
         -no "Waiting for my decision" section. |                        
      34 +| A4 | Log in as `creator1` properly. | Four tiles at the top (
         +Draft, Waiting for approval, Approved, Rejected), all 0. Below 
         +them, "My POs (0)" with the empty state "No POs yet. Upload you
         +r first PO." and an **Upload a PO** button. The dark top bar sh
         +ows the app name, `creator1` with a "Creator" chip, "Upload a P
         +O" and **Log out**. There is no "Waiting for my decision" secti
         +on. |                                                          
      35  
      36  ## B. creator1: a clean digital PO (sample 1)
      37  
     ...
      39  |---|---|---|
      40  | B1 | Upload a PO → drag `sample_1_digital.pdf` onto the dashe
          d drop zone (or click it and choose the file) → **Upload and re
          ad**. | Before uploading, the zone shows `sample_1_digital.pdf 
          (42 KB)`. While it works, the button reads "Reading the PDF..."
           and can't be clicked again. Then the PO page opens. Blue note 
          "Filled in from the PDF's text layer…". Badges **Draft** and **
          Read from the PDF**. |
      41  | B2 | Check the header. | PO number `PO-2026-001`, date `15-11
          -2026`, vendor `ABC Industries`, total `₹2,54,200.00`. |
      42 -| B3 | Check the line items. | 5 rows. Row 4 is `MC-027`, "Coff
         -ee Body Scrub with Arabica Extract and Walnut Shell 250g" (the 
         -wrapped line is joined), qty `150`, `₹210.00`, `₹31,500.00`. No
         - red fields. "The line totals add up to ₹2,54,200.00, which mat
         -ches the PO total." |                                          
      42 +| B3 | Check the line items. | 5 rows. Row 4 is `MC-027`, "Coff
         +ee Body Scrub with Arabica Extract and Walnut Shell 250g" (the 
         +wrapped line is joined), qty `150`, `₹210.00`, `₹31,500.00`. No
         + red fields. Under the table, a green box with a tick: "Lines a
         +dd up to ₹2,54,200.00 · PO total ₹2,54,200.00". |              
      43  | B4 | Click **Open original PDF**. | The PDF opens in a new ta
          b. |
      44  | B5 | Click **Save changes** without changing anything. | The 
          button reads "Saving..." for a moment, then green "Saved." All 
          values unchanged. |
      45 -| B6 | History table. | One row: you, "Uploaded", "Uploaded sam
         -ple_1_digital.pdf, read from its text layer", with today's time
         - in IST. |                                                     
      45 +| B6 | History timeline. | One entry with a grey dot: today's d
         +ate and time in IST, "**Uploaded** by creator1", and the remark
         + "Uploaded sample_1_digital.pdf, read from its text layer", wit
         +h today's time in IST. |                                       
      46  | B7 | Back to the list. | PO-2026-001 shown as **Draft**. |
      47  
      48  ## C. creator1: the duplicate (sample 3)
     ...
      56  
      57  | # | Do | Expect |
      58  |---|---|---|
      59 -| D1 | Upload `sample_2_mismatch.pdf`. | PO-2026-003, `20-11-20
         -26`, XYZ Cosmetics LLP, 3 lines. The **PO total** box is red wi
         -th the message "The line totals add up to ₹1,24,500.00, but the
         - PO total says ₹1,42,500.00." The totals line says it "does NOT
         - match". A yellow banner says 1 thing needs fixing. |          
      59 +| D1 | Upload `sample_2_mismatch.pdf`. | PO-2026-003, `20-11-20
         +26`, XYZ Cosmetics LLP, 3 lines. The **PO total** box is red wi
         +th the message "The line totals add up to ₹1,24,500.00, but the
         + PO total says ₹1,42,500.00." Under the table, a red box with a
         + cross: "Lines add up to ₹1,24,500.00 · PO total ₹1,42,500.00".
         + At the top, a yellow "Issues to fix before this PO can be subm
         +itted (1)" list. Clicking its item puts the cursor in the PO to
         +tal box. |                                                     
      60  | D2 | Click **Submit for approval** without fixing. | Red bann
          er "This PO can't be submitted until these are fixed." The tota
          l stays red. Status is still Draft. |
      61  | D3 | Change the PO total to `1,24,500` → **Save changes**. | 
          Green "Saved." The red goes. The total shows `₹1,24,500.00`. |
      62  | D4 | **Submit for approval**. | Green "Submitted for approval
          ." Badge **Waiting for approval**. All fields become read-only,
           the buttons go, and a note says it's waiting for an approver. 
          |

⏺ All wording is updated. Committing:

  Ran 1 shell command (ctrl+o to expand)

⏺ All five items are done and committed as 566ba50; I skipped nothing. 405 tests
  pass and node --check is clean, with no DB writes and no smoke scripts run.
  The CSP is unchanged and no id the tests rely on was removed. I haven't seen
  it in a browser, so it needs a quick look once Render redeploys.

  - Login: a centred card titled "PEP Brands · Purchase Orders", the subtitle
    "Upload, check and approve POs", and the muted demo-accounts hint under the
    form.
  - Home tiles: a row of four tiles (Draft, Waiting for approval, Approved,
    Rejected), each with a colour strip and a count. They're counted in the
    browser from the list it already fetched, so they only include POs this user
    can see. Below 860 px the row becomes two columns.
  - Issues to fix: on an editable PO with failing checks, a yellow box lists
    each problem. Clicking one scrolls to that field and puts the cursor in it.
    It replaces the old "N things need fixing" banner.
  - Totals box: under the line items it reads "Lines add up to ₹X · PO total
    ₹Y", green with a ✓ or red with a ✗. It uses only the server's
    calculated_total and totals_match, and is hidden when there's nothing to
    compare.
  - History and favicon: history is now a vertical timeline, one entry per
    action with a coloured dot (grey for upload, green for approve, red for
    reject). Each entry shows the IST time, "Action by user" and the remark.
    static/favicon.svg (a blue document with a green tick) is linked from every
    page, including 404, and has a test.

  docs/UI_TEST.md is updated for the new wording in A1, A4, B3, B6 and D1. The
  ai-session/ transcript export is still open.

❯ Pushed the UI pass; Render deployed it, and I screenshotted the live login    
  page with headless Chrome: the card, subtitle and demo hint render correctly. 
  This is the last message of the build.                                        
                                                                                
  1. Reset the live DB and bucket to just the four users, confirm the bucket is 
  empty, and confirm /health on the live URL returns 200.                       
  2. Make sure git status is clean apart from ai-session/. Arjun will export    
  this session into ai-session/build-session.md right after your reply, and     
  I'll commit that.                                                             
  3. Reply with a short wrap-up:                                                
     - what was built                                                           
     - what was verified, and where                                             
     - what's knowingly not done                                                
     - the three things Arjun should be ready to explain in the interview       
       About 12 lines. No more code changes after this.                         

  Ran 1 shell command (ctrl+o to expand)

⏺ The live DB is reset to the four users with an empty bucket, live /health
  returns 200 in 0.8 s, and git is clean at 566ba50 with nothing uncommitted.

  - Built:
    - A live PO tool (FastAPI on Render, Supabase Postgres and a private Storage
      bucket) with login, roles, and a server-enforced DRAFT → SUBMITTED →
      APPROVED/REJECTED flow with an append-only history.
    - PDF reading at L1 and L2: header, total and line items, with wrapped
      descriptions joined.
    - Server checks for required fields, positive values, line and PO maths
      within ₹1, and duplicates.
    - A plain HTML/JS UI, plus the README, RUNBOOK, DEPLOY and UI_TEST docs.
  - Verified locally: 405 pytest tests, including a 96-case permission matrix,
    extraction on all 4 samples and 5 of our own fixtures, and the UI rules.
    Also a fresh-DB rebuild, the DB-down 503, the history audit, and a 47-step
    HTTP walkthrough of the UI.
  - Verified live:
    - smoke_auth 12/12 and smoke_permissions 70/70, including two concurrent
      approves giving one 200 and one 409;
    - 11/11 upload and PDF checks;
    - the production cookie flags and security headers;
    - your headless-Chrome screenshot of the login page.
  - Knowingly not done:
    - no OCR, so scans are typed in by hand;
    - extraction is regex over text lines, with no x positions, and totals that
      include tax or discounts fail the PO-maths check;
    - no login rate limiting, and a signed copy can't replace an unsigned draft;
    - Arjun hasn't run the full click-through in docs/UI_TEST.md yet;
    - everything else is listed in README §8.
  - Transcript: I still recommend also exporting your coordinating session into
    ai-session/, since it holds most of the reviewing the graders look for.
  - Be ready to explain in the interview:
    a. Access control: every rule lives in app/permissions.py. Why 404 rather
       than 403 for someone else's PO, why a non-approver gets 403 before 404,
       and how the row lock plus the status guard makes approval atomic.
    b. PDF reading: how the readability gate rejects sample_4 (11% ordinary
       characters, no PO words), why a CV gets "not a PO", and where OCR would
       slot in and which checks catch its mistakes.
    c. The Monday incident (docs/RUNBOOK.md): check /health, search the Render
       logs by error id, check the env vars and whether Supabase is paused or
       out of connections, then roll back.
❯ One more UI pass before we close. Arjun looked at the live home page as       
  creator1 and isn't happy with it: it reads as plain and heavy. He wants a     
  dark theme in the style of shadcn/ui's dark mode, or LeetCode's: a near-black 
  background, subtle borders, crisp type. It's 19:55 and the deadline is        
  22:00, so this is a strict 25-minute pass, CSS-first. Same constraints as     
  before: no change to API behaviour, the CSP, or ids the tests rely on; no DB  
  writes; no smoke scripts.                                                     
                                                                                
  What he saw that needs fixing:                                                
  - Three "Upload a PO" buttons on one screen (top bar, card header, empty      
  state). Keep the top-bar link and the empty-state button; drop the one in the 
  card header.                                                                  
  - The four summary tiles are big white boxes with thick coloured top borders. 
  Make them compact: a small muted label, a large number, and a small coloured  
  dot or left accent.                                                           
  - Everything is white-on-grey with no depth.                                  
                                                                                
  Design direction (shadcn zinc dark as the reference):                         
  - Colours as CSS custom properties in one :root block:                        
    - background ≈ #09090b                                                      
    - card ≈ #111113 / #18181b, with a 1px border ≈ #27272a                     
    - text ≈ #fafafa; muted text ≈ #a1a1aa                                      
    - one accent for focus rings and links (a soft blue or LeetCode's amber     
  #ffa116; pick one)                                                            
    - border-radius 8–10px                                                      
  - Top bar: the same dark background with a 1px bottom border, the app name in 
  semibold, nav links muted that brighten on hover, the role as a small         
  outlined pill, and Log out as a ghost button.                                 
  - Buttons:                                                                    
    - primary: light background (#fafafa) with dark text, like shadcn           
    - secondary: zinc-800 with a border                                         
    - destructive: a red-600 background                                         
    - all with hover and focus-visible rings, plus subtle transitions           
  - Inputs and selects: a dark background, a 1px border, a focus ring in the    
  accent colour, and placeholder text in the muted colour. Style the native     
  select so it isn't a white box.                                               
  - Status badges: tinted backgrounds with coloured text (amber, green, red at  
  low opacity), no solid blocks.                                                
  - Tables: no heavy grid, 1px row separators, muted uppercase headers, a row   
  hover a shade lighter, numbers right-aligned in tabular-nums.                 
  - The issues box, totals box, banners and history timeline get their dark     
  equivalents. Keep the red/green meaning, but toned for dark.                  
  - Login: the centred card on the dark background, with the title and          
  subtitle.                                                                     
  - Content max-width around 1100px. Comfortable spacing, nothing cramped.      
  - Contrast: body text and badges must stay readable (aim for WCAG AA).        
  - Set color-scheme: dark so native controls and scrollbars match.             
                                                                                
  Then run pytest and node --check, update docs/UI_TEST.md only where wording   
  changed, commit, and give me 5 bullets.                                       

⏺ A strict 25-minute pass. Two things to check before editing: whether anything
  relies on the card-header button's upload-link id, and whether any UI_TEST
  wording mentions zebra stripes or the old tiles.

  Searched for 1 pattern (ctrl+o to expand)

⏺ Nothing relies on upload-link, so the card-header button can go safely.
  Writing the dark stylesheet: every class the HTML and JS use is kept, and the
  colours live in one :root block.

⏺ Write(static/style.css)
  ⎿  Added 181 lines, removed 148 lines
        1 -/* PEP Brands PO tool. Plain CSS, no framework. No inline styl
          -es anywhere (the Content-Security-Policy                      
        2 -   forbids them), so every look is a class here. Text colours 
          -are chosen for at least 4.5:1 contrast. */                    
        1 +/* PEP Brands PO tool: a dark theme in the style of shadcn/ui 
          +(zinc). Plain CSS, no framework.                              
        2 +   No inline styles and no data: URLs anywhere: the Content-Se
          +curity-Policy forbids both, so every look                     
        3 +   is a class here, and the select's arrow is drawn with gradi
          +ents. Text colours meet WCAG AA on their                      
        4 +   backgrounds (body text about 18:1, muted text about 7.5:1, 
          +badge text 6:1 or more). */                                   
        5  
        6  :root {
        5 -  --bg: #f3f5f8;                                              
        6 -  --card: #ffffff;                                            
        7 -  --text: #1b2430;                                            
        8 -  --muted: #556171;          /* 6:1 on white */               
        9 -  --border: #d8dee6;                                          
       10 -  --row-alt: #f8fafc;                                         
       11 -  --accent: #1f5fbf;         /* the one accent colour: 5.9:1 o
          -n white */                                                    
       12 -  --accent-dark: #174a96;                                     
       13 -  --accent-soft: #e9f0fc;                                     
       14 -  --danger: #b42318;         /* 6.4:1 on white */             
       15 -  --danger-dark: #8f1d14;                                     
       16 -  --danger-soft: #fdecea;                                     
       17 -  --success-text: #146c2e;                                    
       18 -  --success-soft: #e6f4ea;                                    
       19 -  --warning-text: #7a4f01;                                    
       20 -  --warning-soft: #fff6dc;                                    
       21 -  --radius: 8px;                                              
       22 -  --shadow: 0 1px 2px rgba(16, 24, 40, 0.06), 0 1px 3px rgba(1
          -6, 24, 40, 0.08);                                             
        7 +  color-scheme: dark;              /* native controls, date pi
          +ckers and scrollbars match */                                 
        8 +  --bg: #09090b;                   /* zinc-950 */             
        9 +  --card: #111113;                                            
       10 +  --card-raised: #18181b;          /* zinc-900 */             
       11 +  --hover: #1c1c20;                                           
       12 +  --border: #27272a;               /* zinc-800 */             
       13 +  --border-strong: #3f3f46;        /* zinc-700 */             
       14 +  --text: #fafafa;                 /* zinc-50 */              
       15 +  --text-soft: #d4d4d8;            /* zinc-300 */             
       16 +  --muted: #a1a1aa;                /* zinc-400 */             
       17 +  --accent: #60a5fa;               /* the one accent: links an
          +d focus rings (blue-400) */                                   
       18 +  --ring: rgba(96, 165, 250, 0.55);                           
       19 +  --red: #f87171;   --red-solid: #dc2626;   --red-tint: rgba(2
          +39, 68, 68, 0.12);   --red-line: rgba(239, 68, 68, 0.35);     
       20 +  --green: #4ade80; --green-solid: #16a34a; --green-tint: rgba
          +(34, 197, 94, 0.12); --green-line: rgba(34, 197, 94, 0.35);   
       21 +  --amber: #fbbf24; --amber-tint: rgba(245, 158, 11, 0.12); --
          +amber-line: rgba(245, 158, 11, 0.35);                         
       22 +  --blue-tint: rgba(96, 165, 250, 0.10); --blue-line: rgba(96,
          + 165, 250, 0.35);                                             
       23 +  --violet: #c4b5fd; --violet-tint: rgba(167, 139, 250, 0.14);
       24 +  --radius: 10px;                                             
       25 +  --radius-sm: 7px;                                           
       26 +  --ease: 150ms ease;                                         
       27  }
       28  
       29  * { box-sizing: border-box; }
       30  html { -webkit-text-size-adjust: 100%; }
       31  body {
       32    margin: 0; color: var(--text); background: var(--bg);
       29 -  font: 15px/1.5 system-ui, -apple-system, "Segoe UI", Roboto,
          - "Helvetica Neue", Arial, sans-serif;                         
       33 +  font: 15px/1.55 ui-sans-serif, system-ui, -apple-system, "Se
          +goe UI", Roboto, "Helvetica Neue", Arial, sans-serif;         
       34 +  -webkit-font-smoothing: antialiased;                        
       35  }
       31 -main { max-width: 1120px; margin: 0 auto; padding: 24px 24px 4
          -8px; }                                                        
       32 -main.narrow { max-width: 440px; padding-top: 72px; }          
       33 -h1 { font-size: 1.45rem; line-height: 1.25; margin: 0; }      
       34 -h2 { font-size: 1.1rem; margin: 0 0 12px; }                   
       36 +main { max-width: 1100px; margin: 0 auto; padding: 28px 24px 5
          +6px; }                                                        
       37 +main.narrow { max-width: 420px; padding-top: 12vh; }          
       38 +h1 { font-size: 1.4rem; line-height: 1.25; font-weight: 600; l
          +etter-spacing: -0.015em; margin: 0; }                         
       39 +h2 { font-size: 1rem; font-weight: 600; margin: 0 0 14px; }   
       40  p { margin: 0 0 12px; }
       36 -a { color: var(--accent); }                                   
       37 -a:hover { color: var(--accent-dark); }                        
       41 +a { color: var(--accent); text-underline-offset: 3px; }       
       42 +a:hover { color: #93c5fd; }                                   
       43  [hidden] { display: none !important; }
       44  
       45  /* Keyboard focus is always visible. */
       41 -:focus-visible { outline: 3px solid var(--accent); outline-off
          -set: 2px; }                                                   
       46 +:focus-visible { outline: 2px solid var(--accent); outline-off
          +set: 2px; }                                                   
       47  .visually-hidden {
       48    position: absolute !important; width: 1px; height: 1px; padd
           ing: 0; margin: -1px;
       49    overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; 
           border: 0;
       50  }
       51  
       47 -/* ---------- Top bar: app name, the user and their role, log 
          -out ---------- */                                             
       52 +/* ---------- Top bar ---------- */                           
       53  #topbar {
       49 -  display: flex; flex-wrap: wrap; align-items: center; gap: 8p
          -x 20px;                                                       
       50 -  padding: 12px 24px; background: #1b2430; color: #fff;       
       54 +  display: flex; flex-wrap: wrap; align-items: center; gap: 8p
          +x 22px;                                                       
       55 +  padding: 12px 24px; background: var(--bg); border-bottom: 1p
          +x solid var(--border);                                        
       56 +  position: sticky; top: 0; z-index: 10;                      
       57  }
       52 -#topbar a { color: #fff; text-decoration: none; padding: 4px 2
          -px; border-bottom: 2px solid transparent; }                   
       53 -#topbar a:hover { border-bottom-color: #9cc0ff; color: #fff; }
       54 -#topbar .brand { font-weight: 700; margin-right: auto; font-si
          -ze: 1.02rem; }                                                
       55 -#topbar .who { display: inline-flex; align-items: center; gap:
          - 8px; color: #e3e8ef; }                                       
       56 -#topbar .role { background: #33415a; color: #fff; border-radiu
          -s: 999px; padding: 2px 10px; font-size: 0.8rem; }             
       57 -#topbar button { background: transparent; border: 1px solid #8
          -796ab; color: #fff; padding: 5px 12px; }                      
       58 -#topbar button:hover { background: #2b374b; }                 
       59 -#topbar :focus-visible { outline-color: #9cc0ff; }            
       58 +#topbar a { color: var(--muted); text-decoration: none; font-s
          +ize: 0.92rem; transition: color var(--ease); }                
       59 +#topbar a:hover { color: var(--text); }                       
       60 +#topbar .brand { color: var(--text); font-weight: 600; font-si
          +ze: 0.98rem; margin-right: auto; letter-spacing: -0.01em; }   
       61 +#topbar .who { display: inline-flex; align-items: center; gap:
          + 8px; color: var(--text-soft); font-size: 0.92rem; }          
       62 +#topbar .role {                                               
       63 +  border: 1px solid var(--border-strong); color: var(--text-so
          +ft); border-radius: 999px;                                    
       64 +  padding: 1px 9px; font-size: 0.75rem; font-weight: 500;     
       65 +}                                                             
       66 +#topbar button {   /* Log out: a ghost button */              
       67 +  background: transparent; border: 1px solid transparent; colo
          +r: var(--muted); padding: 5px 10px; font-weight: 500;         
       68 +}                                                             
       69 +#topbar button:hover { background: var(--card-raised); color: 
          +var(--text); border-color: var(--border); }                   
       70  
       71  /* ---------- Cards and page layout ---------- */
       72  .panel {
       73    background: var(--card); border: 1px solid var(--border); bo
           rder-radius: var(--radius);
       64 -  box-shadow: var(--shadow); padding: 20px 22px; margin-bottom
          -: 20px;                                                       
       74 +  padding: 22px 24px; margin-bottom: 20px;                    
       75 +  box-shadow: 0 1px 0 rgba(255, 255, 255, 0.03) inset, 0 8px 2
          +4px rgba(0, 0, 0, 0.35);                                      
       76  }
       66 -.page-head { display: flex; flex-wrap: wrap; align-items: cent
          -er; gap: 10px 16px; margin-bottom: 16px; }                    
       77 +.page-head { display: flex; flex-wrap: wrap; align-items: cent
          +er; gap: 10px 16px; margin-bottom: 18px; }                    
       78  .page-head h1, .page-head h2 { margin: 0; margin-right: auto; 
           }
       68 -.count { color: var(--muted); font-weight: 500; font-size: 0.9
          -em; margin-left: 6px; }                                       
       69 -.back { display: inline-block; margin-bottom: 12px; }         
       79 +.count { color: var(--muted); font-weight: 500; font-size: 0.8
          +5em; margin-left: 6px; font-variant-numeric: tabular-nums; }  
       80 +.back { display: inline-block; margin-bottom: 14px; color: var
          +(--muted); text-decoration: none; font-size: 0.92rem; }       
       81 +.back:hover { color: var(--text); }                           
       82  .note, .hint { color: var(--muted); font-size: 0.9rem; font-we
           ight: normal; }
       83  
       84  /* ---------- Forms ---------- */
       73 -label { display: block; font-weight: 600; margin: 0 0 5px; }  
       85 +label { display: block; font-weight: 500; font-size: 0.92rem; 
          +color: var(--text-soft); margin: 0 0 6px; }                   
       86  input, textarea, select {
       75 -  font: inherit; color: var(--text); width: 100%; padding: 8px
          - 10px;                                                        
       76 -  border: 1px solid #b6c0cc; border-radius: 6px; background: #
          -fff;                                                          
       87 +  font: inherit; color: var(--text); width: 100%; padding: 8px
          + 11px;                                                        
       88 +  background: var(--bg); border: 1px solid var(--border); bord
          +er-radius: var(--radius-sm);                                  
       89 +  transition: border-color var(--ease), box-shadow var(--ease)
          +;                                                             
       90  }
       78 -input:hover, textarea:hover, select:hover { border-color: #8f9
          -cad; }                                                        
       79 -input[readonly] { background: #f1f4f8; border-color: var(--bor
          -der); color: #2c3644; }                                       
       80 -select { width: auto; min-width: 240px; }                     
       81 -textarea { min-height: 76px; resize: vertical; }              
       82 -.field { margin-bottom: 16px; }                               
       91 +input::placeholder, textarea::placeholder { color: var(--muted
          +); opacity: 0.8; }                                            
       92 +input:hover, textarea:hover, select:hover { border-color: var(
          +--border-strong); }                                           
       93 +input:focus, textarea:focus, select:focus { outline: none; bor
          +der-color: var(--accent); box-shadow: 0 0 0 3px var(--ring); }
       94 +input[readonly] { background: var(--card-raised); color: var(-
          +-text-soft); border-color: var(--border); }                   
       95 +input[readonly]:focus { box-shadow: none; border-color: var(--
          +border-strong); }                                             
       96 +select {   /* a native select styled dark, with a chevron draw
          +n by gradients (no image URL needed) */                       
       97 +  width: auto; min-width: 240px; padding-right: 34px; appearan
          +ce: none; -webkit-appearance: none; cursor: pointer;          
       98 +  background-image: linear-gradient(45deg, transparent 50%, va
          +r(--muted) 50%), linear-gradient(135deg, var(--muted) 50%, tra
          +nsparent 50%);                                                
       99 +  background-position: calc(100% - 17px) 52%, calc(100% - 12px
          +) 52%;                                                        
      100 +  background-size: 5px 5px, 5px 5px; background-repeat: no-rep
          +eat;                                                          
      101 +}                                                             
      102 +select option { background: var(--card-raised); color: var(--t
          +ext); }                                                       
      103 +textarea { min-height: 80px; resize: vertical; }              
      104 +.field { margin-bottom: 18px; }                               
      105  .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0 
           22px; }   /* the PO header: two columns */
      106  
      107  /* Problems found by the server's checks, shown on the field i
           tself */
       86 -.invalid { border: 2px solid var(--danger) !important; backgro
          -und: #fff7f6; }                                               
       87 -.field-error { color: var(--danger); font-size: 0.86rem; margi
          -n-top: 4px; }                                                 
       88 -.field-warning { color: var(--warning-text); font-size: 0.9rem
          -; margin-top: 8px; }                                          
      108 +.invalid { border-color: var(--red) !important; background: rg
          +ba(239, 68, 68, 0.06) !important; }                           
      109 +.invalid:focus { box-shadow: 0 0 0 3px rgba(248, 113, 113, 0.3
          +5) !important; }                                              
      110 +.field-error { color: var(--red); font-size: 0.85rem; margin-t
          +op: 5px; }                                                    
      111 +.field-warning { color: var(--amber); font-size: 0.88rem; marg
          +in-top: 8px; }                                                
      112  
       90 -/* ---------- Buttons: one primary per screen, secondary for t
          -he rest, danger for Reject ---------- */                      
      113 +/* ---------- Buttons: primary light (shadcn), secondary zinc,
          + destructive red ---------- */                                
      114  button, a.button {
       92 -  display: inline-flex; align-items: center; gap: 6px; font: i
          -nherit; font-weight: 600;                                     
       93 -  padding: 9px 18px; border-radius: 6px; border: 1px solid var
          -(--accent);                                                   
       94 -  background: var(--accent); color: #fff; cursor: pointer; tex
          -t-decoration: none; line-height: 1.2;                         
      115 +  display: inline-flex; align-items: center; justify-content: 
          +center; gap: 6px;                                             
      116 +  font: inherit; font-size: 0.92rem; font-weight: 500; line-he
          +ight: 1.2; padding: 9px 16px;                                 
      117 +  border-radius: var(--radius-sm); border: 1px solid var(--tex
          +t); background: var(--text); color: #18181b;                  
      118 +  cursor: pointer; text-decoration: none;                     
      119 +  transition: background-color var(--ease), border-color var(-
          +-ease), color var(--ease), box-shadow var(--ease);            
      120  }
       96 -button:hover, a.button:hover { background: var(--accent-dark);
          - border-color: var(--accent-dark); color: #fff; }             
       97 -button.secondary { background: #fff; color: var(--accent); }  
       98 -button.secondary:hover { background: var(--accent-soft); color
          -: var(--accent-dark); }                                       
       99 -button.danger { background: var(--danger); border-color: var(-
          --danger); }                                                   
      100 -button.danger:hover { background: var(--danger-dark); border-c
          -olor: var(--danger-dark); }                                   
      101 -button.small { padding: 4px 10px; font-size: 0.85rem; font-wei
          -ght: 500; }                                                   
      102 -button:disabled, button:disabled:hover { opacity: 0.6; cursor:
          - progress; }                                                  
      121 +button:hover, a.button:hover { background: #e4e4e7; border-col
          +or: #e4e4e7; color: #18181b; }                                
      122 +button:focus-visible, a.button:focus-visible { outline: none; 
          +box-shadow: 0 0 0 2px var(--bg), 0 0 0 4px var(--accent); }   
      123 +button.secondary { background: var(--card-raised); border-colo
          +r: var(--border-strong); color: var(--text); }                
      124 +button.secondary:hover { background: #27272a; border-color: #5
          +2525b; color: var(--text); }                                  
      125 +button.danger { background: var(--red-solid); border-color: va
          +r(--red-solid); color: #fff; }                                
      126 +button.danger:hover { background: #b91c1c; border-color: #b91c
          +1c; color: #fff; }                                            
      127 +button.small { padding: 5px 11px; font-size: 0.85rem; }       
      128 +button:disabled, button:disabled:hover { opacity: 0.55; cursor
          +: progress; }                                                 
      129  .action-bar {
      130    display: flex; flex-wrap: wrap; align-items: center; gap: 10
           px; justify-content: flex-end;
      105 -  border-top: 1px solid var(--border); padding-top: 14px; marg
          -in-top: 4px;                                                  
      131 +  border-top: 1px solid var(--border); padding-top: 16px; marg
          +in-top: 4px;                                                  
      132  }
      107 -.actions { display: flex; flex-wrap: wrap; gap: 10px; align-it
          -ems: center; margin: 12px 0 0; }                              
      133 +.action-bar a { color: var(--muted); text-decoration: none; } 
      134 +.action-bar a:hover { color: var(--text); }                   
      135 +.actions { display: flex; flex-wrap: wrap; gap: 10px; align-it
          +ems: center; margin: 14px 0 0; }                              
      136  
      109 -/* ---------- Banners ---------- */                           
      110 -.banner { padding: 11px 14px; border-radius: 6px; margin: 0 0 
          -14px; border: 1px solid; border-left-width: 5px; }            
      111 -.banner.info { background: var(--accent-soft); border-color: #
          -bcd1f3; border-left-color: var(--accent); }                   
      112 -.banner.success { background: var(--success-soft); border-colo
          -r: #b5dcc0; border-left-color: var(--success-text); color: #0f
          -4f22; }                                                       
      113 -.banner.warning { background: var(--warning-soft); border-colo
          -r: #efd48d; border-left-color: #c58a00; color: #5c3b00; }     
      114 -.banner.error { background: var(--danger-soft); border-color: 
          -#f1b8b2; border-left-color: var(--danger); color: #7a1712; }  
      115 -.banner strong { display: block; margin-bottom: 2px; }        
      137 +/* ---------- Banners (dark tints that keep their meaning) ---
          +------- */                                                    
      138 +.banner { padding: 12px 15px; border-radius: var(--radius-sm);
          + margin: 0 0 16px; border: 1px solid; font-size: 0.94rem; }   
      139 +.banner.info { background: var(--blue-tint); border-color: var
          +(--blue-line); color: #dbeafe; }                              
      140 +.banner.success { background: var(--green-tint); border-color:
          + var(--green-line); color: #bbf7d0; }                         
      141 +.banner.warning { background: var(--amber-tint); border-color:
          + var(--amber-line); color: #fde68a; }                         
      142 +.banner.error { background: var(--red-tint); border-color: var
          +(--red-line); color: #fecaca; }                               
      143 +.banner strong { display: block; margin-bottom: 3px; font-weig
          +ht: 600; color: inherit; }                                    
      144  
      117 -/* ---------- Tables ---------- */                            
      118 -.table-wrap { overflow-x: auto; border: 1px solid var(--border
          -); border-radius: var(--radius); background: #fff; }          
      145 +/* ---------- Tables: row separators, muted headers, a lighter
          + row on hover ---------- */                                   
      146 +.table-wrap { overflow-x: auto; border: 1px solid var(--border
          +); border-radius: var(--radius); background: var(--card); }   
      147  table { width: 100%; border-collapse: collapse; }
      120 -th, td { text-align: left; padding: 9px 12px; border-bottom: 1
          -px solid #e6eaf0; vertical-align: middle; }                   
      121 -th { background: #f1f4f8; color: #3e4a5a; font-size: 0.82rem; 
          -font-weight: 700; text-transform: uppercase;                  
      122 -     letter-spacing: 0.02em; white-space: nowrap; }           
      123 -tbody tr:nth-child(even) td { background: var(--row-alt); }   
      148 +th, td { text-align: left; padding: 11px 14px; border-bottom: 
          +1px solid var(--border); vertical-align: middle; }            
      149 +th {                                                          
      150 +  color: var(--muted); font-size: 0.72rem; font-weight: 600; t
          +ext-transform: uppercase; letter-spacing: 0.06em;             
      151 +  white-space: nowrap; background: transparent;               
      152 +}                                                             
      153  tbody tr:last-child td { border-bottom: 0; }
      154 +tbody tr { transition: background-color var(--ease); }        
      155  tr.clickable { cursor: pointer; }
      126 -tr.clickable:hover td { background: var(--accent-soft); }     
      127 -td.number, th.number { text-align: right; white-space: nowrap;
          - }                                                            
      128 -td.line-no { color: var(--muted); width: 2.5em; }             
      129 -#lines td { padding: 6px 8px; vertical-align: top; }          
      130 -#lines input { min-width: 80px; padding: 6px 8px; }           
      131 -#lines td.number input { text-align: right; }                 
      156 +tr.clickable:hover td { background: var(--hover); }           
      157 +td.number, th.number { text-align: right; white-space: nowrap;
          + font-variant-numeric: tabular-nums; }                        
      158 +td.line-no { color: var(--muted); width: 2.5em; font-variant-n
          +umeric: tabular-nums; }                                       
      159 +#lines td { padding: 7px 8px; vertical-align: top; }          
      160 +#lines input { min-width: 80px; padding: 6px 9px; }           
      161 +#lines td.number input { text-align: right; font-variant-numer
          +ic: tabular-nums; }                                           
      162  #lines { min-width: 760px; }
      133 -.empty { color: var(--muted); padding: 14px 12px; }           
      163 +.empty { color: var(--muted); padding: 16px 14px; }           
      164  
      165  /* Empty states: what is missing and what to do about it */
      136 -.empty-state { text-align: center; padding: 34px 20px; color: 
          -var(--muted); }                                               
      137 -.empty-state p { margin-bottom: 14px; font-size: 1rem; }      
      166 +.empty-state { text-align: center; padding: 40px 20px; color: 
          +var(--muted); }                                               
      167 +.empty-state p { margin-bottom: 16px; font-size: 0.98rem; }   
      168  
      139 -/* ---------- Status and extraction badges (the same in lists 
          -and on the PO page) ---------- */                             
      169 +/* ---------- Status and extraction badges: tinted, not solid 
          +---------- */                                                 
      170  .badge {
      141 -  display: inline-block; padding: 3px 10px; border-radius: 999
          -px; font-size: 0.78rem; font-weight: 700;                     
      171 +  display: inline-block; padding: 2px 9px; border-radius: 999p
          +x; font-size: 0.75rem; font-weight: 500;                      
      172    vertical-align: middle; margin-left: 8px; white-space: nowra
           p; border: 1px solid transparent;
      173  }
      174  td .badge { margin-left: 0; }
      145 -.badge.DRAFT { background: #eceff3; color: #3a4554; border-col
          -or: #d5dbe3; }                                                
      146 -.badge.SUBMITTED { background: #fff1c7; color: #6e4700; border
          --color: #f0d58a; }                                            
      147 -.badge.APPROVED { background: #dcf3e3; color: #12622b; border-
          -color: #aedcbc; }                                             
      148 -.badge.REJECTED { background: #fde2df; color: #8f1d14; border-
          -color: #f3b9b2; }                                             
      149 -.badge.method { background: #e9f0fc; color: #1a4f9c; border-co
          -lor: #c7d8f4; }                                               
      150 -.badge.method.manual { background: #f2eafc; color: #5a2d8c; bo
          -rder-color: #dccbf2; }                                        
      175 +.badge.DRAFT { background: rgba(161, 161, 170, 0.14); color: v
          +ar(--text-soft); border-color: rgba(161, 161, 170, 0.28); }   
      176 +.badge.SUBMITTED { background: var(--amber-tint); color: var(-
          +-amber); border-color: var(--amber-line); }                   
      177 +.badge.APPROVED { background: var(--green-tint); color: var(--
          +green); border-color: var(--green-line); }                    
      178 +.badge.REJECTED { background: var(--red-tint); color: var(--re
          +d); border-color: var(--red-line); }                          
      179 +.badge.method { background: var(--blue-tint); color: #93c5fd; 
          +border-color: var(--blue-line); }                             
      180 +.badge.method.manual { background: var(--violet-tint); color: 
          +var(--violet); border-color: rgba(167, 139, 250, 0.35); }     
      181  
      182  /* ---------- Upload: a large drop zone ---------- */
      183  .drop-zone {
      154 -  display: block; text-align: center; cursor: pointer; padding
          -: 44px 20px; margin-bottom: 16px;                             
      155 -  border: 2px dashed #9fb1c8; border-radius: var(--radius); ba
          -ckground: #f8fafd; font-weight: normal;                       
      184 +  display: block; text-align: center; cursor: pointer; padding
          +: 46px 20px; margin-bottom: 18px;                             
      185 +  border: 1.5px dashed var(--border-strong); border-radius: va
          +r(--radius); background: var(--bg); font-weight: normal;      
      186 +  transition: border-color var(--ease), background-color var(-
          +-ease);                                                       
      187  }
      157 -.drop-zone:hover, .drop-zone.dragover { border-color: var(--ac
          -cent); background: var(--accent-soft); }                      
      158 -.drop-zone:focus-within { outline: 3px solid var(--accent); ou
          -tline-offset: 2px; }                                          
      159 -.drop-zone .big { display: block; font-size: 1.12rem; font-wei
          -ght: 700; color: var(--text); margin-bottom: 4px; }           
      160 -.drop-zone.has-file { border-style: solid; border-color: var(-
          --accent); background: #fff; }                                 
      161 -#file-info { display: block; margin-top: 10px; color: var(--te
          -xt); font-weight: 600; }                                      
      188 +.drop-zone:hover, .drop-zone.dragover { border-color: var(--ac
          +cent); background: var(--blue-tint); }                        
      189 +.drop-zone:focus-within { outline: 2px solid var(--accent); ou
          +tline-offset: 2px; }                                          
      190 +.drop-zone .big { display: block; font-size: 1.05rem; font-wei
          +ght: 600; color: var(--text); margin-bottom: 4px; }           
      191 +.drop-zone.has-file { border-style: solid; border-color: var(-
          +-accent); }                                                   
      192 +#file-info { display: block; margin-top: 12px; color: var(--te
          +xt-soft); font-weight: 500; font-variant-numeric: tabular-nums
          +; }                                                           
      193  
      163 -/* ---------- Narrower screens (tablets): one column, wrapping
          - bars ---------- */                                           
      164 -@media (max-width: 860px) {                                   
      165 -  main { padding: 18px 14px 40px; }                           
      166 -  .grid { grid-template-columns: 1fr; }                       
      167 -  #topbar { padding: 10px 14px; }                             
      168 -  #topbar .brand { width: 100%; }                             
      169 -  .action-bar { justify-content: flex-start; }                
      170 -  select { min-width: 0; width: 100%; }                       
      171 -}                                                             
      194 +/* ---------- Login ---------- */                             
      195 +.subtitle { color: var(--muted); margin: 6px 0 24px; }        
      196 +.hint.demo { margin: 18px 0 0; font-size: 0.82rem; text-align:
          + center; }                                                    
      197  
      173 -/* ---------- Login: subtitle and the demo-accounts hint -----
          ------ */                                                      
      174 -.subtitle { color: var(--muted); margin: 4px 0 20px; }        
      175 -.hint.demo { margin: 16px 0 0; font-size: 0.85rem; text-align:
          - center; }                                                    
      176 -                                                              
      177 -/* ---------- Home: four summary tiles ---------- */          
      178 -.tiles { display: grid; grid-template-columns: repeat(4, 1fr);
          - gap: 14px; margin-bottom: 20px; }                            
      198 +/* ---------- Home: four compact summary tiles ---------- */  
      199 +.tiles { display: grid; grid-template-columns: repeat(4, 1fr);
          + gap: 12px; margin-bottom: 22px; }                            
      200  .tile {
      180 -  background: var(--card); border: 1px solid var(--border); bo
          -rder-top-width: 4px; border-radius: var(--radius);            
      181 -  box-shadow: var(--shadow); padding: 14px 16px; display: flex
          -; flex-direction: column; gap: 2px;                           
      201 +  display: flex; flex-direction: column-reverse; gap: 4px;   /
          +* label above the number */                                   
      202 +  background: var(--card); border: 1px solid var(--border); bo
          +rder-radius: var(--radius); padding: 13px 16px;               
      203  }
      183 -.tile-count { font-size: 1.7rem; font-weight: 700; line-height
          -: 1.1; }                                                      
      184 -.tile-label { color: var(--muted); font-size: 0.9rem; }       
      185 -.tile.DRAFT { border-top-color: #9aa5b4; }                    
      186 -.tile.SUBMITTED { border-top-color: #d99a00; }                
      187 -.tile.APPROVED { border-top-color: #2f9e55; }                 
      188 -.tile.REJECTED { border-top-color: var(--danger); }           
      204 +.tile-count { font-size: 1.6rem; font-weight: 600; line-height
          +: 1.1; letter-spacing: -0.02em; font-variant-numeric: tabular-
          +nums; }                                                       
      205 +.tile-label { display: flex; align-items: center; gap: 7px; co
          +lor: var(--muted); font-size: 0.8rem; }                       
      206 +.tile-label::before { content: ""; width: 7px; height: 7px; bo
          +rder-radius: 50%; background: var(--muted); flex: none; }     
      207 +.tile.SUBMITTED .tile-label::before { background: var(--amber)
          +; }                                                           
      208 +.tile.APPROVED .tile-label::before { background: var(--green);
          + }                                                            
      209 +.tile.REJECTED .tile-label::before { background: var(--red); }
      210  
      211  /* ---------- PO page: "Issues to fix", each one a link to its
            field ---------- */
      212  .banner.issues ul { margin: 6px 0 0; padding-left: 20px; }
      192 -.banner.issues li { margin: 2px 0; }                          
      213 +.banner.issues li { margin: 3px 0; }                          
      214  button.link {
      194 -  background: none; border: 0; padding: 0; color: #5c3b00; fon
          -t-weight: normal; text-align: left;                           
      195 -  text-decoration: underline; cursor: pointer; display: inline
          -;                                                             
      215 +  display: inline; background: none; border: 0; padding: 0; co
          +lor: #fde68a; font-weight: normal; font-size: inherit;        
      216 +  text-align: left; text-decoration: underline; text-underline
          +-offset: 3px; cursor: pointer;                                
      217  }
      197 -button.link:hover { background: none; color: var(--text); }   
      218 +button.link:hover { background: none; color: #fff7d6; }       
      219 +button.link:focus-visible { box-shadow: none; outline: 2px sol
          +id var(--accent); outline-offset: 2px; }                      
      220  
      221  /* ---------- PO page: the totals box (server's numbers, tick 
           or cross) ---------- */
      222  .totals-box {
      201 -  display: flex; align-items: center; gap: 10px; margin-top: 1
          -2px; padding: 10px 14px;                                      
      202 -  border-radius: 6px; border: 1px solid; font-weight: 600;    
      223 +  display: flex; align-items: center; gap: 10px; margin-top: 1
          +4px; padding: 10px 14px;                                      
      224 +  border-radius: var(--radius-sm); border: 1px solid; font-wei
          +ght: 500; font-variant-numeric: tabular-nums;                 
      225  }
      204 -.totals-box.match { background: var(--success-soft); border-co
          -lor: #b5dcc0; color: #0f4f22; }                               
      205 -.totals-box.mismatch { background: var(--danger-soft); border-
          -color: #f1b8b2; color: #7a1712; }                             
      226 +.totals-box.match { background: var(--green-tint); border-colo
          +r: var(--green-line); color: #bbf7d0; }                       
      227 +.totals-box.mismatch { background: var(--red-tint); border-col
          +or: var(--red-line); color: #fecaca; }                        
      228  .totals-box .mark {
      207 -  display: inline-flex; align-items: center; justify-content: 
          -center; width: 24px; height: 24px;                            
      208 -  border-radius: 50%; color: #fff; font-size: 0.9rem; flex: no
          -ne;                                                           
      229 +  display: inline-flex; align-items: center; justify-content: 
          +center; width: 22px; height: 22px;                            
      230 +  border-radius: 50%; color: #fff; font-size: 0.8rem; flex: no
          +ne;                                                           
      231  }
      210 -.totals-box.match .mark { background: var(--success-text); }  
      211 -.totals-box.mismatch .mark { background: var(--danger); }     
      232 +.totals-box.match .mark { background: var(--green-solid); }   
      233 +.totals-box.mismatch .mark { background: var(--red-solid); }  
      234  
      235  /* ---------- History: a vertical timeline ---------- */
      214 -.timeline { list-style: none; margin: 4px 0 0 8px; padding: 0;
          - border-left: 2px solid var(--border); }                      
      215 -.timeline li { position: relative; padding: 0 0 18px 22px; }  
      236 +.timeline { list-style: none; margin: 6px 0 0 8px; padding: 0;
          + border-left: 1px solid var(--border-strong); }               
      237 +.timeline li { position: relative; padding: 0 0 20px 22px; }  
      238  .timeline li:last-child { padding-bottom: 2px; }
      239  .timeline li::before {
      218 -  content: ""; position: absolute; left: -8px; top: 4px; width
          -: 14px; height: 14px; border-radius: 50%;                     
      219 -  background: var(--accent); border: 2px solid var(--card); bo
          -x-shadow: 0 0 0 1px var(--border);                            
      240 +  content: ""; position: absolute; left: -6px; top: 6px; width
          +: 11px; height: 11px; border-radius: 50%;                     
      241 +  background: var(--accent); box-shadow: 0 0 0 3px var(--card)
          +;                                                             
      242  }
      221 -.timeline li.APPROVE::before { background: var(--success-text)
          -; }                                                           
      222 -.timeline li.REJECT::before { background: var(--danger); }    
      223 -.timeline li.CREATE::before { background: #9aa5b4; }          
      224 -.timeline .when { color: var(--muted); font-size: 0.85rem; }  
      225 -.timeline .remark { margin-top: 4px; padding: 6px 10px; backgr
          -ound: var(--row-alt); border-radius: 6px; }                   
      243 +.timeline li.APPROVE::before { background: var(--green); }    
      244 +.timeline li.REJECT::before { background: var(--red); }       
      245 +.timeline li.CREATE::before { background: var(--muted); }     
      246 +.timeline .when { color: var(--muted); font-size: 0.82rem; fon
          +t-variant-numeric: tabular-nums; }                            
      247 +.timeline strong { font-weight: 600; }                        
      248 +.timeline .remark {                                           
      249 +  margin-top: 6px; padding: 8px 11px; background: var(--card-r
          +aised); border: 1px solid var(--border);                      
      250 +  border-radius: var(--radius-sm); color: var(--text-soft);   
      251 +}                                                             
      252  
      253 +/* ---------- Narrower screens (tablets): one column, wrapping
          + bars ---------- */                                           
      254  @media (max-width: 860px) {
      255 +  main { padding: 20px 14px 44px; }                           
      256 +  .grid { grid-template-columns: 1fr; }                       
      257    .tiles { grid-template-columns: repeat(2, 1fr); }
      258 +  #topbar { padding: 10px 14px; position: static; }           
      259 +  #topbar .brand { width: 100%; }                             
      260 +  .action-bar { justify-content: flex-start; }                
      261 +  select { min-width: 0; width: 100%; }                       
      262  }

⏺ Bash(sed -i '' '/<a id="upload-link" class="button"
      href="\/upload.html">Upload a PO<\/a>/d' static/index.html && grep -c
      "upload-link" static/index.html
      .venv/bin/p…)
  ⎿  0
     ui_test ok
       text on card                18.1:1  AA
     … +12 lines (ctrl+o to expand)
  ⎿  Updated docs/UI_TEST.md +2 -2
      31  | A1 | Open the app. | You land on the login page: a centred ca
          rd "PEP Brands · Purchase Orders", the subtitle "Upload, check 
          and approve POs", and under the form "Demo accounts: creator1, 
          creator2, approver1, lead1. The password is in the README." The
           tab shows the blue PO icon. |
      32  | A2 | Log in as `creator1` with a wrong password. | Red messag
          e "Wrong username or password." |
      33  | A3 | Log in as `nobody` with any password. | The same message
          , word for word. |
      34 -| A4 | Log in as `creator1` properly. | Four tiles at the top (
         -Draft, Waiting for approval, Approved, Rejected), all 0. Below 
         -them, "My POs (0)" with the empty state "No POs yet. Upload you
         -r first PO." and an **Upload a PO** button. The dark top bar sh
         -ows the app name, `creator1` with a "Creator" chip, "Upload a P
         -O" and **Log out**. There is no "Waiting for my decision" secti
         -on. |                                                          
      34 +| A4 | Log in as `creator1` properly. | A dark page. Four compa
         +ct tiles at the top (Draft, Waiting for approval, Approved, Rej
         +ected), each a small label with a coloured dot over a large 0. 
         +Below them, "My POs (0)" with the empty state "No POs yet. Uplo
         +ad your first PO." and an **Upload a PO** button: the only one 
         +in the card, besides the top-bar link. The dark top bar shows t
         +he app name, `creator1` with a "Creator" chip, "Upload a PO" an
         +d **Log out**. There is no "Waiting for my decision" section. |
      35  
      36  ## B. creator1: a clean digital PO (sample 1)
      37  
     ...
       95  
       96  | # | Do | Expect |
       97  |---|---|---|
       98 -| G1 | Home. | No "My POs" and no upload link. Rows have zebra
          - stripes and highlight on hover; clicking anywhere on a row op
          -ens the PO. "Waiting for my decision (2)" lists PO-2026-003 (c
          -reator1) and PO-2026-005 (creator2), with a "Created by" colum
          -n. Drafts are not listed. |                                   
       98 +| G1 | Home. | No "My POs" and no upload link. Rows are separa
          +ted by thin lines and turn a shade lighter on hover; clicking 
          +anywhere on a row opens the PO. "Waiting for my decision (2)" 
          +lists PO-2026-003 (creator1) and PO-2026-005 (creator2), with 
          +a "Created by" column. Drafts are not listed. |               
       99  | G2 | Open PO-2026-003. | Read-only form, a comment box, **Ap
           prove** and **Reject**. No Save or Submit. |
      100  | G3 | Click **Reject** with the comment empty (or only spaces
           ). | Red on the comment box: "A reason is required to reject a
            PO." Nothing changes. |
      101  | G4 | Comment `Total was changed from 1,42,500. Confirm with 
           the vendor.` → **Reject** → OK. | "Rejected. The creator can n
           ow fix it and resubmit." Badge **Rejected**. |
  ⎿  Updated static/index.html -1
      17      <section id="mine" class="panel" hidden>
      18        <div class="page-head">
      19          <h1>My POs <span id="mine-count" class="count"></span><
          /h1>
      20 -        <a id="upload-link" class="button" href="/upload.html">
         -Upload a PO</a>                                                
      20        </div>
      21        <div class="field">
      22          <label for="status-filter">Show</label>

⏺ Bash(.venv/bin/python - <<'EOF'
      from pathlib import Path…)
  ⎿  ok
     0
     405 passed in 9.48s
     … +7 lines (ctrl+o to expand)
  ⎿  Updated docs/UI_TEST.md +1 -1
      160  |---|---|---|
      161  | M0.1 | Press Tab repeatedly on the login, list, upload and P
           O pages. | Every link, button and field shows a clear blue foc
           us ring. On the upload page the whole drop zone gets the ring 
           when its file input is focused. |
      162  | M0.2 | Make the window about 800 px wide (tablet). | The PO 
           header fields go from two columns to one. The top bar wraps. T
           he line-items table scrolls sideways instead of squashing. |
      163 -| M0.3 | On a PO page, look at the buttons. | They sit togethe
          -r in one bar at the bottom of a card. Submit and Approve are s
          -olid blue, Save is outlined, and Reject is red. |             
      163 +| M0.3 | On a PO page, look at the buttons. | They sit togethe
          +r in one bar at the bottom of a card. Submit and Approve are l
          +ight primary buttons (near-white with dark text), Save is a da
          +rk bordered secondary button, and Reject is red. |            
      164  | M0.4 | Upload a `.txt` file, or a PDF over 5 MB. | A message
            appears at once ("That isn't a PDF file…" / "That file is 6.0
            MB, larger than 5 MB…") and nothing is sent. |
      165  
      166  ## M. Quick security look (optional)

⏺ The dark theme is in, committed as bdb7b37, and git is clean. It's a CSS-only
  pass plus one HTML line. 405 tests pass and node --check is clean; the API,
  CSP and test ids are unchanged, with no DB writes and no smoke scripts run. I
  haven't seen it rendered, so it's worth one more headless-Chrome screenshot
  after Render redeploys.

  - Palette: one :root block in shadcn zinc style: background #09090b, cards
    #111113 / #18181b, 1px #27272a borders, text #fafafa, muted #a1a1aa, and a
    soft blue #60a5fa as the only accent for links and focus rings. Radius is
    10px and the content is 1100px wide. color-scheme: dark makes native
    controls and scrollbars match. I checked the key colour pairs and all meet
    WCAG AA, from 18:1 for body text down to 4.8:1 for white on the red button.
  - Top bar and buttons: the top bar now has a 1px bottom border, a semibold app
    name, muted nav links that brighten on hover, an outlined role pill and a
    ghost Log out. Buttons follow shadcn: primary is near-white with dark text,
    secondary is dark zinc with a border, and destructive is red-600. All have
    focus rings and 150 ms transitions.
  - Inputs: dark backgrounds, 1px borders, a blue focus ring, and placeholders
    in the muted colour. The native select is restyled with a chevron drawn by
    CSS gradients, because the CSP blocks data: image URLs.
  - Badges and tables: badges are low-opacity tints with coloured text (grey
    Draft, amber Waiting, green Approved, red Rejected). Tables have thin row
    separators, muted uppercase headers, a slightly lighter row on hover, and
    right-aligned tabular-nums numbers.
  - Home page:
    - Upload buttons: the card-header "Upload a PO" button is gone; the top-bar
      link and the empty-state button remain.
    - Tiles: compact, with a small muted label and a coloured dot above a large
      number.
    - Dark equivalents: the banners, issues list, totals box (green tick or red
      cross), drop zone and history timeline keep their red/green meaning in
      toned-down form.
    - UI_TEST.md: updated in A4, G1 and M0.3, where colours and layout are
      described.