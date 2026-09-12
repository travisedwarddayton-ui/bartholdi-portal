"""SQLite store for the signup page: one row per signup, email and password as entered.

Plain storage is a stated requirement for this demo (student education population). The same
email may sign up any number of times; every submission is its own row. Each call opens its
own short-lived connection so the FastAPI threadpool can call it concurrently.
"""

from __future__ import annotations

import os
import pathlib
import sqlite3
from datetime import UTC, datetime

COLUMNS = """
  id                INTEGER PRIMARY KEY AUTOINCREMENT,
  email             TEXT    NOT NULL,
  password          TEXT    NOT NULL,
  created_at        TEXT    NOT NULL,
  signup_ip         TEXT,
  signup_user_agent TEXT
"""

SCHEMA = f"CREATE TABLE IF NOT EXISTS users ({COLUMNS});"


def connect(path: str | os.PathLike[str]) -> sqlite3.Connection:
    pathlib.Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    return con


def init(path: str | os.PathLike[str]) -> None:
    with connect(path) as con:
        con.executescript(SCHEMA)
    _drop_unique_email(path)


def _drop_unique_email(path: str | os.PathLike[str]) -> None:
    """Rebuild `users` without the UNIQUE(email) constraint older databases were created with.

    Keeps every row and every id. Idempotent, and safe when several workers start at once:
    BEGIN IMMEDIATE serialises them and the later ones find nothing to do.
    """
    con = connect(path)
    con.isolation_level = None
    try:
        con.execute("BEGIN IMMEDIATE")
        if not any(r["unique"] for r in con.execute("PRAGMA index_list(users)")):
            con.execute("COMMIT")
            return
        con.execute(f"CREATE TABLE users_new ({COLUMNS})")
        con.execute(
            "INSERT INTO users_new (id, email, password, created_at, signup_ip, signup_user_agent)"
            " SELECT id, email, password, created_at, signup_ip, signup_user_agent FROM users"
        )
        con.execute("DROP TABLE users")
        con.execute("ALTER TABLE users_new RENAME TO users")
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    finally:
        con.close()


def create_user(path, *, email: str, password: str, ip: str | None, user_agent: str | None) -> dict:
    """Insert the signup and return the public view of the row."""
    created_at = datetime.now(UTC).replace(microsecond=0).isoformat()
    with connect(path) as con:
        cur = con.execute(
            "INSERT INTO users (email, password, created_at, signup_ip, signup_user_agent)"
            " VALUES (?, ?, ?, ?, ?)",
            (email, password, created_at, ip, user_agent),
        )
    return {"id": cur.lastrowid, "email": email, "created_at": created_at}
