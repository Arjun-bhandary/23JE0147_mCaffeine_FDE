"""Runs before any test module imports the app.

Unit tests must never touch a real database or use real secrets. These values are set before app.config
loads .env, and python-dotenv never overrides a variable that is already set, so whatever is in .env is
ignored for these three.
"""
import os

os.environ["DATABASE_URL"] = ""
os.environ["SESSION_SECRET"] = "test-only-session-secret-" + "x" * 32
os.environ["APP_ENV"] = "development"
