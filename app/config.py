"""Settings, read from environment variables.

Locally, python-dotenv fills them from .env in the project root. On Render there is no .env file;
the values come from the service's Environment tab. Values are never logged, only whether they are set.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

# Explicit path, because load_dotenv() with no argument also searches parent folders.
# Real environment variables win over .env (override=False is the default).
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

APP_ENV = os.environ.get("APP_ENV", "development")  # "production" on Render

# Not required at startup: without it the app still runs and /health reports 503.
DATABASE_URL = os.environ.get("DATABASE_URL", "")

# Required: signs the session cookie. app/main.py refuses to start without it.
SESSION_SECRET = os.environ.get("SESSION_SECRET", "")

# PDF storage (Supabase Storage). Not required at startup: without them uploads answer 502.
SUPABASE_URL = os.environ.get("SUPABASE_URL", "")
SUPABASE_SERVICE_ROLE_KEY = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")  # server-only secret key
STORAGE_BUCKET = os.environ.get("STORAGE_BUCKET", "")
