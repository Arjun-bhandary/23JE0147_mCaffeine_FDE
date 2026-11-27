# Deploy: Render + Supabase

## Supabase (Arjun)

- **Region:** Singapore (ap-southeast-1), the same region as the Render service.
- **`DATABASE_URL`:** Project > Connect > **Session pooler** URI (port 5432), with `?sslmode=require` appended.
  - Not the direct `db.<ref>.supabase.co` host: it is IPv6-only and Render can't reach it.
  - Not the transaction pooler (port 6543): it breaks psycopg's prepared statements.
- **Storage (Phase 2):** a private bucket. Its name goes in `STORAGE_BUCKET`. The service_role key is
  server-only and never goes in the browser.
- **Free projects pause after about a week idle.** Dashboard > Restore project, then wait for `/health` to
  return 200.

## Render web service

| Setting | Value |
|---|---|
| Source | this GitHub repo, branch `main`, auto-deploy on |
| Runtime | Python 3 (native, no Docker). The version comes from `.python-version` (3.12.7). If the build log shows another version, add env var `PYTHON_VERSION=3.12.7`. |
| Region / plan | Singapore / Free |
| Build command | `pip install -r requirements.txt` |
| Start command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips '*'` |
| Health Check Path | **leave empty** (see below) |

- **Start command:**
  - It is the only place the app binds `0.0.0.0`. Locally uvicorn's default `127.0.0.1` is used.
  - `--forwarded-allow-ips '*'` trusts the `X-Forwarded-*` headers from Render's proxy. That's safe because
    the proxy is the only way in, and it gives us the real client IP and `https` scheme.
- **Why no health check path:** Render uses it to decide whether a deploy succeeded and whether to restart
  the instance. With the DB down, deploys would fail and the app would restart-loop, so users would see
  Render's error page instead of our friendly errors and logs. `/health` (200 only when the DB answers,
  503 otherwise) is for us and an uptime monitor.
- **Env vars** go in the Environment tab, never in git:

  | Variable | From |
  |---|---|
  | `APP_ENV=production` | Phase 0 |
  | `DATABASE_URL` | Phase 0 |
  | `SESSION_SECRET` | Phase 1 |
  | `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `STORAGE_BUCKET` | Phase 2 |

  `SEED_PASSWORD` is only needed where `scripts/init_db.py` runs.
- **Free tier:** it sleeps when idle, so the first request can take 30-60 s. Local files are wiped on
  restart, which is why PDFs go to Supabase Storage.

## Phase 0 check on Render

1. Deploy without `DATABASE_URL`: `GET /health` returns **503**, and the log shows
   `Health check failed: DATABASE_URL is not set`.
2. Add `DATABASE_URL`; Render redeploys. `GET /health` returns **200** `{"status": "ok", "database": "ok"}`.

## Local

```
cp .env.example .env                              # Arjun fills in the values
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/uvicorn app.main:app --reload           # http://127.0.0.1:8000
.venv/bin/pytest
```
