"""Create the tables and the four demo users. Safe to re-run: the second run changes nothing.

Run from the project root:
    .venv/bin/python scripts/init_db.py
    .venv/bin/python scripts/init_db.py --reset --confirm <supabase-project-ref>   # DELETES ALL DATA first
                                                                                # (tables and stored PDFs)

Reads DATABASE_URL and SEED_PASSWORD from the environment (.env locally) and never prints either.
Users that already exist are left exactly as they are; to change their password, use --reset.
Everything runs in one transaction, so a failure part-way leaves the database unchanged.
"""
import argparse
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # lets "import app" work when this file is run as a plain script

from app import config, db, storage  # noqa: E402
from app.auth import MAX_PASSWORD_BYTES, hash_password  # noqa: E402

SEED_USERS = [
    # username,  is_creator, is_approver
    ("creator1", True, False),
    ("creator2", True, False),
    ("approver1", False, True),
    ("lead1", True, True),
]

DROP_EVERYTHING = """
DROP TABLE IF EXISTS po_actions, line_items, purchase_orders, users CASCADE;
DROP FUNCTION IF EXISTS po_actions_append_only();
"""


def project_ref(database_url: str) -> str | None:
    """The Supabase project ref inside DATABASE_URL: the pooler's user is 'postgres.<ref>' and the
    direct host is 'db.<ref>.supabase.co'. None if neither is there."""
    parts = urlsplit(database_url)
    user, host = parts.username or "", parts.hostname or ""
    if user.startswith("postgres.") and len(user) > len("postgres."):
        return user.removeprefix("postgres.")
    if host.startswith("db.") and host.endswith(".supabase.co"):
        return host.removeprefix("db.").removesuffix(".supabase.co")
    return None


def refuse(message: str) -> int:
    print(f"Refusing: {message}", file=sys.stderr)
    return 2


def main() -> int:
    parser = argparse.ArgumentParser(description="Create the tables and the four demo users.")
    parser.add_argument("--reset", action="store_true", help="drop every table, and all data, first")
    parser.add_argument("--confirm", metavar="PROJECT_REF", help="required with --reset: the Supabase project ref")
    args = parser.parse_args()

    # Check everything before connecting, so a refused run never touches the database.
    if args.confirm and not args.reset:
        return refuse("--confirm is only used together with --reset")
    if args.reset:
        if not args.confirm:
            return refuse("--reset deletes all data; add --confirm <supabase-project-ref> to go ahead")
        if args.confirm != project_ref(config.DATABASE_URL):
            return refuse("--confirm does not match the project in DATABASE_URL; nothing was changed")

    password = os.environ.get("SEED_PASSWORD", "")
    if not password:
        return refuse("SEED_PASSWORD is not set")
    if len(password.encode()) > MAX_PASSWORD_BYTES:
        return refuse(f"SEED_PASSWORD is longer than bcrypt's {MAX_PASSWORD_BYTES}-byte limit")

    with db.connect() as conn:  # one transaction: commits at the end, rolls back on any error
        if args.reset:
            conn.execute(DROP_EVERYTHING)
            print("Reset: dropped all tables")
        conn.execute((ROOT / "db" / "schema.sql").read_text())
        print("Schema applied")
        for username, is_creator, is_approver in SEED_USERS:
            # Check first instead of INSERT ... ON CONFLICT, which would still use up an id each run.
            if conn.execute("SELECT 1 FROM users WHERE username = %s", (username,)).fetchone():
                print(f"  {username}: already exists, left unchanged")
                continue
            conn.execute(
                "INSERT INTO users (username, password_hash, is_creator, is_approver) VALUES (%s, %s, %s, %s)",
                (username, hash_password(password), is_creator, is_approver),
            )
            print(f"  {username}: created")

    if args.reset:  # the tables are gone, so their PDFs must go too
        try:
            print(f"Reset: removed {storage.delete_all()} PDFs from the storage bucket")
        except storage.StorageError:
            print("WARNING: couldn't empty the storage bucket (see the log line above); old PDFs remain",
                  file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
