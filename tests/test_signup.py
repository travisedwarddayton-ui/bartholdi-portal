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
    assert "password" not in body and "password_hash" not in body

    con = sqlite3.connect(db_path)
    row = con.execute(
        "SELECT email, password_hash, created_at, signup_ip, signup_user_agent"
        " FROM users WHERE email = ?",
        ("ada@example.com",),
    ).fetchone()
    tables = {t[0] for t in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    con.close()
    assert row is not None
    cols = [c[1] for c in sqlite3.connect(db_path).execute("PRAGMA table_info(users)")]
    assert cols == ["id", "email", "password_hash", "created_at", "signup_ip", "signup_user_agent"]
    assert row[1].startswith("scrypt$") and "correct horse" not in row[1]
    assert row[2].endswith("+00:00")
    assert row[3] == "testclient"
    assert tables == {"users", "sqlite_sequence"}


def test_any_non_empty_password_is_accepted(env):
    client, _ = env
    r = client.post("/api/signup", json={"email": "one@y.io", "password": "1"})
    assert r.status_code == 201, r.text


def test_duplicate_email_is_rejected(env):
    client, db_path = env
    r = client.post(
        "/api/signup",
        json={"email": "ada@example.com", "password": "another pass"},
    )
    assert r.status_code == 409
    con = sqlite3.connect(db_path)
    n = con.execute("SELECT COUNT(*) FROM users WHERE email='ada@example.com'").fetchone()[0]
    con.close()
    assert n == 1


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
