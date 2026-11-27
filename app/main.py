"""FastAPI app: logging, error handling and the health check."""
import logging
import sys
import uuid

import psycopg
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import config, db

# Everything the app logs goes to stdout (what Render's log viewer shows) with a timestamp.
logging.basicConfig(
    stream=sys.stdout,
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S%z",
)
log = logging.getLogger("app")

app = FastAPI(title="PEP Brands PO tool")

log.info(
    "Starting (APP_ENV=%s, DATABASE_URL set: %s)",
    config.APP_ENV,
    "yes" if config.DATABASE_URL else "no",
)


# --- Error handling -------------------------------------------------------------------------------

@app.middleware("http")
async def catch_unhandled_errors(request: Request, call_next):
    """Last line of defence: an exception no route handled becomes a friendly 500 with an error id.
    The traceback goes to the log only, under the same id, so a user's report can be matched to it.
    Keep this the outermost middleware (register any other middleware above it in this file)."""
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


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    """Expected errors (404, 405, and our own 401/403/409 later) all use the shape {"error": "..."}."""
    return JSONResponse(status_code=exc.status_code, content={"error": exc.detail}, headers=exc.headers)


# --- Routes ---------------------------------------------------------------------------------------

@app.get("/")
def hello():
    return {"message": "PEP Brands PO tool is running"}


@app.get("/health")
def health():
    """200 only if the database answers a query, 503 otherwise. Meant for us and uptime monitors;
    deliberately NOT set as Render's health check path (see docs/DEPLOY.md)."""
    if not config.DATABASE_URL:
        log.error("Health check failed: DATABASE_URL is not set")
        return unhealthy()
    try:
        with db.connect() as conn:
            conn.execute("SELECT 1")
    except psycopg.Error as exc:
        log.error("Health check failed: database unreachable: %s", exc)
        return unhealthy()
    return {"status": "ok", "database": "ok"}


def unhealthy() -> JSONResponse:
    return JSONResponse(status_code=503, content={"status": "error", "database": "unreachable"})
