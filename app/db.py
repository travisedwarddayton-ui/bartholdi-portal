"""SQLite store for the signup page: one row per account, email and password as entered.

Plain storage is a stated requirement for this demo (student education population). Each
call opens its own short-lived connection so the FastAPI threadpool can call it concurrently.
"""

from __future__ import annotations

import os
import pathlib
import sqlite3
from datetime import UTC, datetime

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id                INTEGER PRIMARY KEY AUTOINCREMENT,
  email             TEXT    NOT NULL UNIQUE,
  password          TEXT    NOT NULL,
  created_at        TEXT    NOT NULL,
  signup_ip         TEXT,
  signup_user_agent TEXT
);
"""


class DuplicateEmail(Exception):
    """Raised when a signup uses an email that already has an account."""


def connect(path: str | os.PathLike[str]) -> sqlite3.Connection:
    pathlib.Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    return con


def init(path: str | os.PathLike[str]) -> None:
    with connect(path) as con:
        con.executescript(SCHEMA)


def create_user(path, *, email: str, password: str, ip: str | None, user_agent: str | None) -> dict:
    """Insert the user and return the public view of the row. Raises DuplicateEmail."""
    created_at = datetime.now(UTC).replace(microsecond=0).isoformat()
    with connect(path) as con:
        try:
            cur = con.execute(
                "INSERT INTO users (email, password, created_at, signup_ip, signup_user_agent)"
                " VALUES (?, ?, ?, ?, ?)",
                (email, password, created_at, ip, user_agent),
            )
        except sqlite3.IntegrityError as exc:
            raise DuplicateEmail(email) from exc
    return {"id": cur.lastrowid, "email": email, "created_at": created_at}
