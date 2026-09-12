"""SQLite store for the portal.

Two tables:
  users   one row per account created on the signup page. The password is never stored;
          only a salted scrypt hash is.
  logins  one row per sign-in attempt, succeeded or not, so every login is traceable.

Every function opens its own short-lived connection, so the FastAPI threadpool can call
them concurrently without sharing a connection across threads.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import pathlib
import sqlite3
from datetime import UTC, datetime

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id                INTEGER PRIMARY KEY AUTOINCREMENT,
  email             TEXT    NOT NULL UNIQUE,
  full_name         TEXT    NOT NULL,
  password_hash     TEXT    NOT NULL,
  created_at        TEXT    NOT NULL,
  signup_ip         TEXT,
  signup_user_agent TEXT
);
CREATE TABLE IF NOT EXISTS logins (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id    INTEGER REFERENCES users(id),
  email      TEXT    NOT NULL,
  succeeded  INTEGER NOT NULL,
  at         TEXT    NOT NULL,
  ip         TEXT,
  user_agent TEXT
);
CREATE INDEX IF NOT EXISTS logins_email_at ON logins(email, at);
"""

SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**14, 8, 1


class DuplicateEmail(Exception):
    """Raised when a signup uses an email that already has an account."""


def _now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32
    )
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt_b64, digest_b64 = stored.split("$")
        if algo != "scrypt":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
    except (ValueError, TypeError):
        return False
    actual = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=int(n), r=int(r), p=int(p), dklen=len(expected)
    )
    return hmac.compare_digest(actual, expected)


def connect(path: str | os.PathLike[str]) -> sqlite3.Connection:
    pathlib.Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    return con


def init(path: str | os.PathLike[str]) -> None:
    with connect(path) as con:
        con.executescript(SCHEMA)


def _public(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "email": row["email"],
        "full_name": row["full_name"],
        "created_at": row["created_at"],
    }


def create_user(
    path, *, email: str, full_name: str, password: str, ip: str | None, user_agent: str | None
) -> dict:
    """Insert the user and return the public view of the row. Raises DuplicateEmail."""
    with connect(path) as con:
        try:
            cur = con.execute(
                "INSERT INTO users (email, full_name, password_hash, created_at, signup_ip,"
                " signup_user_agent) VALUES (?, ?, ?, ?, ?, ?)",
                (email, full_name, hash_password(password), _now(), ip, user_agent),
            )
        except sqlite3.IntegrityError as exc:
            raise DuplicateEmail(email) from exc
        row = con.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,)).fetchone()
    return _public(row)


def authenticate(
    path, *, email: str, password: str, ip: str | None, user_agent: str | None
) -> dict | None:
    """Check the credentials, record the attempt either way, return the user on success."""
    with connect(path) as con:
        row = con.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        ok = bool(row) and verify_password(password, row["password_hash"])
        con.execute(
            "INSERT INTO logins (user_id, email, succeeded, at, ip, user_agent)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (row["id"] if row else None, email, int(ok), _now(), ip, user_agent),
        )
    return _public(row) if ok else None


def list_users(path) -> list[dict]:
    with connect(path) as con:
        rows = con.execute("SELECT * FROM users ORDER BY id").fetchall()
    return [_public(r) for r in rows]


def list_logins(path, limit: int = 100) -> list[dict]:
    with connect(path) as con:
        rows = con.execute(
            "SELECT id, user_id, email, succeeded, at, ip, user_agent FROM logins"
            " ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def count_users(path) -> int:
    with connect(path) as con:
        return con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
