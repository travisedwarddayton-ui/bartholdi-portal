"""asb.realtimedata.ai is the signup page and nothing else. Runs against a temporary
database file so nothing here touches data/portal.db."""

from __future__ import annotations

import importlib
import os
import sqlite3

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    db_path = tmp_path_factory.mktemp("db") / "portal.db"
    os.environ["PORTAL_DB"] = str(db_path)
    from app import main

    importlib.reload(main)
    return TestClient(main.app), db_path


def test_root_is_the_signup_page(env):
    client, _ = env
    r = client.get("/")
    assert r.status_code == 200
    assert 'id="signup-form"' in r.text and "Sign up" in r.text
    assert "/login" not in r.text
    assert "Confirm the account" in r.text and "Create your account" not in r.text
    assert "Thank you for confirming." in r.text and 'id="close-button"' in r.text
    assert "Your account is ready" not in r.text and "We saved" not in r.text
    assert r.text.count("<input ") == 2 and 'id="email"' in r.text and 'id="password"' in r.text


def test_signup_alias_redirects_to_root(env):
    client, _ = env
    r = client.get("/signup", follow_redirects=False)
    assert r.status_code == 307 and r.headers["location"] == "/"


def test_signup_stores_user_in_sqlite(env):
    client, db_path = env
    r = client.post(
        "/api/signup",
        json={"email": "Ada@Example.com", "password": "correct horse"},
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["email"] == "ada@example.com"
    assert "password" not in body

    con = sqlite3.connect(db_path)
    row = con.execute(
        "SELECT email, password, created_at, signup_ip, signup_user_agent"
        " FROM users WHERE email = ?",
        ("ada@example.com",),
    ).fetchone()
    tables = {t[0] for t in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    con.close()
    assert row is not None
    cols = [c[1] for c in sqlite3.connect(db_path).execute("PRAGMA table_info(users)")]
    assert cols == ["id", "email", "password", "created_at", "signup_ip", "signup_user_agent"]
    assert row[1] == "correct horse"
    assert row[2].endswith("+00:00")
    assert row[3] == "testclient"
    assert tables == {"users", "sqlite_sequence"}


def test_any_non_empty_password_is_accepted(env):
    client, _ = env
    r = client.post("/api/signup", json={"email": "one@y.io", "password": "1"})
    assert r.status_code == 201, r.text


def test_duplicate_email_is_allowed(env):
    client, db_path = env
    r = client.post(
        "/api/signup",
        json={"email": "ada@example.com", "password": "another pass"},
    )
    assert r.status_code == 201, r.text
    con = sqlite3.connect(db_path)
    rows = con.execute(
        "SELECT password FROM users WHERE email='ada@example.com' ORDER BY id"
    ).fetchall()
    unique_indexes = [i for i in con.execute("PRAGMA index_list(users)") if i[2]]
    con.close()
    assert [p[0] for p in rows] == ["correct horse", "another pass"]
    assert unique_indexes == []


def test_legacy_unique_email_database_is_migrated_in_place(tmp_path):
    """Databases created before duplicates were allowed carry UNIQUE(email). init() must
    rebuild them keeping every row and id, and new signups must keep counting upward."""
    from app import db

    path = tmp_path / "legacy.db"
    con = sqlite3.connect(path)
    con.executescript(
        """
        CREATE TABLE users (
          id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT NOT NULL UNIQUE,
          password TEXT NOT NULL, created_at TEXT NOT NULL,
          signup_ip TEXT, signup_user_agent TEXT);
        INSERT INTO users VALUES (2,'a@x.io','p1','2026-09-12T11:20:36+00:00','::1','ua');
        INSERT INTO users VALUES (4,'b@x.io','p2','2026-09-12T14:16:12+00:00','1.2.3.4','ua2');
        """
    )
    con.commit(); con.close()

    db.init(path)
    db.init(path)  # idempotent: a second worker starting finds nothing to do

    con = sqlite3.connect(path)
    rows = con.execute("SELECT * FROM users ORDER BY id").fetchall()
    assert rows == [
        (2, "a@x.io", "p1", "2026-09-12T11:20:36+00:00", "::1", "ua"),
        (4, "b@x.io", "p2", "2026-09-12T14:16:12+00:00", "1.2.3.4", "ua2"),
    ]
    assert [i for i in con.execute("PRAGMA index_list(users)") if i[2]] == []
    tables = {t[0] for t in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert tables == {"users", "sqlite_sequence"}
    con.close()

    first = db.create_user(path, email="a@x.io", password="p3", ip=None, user_agent=None)
    second = db.create_user(path, email="a@x.io", password="p4", ip=None, user_agent=None)
    assert (first["id"], second["id"]) == (5, 6)


@pytest.mark.parametrize(
    "payload,fragment",
    [
        ({"email": "", "password": "long enough"}, "valid email"),
        ({"email": "not-an-email", "password": "long enough"}, "valid email"),
        ({"email": "x@y.io", "password": ""}, "your password"),
    ],
)
def test_invalid_signup_is_rejected(env, payload, fragment):
    client, _ = env
    r = client.post("/api/signup", json=payload)
    assert r.status_code == 422
    assert fragment in r.json()["detail"]


@pytest.mark.parametrize(
    "path",
    ["/login", "/api/login", "/api/users", "/api/logins", "/healthz", "/docs", "/openapi.json"],
)
def test_nothing_else_answers(env, path):
    client, _ = env
    assert client.get(path).status_code == 404
