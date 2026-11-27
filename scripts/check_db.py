"""Database self-check, run against whatever DATABASE_URL points at:

    .venv/bin/python scripts/check_db.py

- Row level security is on for every table and has no policies (and the anon role, which Supabase's
  REST API uses, sees no rows).
- Every password hash is bcrypt ($2b$).
- po_actions is append-only: UPDATE, DELETE and TRUNCATE fail in the database itself.
- A REJECT history row without a reason is refused by the database.
- A fingerprint of the users table and the schema, to show that re-running init_db.py changes nothing.

It leaves nothing behind: the throwaway PO and history row it needs are inserted inside a transaction
that is always rolled back. It never prints DATABASE_URL or password hashes (only their first 7 characters).
"""
import sys
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # lets "import app" work
from app import db  # noqa: E402

TABLES = ["line_items", "po_actions", "purchase_orders", "users"]
THROWAWAY_PDF_PATH = "check_db/throwaway.pdf"

FINGERPRINT_SQL = """
SELECT md5(concat_ws(' | ',
    (SELECT string_agg(concat_ws(',', id, username, is_creator, is_approver, password_hash,
                                 session_version, created_at), ';' ORDER BY id) FROM users),
    (SELECT last_value FROM pg_sequences WHERE schemaname = 'public' AND sequencename = 'users_id_seq'),
    (SELECT string_agg(table_name || '.' || column_name || ' ' || data_type || ' ' || is_nullable
                       || ' ' || coalesce(column_default, ''), ';' ORDER BY table_name, ordinal_position)
       FROM information_schema.columns WHERE table_schema = 'public'),
    (SELECT string_agg(conname || ' ' || pg_get_constraintdef(oid), ';' ORDER BY conname)
       FROM pg_constraint WHERE connamespace = 'public'::regnamespace),
    (SELECT string_agg(pg_get_triggerdef(oid), ';' ORDER BY tgname)
       FROM pg_trigger WHERE tgrelid = 'public.po_actions'::regclass AND NOT tgisinternal),
    (SELECT md5(prosrc) FROM pg_proc WHERE proname = 'po_actions_append_only'),
    (SELECT string_agg(relname || '=' || relrowsecurity, ';' ORDER BY relname)
       FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'r')
)) AS fingerprint
"""

results: list[bool] = []


def report(ok: bool, what: str, detail: str = "") -> None:
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {what}" + (f"  ({detail})" if detail else ""))


def expect_db_error(conn, what: str, sql: str, params, error_class) -> None:
    """Run sql inside a savepoint and pass only if the database refuses it with error_class."""
    try:
        with conn.transaction():  # savepoint: an error here doesn't abort the outer transaction
            conn.execute(sql, params)
        report(False, what, "the database allowed it")
    except error_class as exc:
        report(True, what, f"{type(exc).__name__}: {exc.diag.message_primary}")


def main() -> int:
    with db.connect() as conn:
        # 1. Row level security on every table, no policies.
        rows = conn.execute(
            """SELECT c.relname, c.relrowsecurity,
                      (SELECT count(*) FROM pg_policies p
                        WHERE p.schemaname = 'public' AND p.tablename = c.relname) AS policies
                 FROM pg_class c
                WHERE c.relnamespace = 'public'::regnamespace AND c.relkind = 'r'
                ORDER BY c.relname"""
        ).fetchall()
        found = {r["relname"]: r for r in rows}
        report(sorted(found) == TABLES, "exactly our four tables exist in public", ", ".join(sorted(found)))
        for name in TABLES:
            r = found.get(name)
            report(bool(r and r["relrowsecurity"] and r["policies"] == 0),
                   f"RLS enabled, no policies: {name}",
                   f"relrowsecurity={r and r['relrowsecurity']}, policies={r and r['policies']}")

        # 2. Password hashes.
        users = conn.execute(
            "SELECT username, is_creator, is_approver, left(password_hash, 7) AS prefix, session_version"
            " FROM users ORDER BY id"
        ).fetchall()
        for u in users:
            report(u["prefix"].startswith("$2b$"), f"bcrypt hash: {u['username']}",
                   f"starts {u['prefix']}..., creator={u['is_creator']}, approver={u['is_approver']}, "
                   f"session_version={u['session_version']}")

        print(f"STATE fingerprint of users + schema: {conn.execute(FINGERPRINT_SQL).fetchone()['fingerprint']}")

    # 3. Append-only history and the reject-reason rule, on throwaway rows that are always rolled back.
    with db.connect() as conn:
        try:
            user_id = conn.execute("SELECT id FROM users ORDER BY id LIMIT 1").fetchone()["id"]
            po_id = conn.execute(
                "INSERT INTO purchase_orders (created_by, extraction_method, pdf_path, pdf_filename)"
                " VALUES (%s, 'manual', %s, 'throwaway.pdf') RETURNING id",
                (user_id, THROWAWAY_PDF_PATH),
            ).fetchone()["id"]
            conn.execute(
                "INSERT INTO po_actions (po_id, actor_id, action, to_status) VALUES (%s, %s, 'CREATE', 'DRAFT')",
                (po_id, user_id),
            )
            report(True, "throwaway PO + CREATE history row inserted (will be rolled back)")
            raise_exc = psycopg.errors.RaiseException
            expect_db_error(conn, "UPDATE on po_actions is refused",
                            "UPDATE po_actions SET remark = 'edited' WHERE po_id = %s", (po_id,), raise_exc)
            expect_db_error(conn, "DELETE on po_actions is refused",
                            "DELETE FROM po_actions WHERE po_id = %s", (po_id,), raise_exc)
            expect_db_error(conn, "TRUNCATE on po_actions is refused", "TRUNCATE po_actions", None, raise_exc)
            expect_db_error(conn, "REJECT with a blank reason is refused",
                            "INSERT INTO po_actions (po_id, actor_id, action, from_status, to_status, remark)"
                            " VALUES (%s, %s, 'REJECT', 'SUBMITTED', 'REJECTED', '   ')",
                            (po_id, user_id), psycopg.errors.CheckViolation)

            # What Supabase's REST API would see: it runs queries as the 'anon' role.
            try:
                with conn.transaction():
                    conn.execute("SET LOCAL ROLE anon")
                    seen = conn.execute("SELECT count(*) AS n FROM users").fetchone()["n"]
                    report(seen == 0, "anon role (Supabase REST API) sees no rows in users", f"{seen} rows")
            except psycopg.errors.InsufficientPrivilege as exc:
                report(True, "anon role (Supabase REST API) can't read users at all", exc.diag.message_primary)
        finally:
            conn.rollback()

    with db.connect() as conn:
        left = conn.execute("SELECT count(*) AS n FROM purchase_orders WHERE pdf_path = %s",
                            (THROWAWAY_PDF_PATH,)).fetchone()["n"]
        report(left == 0, "throwaway rows are gone after the rollback", f"{left} left")

    print(f"\n{results.count(True)} passed, {results.count(False)} failed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
