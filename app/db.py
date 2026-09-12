"""SQLite store for the signup page: one row per account, password kept only as a salted
scrypt hash. Each call opens its own short-lived connection so the FastAPI threadpool can
call it concurrently."""

from __future__ import annotations

import base64
import hashlib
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
"""

SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**14, 8, 1


class DuplicateEmail(Exception):
    """Raised when a signup uses an email that already has an account."""


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32
    )
    b64 = lambda raw: base64.b64encode(raw).decode("ascii")
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${b64(salt)}${b64(digest)}"


def connect(path: str | os.PathLike[str]) -> sqlite3.Connection:
    pathlib.Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    return con


def init(path: str | os.PathLike[str]) -> None:
    with connect(path) as con:
        con.executescript(SCHEMA)


def create_user(
    path, *, email: str, full_name: str, password: str, ip: str | None, user_agent: str | None
) -> dict:
    """Insert the user and return the public view of the row. Raises DuplicateEmail."""
    created_at = datetime.now(UTC).replace(microsecond=0).isoformat()
    with connect(path) as con:
        try:
            cur = con.execute(
                "INSERT INTO users (email, full_name, password_hash, created_at, signup_ip,"
                " signup_user_agent) VALUES (?, ?, ?, ?, ?, ?)",
                (email, full_name, hash_password(password), created_at, ip, user_agent),
            )
        except sqlite3.IntegrityError as exc:
            raise DuplicateEmail(email) from exc
    return {"id": cur.lastrowid, "email": email, "full_name": full_name, "created_at": created_at}
