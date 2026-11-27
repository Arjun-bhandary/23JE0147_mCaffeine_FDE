"""FastAPI app: logging, sessions, error handling, the health check and the API routers."""
import logging
import sys
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import psycopg
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.sessions import SessionMiddleware

from app import auth, config, db, pos

# Everything the app logs goes to stdout (what Render's log viewer shows) with a timestamp.
logging.basicConfig(
    stream=sys.stdout,
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S%z",
)
log = logging.getLogger("app")
request_log = logging.getLogger("app.request")

# Fail fast: without a stable secret every restart would silently log everyone out, and a short one
# could be guessed, letting someone forge a cookie for any user id.
if len(config.SESSION_SECRET) < 32:
    raise RuntimeError("SESSION_SECRET must be set to a random string of at least 32 characters. Not starting.")

@asynccontextmanager
async def lifespan(app: FastAPI):
    yield               # the app runs here
    db.close_pool()     # on shutdown, close the pooled database connections


app = FastAPI(title="PEP Brands PO tool", lifespan=lifespan)

log.info(
    "Starting (APP_ENV=%s, DATABASE_URL set: %s, storage configured: %s)",
    config.APP_ENV,
    "yes" if config.DATABASE_URL else "no",
    "yes" if config.SUPABASE_URL and config.SUPABASE_SERVICE_ROLE_KEY and config.STORAGE_BUCKET else "no",
)


# --- Middleware (the last one registered runs first) ----------------------------------------------

app.add_middleware(
    SessionMiddleware,
    secret_key=config.SESSION_SECRET,
    max_age=8 * 60 * 60,                        # 8 h; older cookies are rejected even if replayed
    same_site="lax",                            # not sent on cross-site POSTs, which blocks CSRF
    https_only=config.APP_ENV == "production",  # Secure flag on Render; plain http works locally
)


# Pages may load scripts, styles and data only from this site; no inline scripts or styles; and no other
# site may show our pages in a frame (clickjacking).
CONTENT_SECURITY_POLICY = "default-src 'self'; frame-ancestors 'none'"


@app.middleware("http")
async def every_request(request: Request, call_next):
    """Wraps every request (registered last, so it is the outermost middleware):
    - an exception no route handled becomes a friendly 500 with an error id; the traceback goes to the
      log only, under the same id, so a user's report can be matched to it;
    - every response, error or not, gets the security headers;
    - one log line per request: method, path, status, milliseconds, user id (or '-'). The path only:
      never the query string, the body or cookies, which could hold tokens or passwords."""
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        error_id = uuid.uuid4().hex[:8]
        log.exception("Unhandled error %s on %s %s", error_id, request.method, request.url.path)
        response = JSONResponse(
            status_code=500,
            content={
                "error": "Something went wrong on our side. Please try again; "
                "if it keeps happening, send us this error id.",
                "error_id": error_id,
            },
        )
    response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
    response.headers["X-Content-Type-Options"] = "nosniff"  # browsers must trust our Content-Type, not guess
    request_log.info(
        "%s %s %s %dms user=%s", request.method, request.url.path, response.status_code,
        (time.perf_counter() - started) * 1000, getattr(request.state, "user_id", None) or "-",
    )
    return response


# --- Expected errors: always {"error": "..."} -----------------------------------------------------

@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    """404, 405 and our own 401/403/409/422 all use the shape {"error": "..."}."""
    return JSONResponse(status_code=exc.status_code, content={"error": exc.detail}, headers=exc.headers)


@app.exception_handler(psycopg.OperationalError)
async def database_unavailable(request: Request, exc: psycopg.OperationalError):
    """The database can't be reached (down, paused, out of connections, or no free pooled connection in
    5 s). Say so plainly with a 503 instead of a generic 500, and log the reason: the first thing to look
    for in docs/RUNBOOK.md. psycopg's message names the host and user, never the password."""
    log.error("Database unavailable on %s %s: %s", request.method, request.url.path, exc)
    return JSONResponse(status_code=503, content={"error": "The database isn't available just now. "
                                                           "Please try again in a minute."})


@app.exception_handler(pos.IssuesError)
async def issues_error(request: Request, exc: pos.IssuesError):
    """422 with every problem listed per field, so the form can highlight each one."""
    return JSONResponse(status_code=422, content={"error": exc.message, "issues": exc.issues})


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    """Body FastAPI couldn't parse (bad JSON, wrong types). FastAPI's own reply echoes the input back,
    which could include a password, so we list only the field and the problem."""
    issues = [
        {"field": ".".join(str(part) for part in err["loc"] if part != "body"), "message": err["msg"]}
        for err in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"error": "Some fields are missing or invalid.", "issues": issues})


# --- Routes ---------------------------------------------------------------------------------------

app.include_router(auth.router)
app.include_router(pos.router)


@app.get("/health")
def health():
    """200 only if the database answers a query, 503 otherwise. Meant for us and uptime monitors;
    deliberately NOT set as Render's health check path (see docs/DEPLOY.md)."""
    try:
        with db.connect() as conn:
            conn.execute("SELECT 1")
    except psycopg.Error as exc:
        log.error("Health check failed: %s", exc)
        return JSONResponse(status_code=503, content={"status": "error", "database": "unreachable"})
    return {"status": "ok", "database": "ok"}


@app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
def unknown_api_path(rest: str):
    """An /api address that doesn't exist answers in JSON like the rest of the API, not with a web page."""
    raise HTTPException(status_code=404, detail="Not found.")


# The web pages: only the static folder is served. Mounted last, so every route above wins.
# html=True serves index.html for "/" and static/404.html for any other unknown address.
app.mount("/", StaticFiles(directory=Path(__file__).resolve().parent.parent / "static", html=True), name="static")
