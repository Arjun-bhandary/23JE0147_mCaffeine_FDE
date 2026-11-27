# CLAUDE.md

PO approval tool for the PEP Brands FDE take-home. The full plan is in `docs/PLAN.md` and deploy notes are in
`docs/DEPLOY.md`. The brief is `_brief/brief.pdf` (gitignored, never commit it).

## How we work

- **At the start of every phase, re-read this file and `docs/PLAN.md`.** They are not auto-loaded in this setup.
- **Commit at the end of every phase.** Smaller commits inside a phase are fine. Never push: the coordinating
  session pushes and Arjun handles accounts and secrets.
- Arjun must be able to explain every line. Write the plainest code that meets the requirement.
- No libraries beyond the approved list below without asking first.

## Stack

- Python 3.12.7 + FastAPI, one service. Every rule lives in the JSON API under `/api`.
- UI: static HTML + vanilla JS calling `/api` with `fetch`. No Jinja, no framework, no build step.
- Postgres on Supabase, psycopg 3 with a small `psycopg_pool` pool (max 4, opened lazily, connections checked on
  checkout) inside `app/db.py`, plain SQL in `db/schema.sql`. No ORM, no migration tool.
- PDFs in a private Supabase Storage bucket via the `supabase` client, opened through short-lived signed URLs.
- Own login: bcrypt + Starlette `SessionMiddleware` (signed cookie with the user id + `session_version`;
  logout bumps the version, ending that user's sessions everywhere). No sessions table, no JWT.
- pdfplumber for the text layer. Dates via `datetime.strptime` over a fixed list of day-first formats (no dateutil).
- Config from `os.environ` (python-dotenv for local only). stdlib logging to stdout.
- Render free tier, native Python runtime (no Docker).
- Approved libraries: fastapi, uvicorn, itsdangerous, python-multipart, psycopg[binary], psycopg-pool, bcrypt,
  supabase, pdfplumber, python-dotenv; pytest and fpdf2 (dev only: tests and test fixtures).

## Non-negotiables

- **Every rule is enforced on the server.** Assume someone calls the API with curl.
- **Authorization rules live only in `app/permissions.py`.** Authentication (401) lives only in `app/auth.py`.
- **Money:** `Decimal` in Python, `NUMERIC` in Postgres, strings in JSON. Never float. FastAPI encodes
  `Decimal` as float in plain dicts, so serialise money explicitly.
- **Dates:** stored ISO, shown DD-MM-YYYY, parsed day-first.
- **Secrets:** none in code, git history, logs or chat. `.env.example` has names only. Log whether a setting
  is set, never its value. Always connect through `app/db.connect()`: a malformed `DATABASE_URL` makes psycopg
  quote part of the URL (possibly the password) in its error, and `connect()` replaces that message.
- **NEVER open, cat, print, grep, source, diff or otherwise read `.env`.** Arjun manages it. Only check that it
  exists (`test -e .env`). Never print `os.environ` or config values.
- **Users never see a stack trace.** Unhandled errors return `{"error", "error_id"}`, and the traceback goes to
  the log with the same error id.
- **Error bodies:** always `{"error": "..."}`, plus `"issues": [...]` for failed checks.

## Status-code precedence (first failing rule wins)

- **approve / reject:** 401 not logged in -> 403 not an Approver -> 404 not visible -> 403 own PO -> 409 not
  SUBMITTED -> 422 empty reason
- **upload:** 401 -> 403 not a Creator -> 413 > 5 MB -> 415 not a PDF -> 422 no file / unreadable file -> 409 PO
  number exists -> 502 storage failed
- **everything else:** 401 -> 404 not visible -> 403 not your action -> 409 wrong status / duplicate -> 422
  invalid input

Visible = `created_by = me OR (me.is_approver AND status <> 'DRAFT')`. Parse request bodies leniently (all
fields optional) and check them in our code, so FastAPI's 422 never pre-empts 401/403/404.

## Commands

- Install: `.venv/bin/pip install -r requirements-dev.txt`
- Run locally: `.venv/bin/uvicorn app.main:app --reload`. This binds 127.0.0.1:8000. Never bind 0.0.0.0
  locally; only the Render start command uses `0.0.0.0:$PORT`.
- Tests: `.venv/bin/pytest`
