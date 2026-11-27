"""FastAPI app: logging, sessions, error handling, the health check and the API routers."""
import logging
import sys
import uuid
from contextlib import asynccontextmanager

import psycopg
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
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


@app.middleware("http")
async def catch_unhandled_errors(request: Request, call_next):
    """Last line of defence: an exception no route handled becomes a friendly 500 with an error id.
    The traceback goes to the log only, under the same id, so a user's report can be matched to it.
    Registered last, so it wraps every other middleware."""
    try:
        return await call_next(request)
    except Exception:
        error_id = uuid.uuid4().hex[:8]
        log.exception("Unhandled error %s on %s %s", error_id, request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={
                "error": "Something went wrong on our side. Please try again; "
                "if it keeps happening, send us this error id.",
                "error_id": error_id,
            },
        )


# --- Expected errors: always {"error": "..."} -----------------------------------------------------

@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    """404, 405 and our own 401/403/409/422 all use the shape {"error": "..."}."""
    return JSONResponse(status_code=exc.status_code, content={"error": exc.detail}, headers=exc.headers)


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


@app.get("/")
def hello():
    return {"message": "PEP Brands PO tool is running"}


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
