"""Signup stores the user in SQLite; login checks the same table and records every attempt.

Runs against a temporary database file so nothing here touches data/portal.db.
"""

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


def test_signup_page_renders(env):
    client, _ = env
    r = client.get("/signup")
    assert r.status_code == 200
    assert 'id="signup-form"' in r.text
    assert "Sign up" in r.text


def test_root_redirects_to_signup(env):
    client, _ = env
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 307 and r.headers["location"] == "/signup"


def test_signup_stores_user_in_sqlite(env):
    client, db_path = env
    r = client.post(
        "/api/signup",
        json={
            "full_name": "  Ada   Lovelace ",
            "email": "Ada@Example.com",
            "password": "correct horse",
        },
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["email"] == "ada@example.com"
    assert body["full_name"] == "Ada Lovelace"
    assert "password" not in body and "password_hash" not in body

    con = sqlite3.connect(db_path)
    row = con.execute(
        "SELECT email, full_name, password_hash, created_at, signup_ip, signup_user_agent"
        " FROM users WHERE email = ?",
        ("ada@example.com",),
    ).fetchone()
    con.close()
    assert row is not None
    assert row[2].startswith("scrypt$") and "correct horse" not in row[2]
    assert row[3].endswith("+00:00")
    assert row[4] == "testclient"


def test_duplicate_email_is_rejected(env):
    client, db_path = env
    r = client.post(
        "/api/signup",
        json={"full_name": "Ada Again", "email": "ada@example.com", "password": "another pass"},
    )
    assert r.status_code == 409
    con = sqlite3.connect(db_path)
    assert (
        con.execute("SELECT COUNT(*) FROM users WHERE email='ada@example.com'").fetchone()[0] == 1
    )
    con.close()


@pytest.mark.parametrize(
    "payload,fragment",
    [
        ({"full_name": "", "email": "x@y.io", "password": "long enough"}, "full name"),
        ({"full_name": "X", "email": "not-an-email", "password": "long enough"}, "valid email"),
        ({"full_name": "X", "email": "x@y.io", "password": "short"}, "at least 8"),
    ],
)
def test_invalid_signup_is_rejected(env, payload, fragment):
    client, _ = env
    r = client.post("/api/signup", json=payload)
    assert r.status_code == 422
    assert fragment in r.json()["detail"]


def test_users_endpoint_lists_the_account(env):
    client, _ = env
    emails = [u["email"] for u in client.get("/api/users").json()]
    assert emails == ["ada@example.com"]


def test_login_with_stored_credentials(env):
    client, db_path = env
    r = client.post("/api/login", json={"email": "ADA@example.com", "password": "correct horse"})
    assert r.status_code == 200
    assert r.json()["user"]["full_name"] == "Ada Lovelace"

    r = client.post("/api/login", json={"email": "ada@example.com", "password": "wrong"})
    assert r.status_code == 401

    con = sqlite3.connect(db_path)
    rows = con.execute("SELECT email, succeeded, user_id FROM logins ORDER BY id").fetchall()
    con.close()
    assert rows[-2] == ("ada@example.com", 1, 1)
    assert rows[-1] == ("ada@example.com", 0, 1)


def test_healthz_counts_users(env):
    client, _ = env
    assert client.get("/healthz").json()["users"] == 1
