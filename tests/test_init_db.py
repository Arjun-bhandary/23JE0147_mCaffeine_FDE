"""scripts/init_db.py: the --reset safety checks. None of these may reach the database."""
import sys

import pytest

from app import config, db
from scripts import init_db

POOLER_URL = "postgresql://postgres.abcdefghij:pw@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres"
DIRECT_URL = "postgresql://postgres:pw@db.abcdefghij.supabase.co:5432/postgres"


@pytest.mark.parametrize("url, ref", [
    (POOLER_URL, "abcdefghij"),
    (DIRECT_URL, "abcdefghij"),
    ("postgresql://postgres:pw@localhost:5432/postgres", None),
    ("not a url", None),
    ("", None),
])
def test_project_ref_comes_from_the_user_or_the_host(url, ref):
    assert init_db.project_ref(url) == ref


@pytest.fixture
def no_database(monkeypatch):
    """Point at a pooler URL, but make any connection attempt fail the test."""
    monkeypatch.setattr(config, "DATABASE_URL", POOLER_URL)
    monkeypatch.setenv("SEED_PASSWORD", "demo-password")

    def must_not_connect():
        raise AssertionError("init_db connected to the database")
    monkeypatch.setattr(db, "connect", must_not_connect)


def run(monkeypatch, *argv):
    monkeypatch.setattr(sys, "argv", ["init_db.py", *argv])
    return init_db.main()


@pytest.mark.parametrize("argv", [
    ["--reset"],                                   # no confirmation
    ["--reset", "--confirm", "someotherproject"],  # wrong project
    ["--confirm", "abcdefghij"],                   # --confirm without --reset
])
def test_reset_is_refused_without_the_matching_project_ref(no_database, monkeypatch, capsys, argv):
    assert run(monkeypatch, *argv) == 2
    err = capsys.readouterr().err
    assert err.startswith("Refusing:")
    assert "pw@" not in err and "pooler.supabase.com" not in err  # never prints the URL


def test_missing_seed_password_is_refused_before_connecting(no_database, monkeypatch):
    monkeypatch.setenv("SEED_PASSWORD", "")
    assert run(monkeypatch) == 2
