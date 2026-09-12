"""Portal signup and login, backed by SQLite.

  GET  /            redirects to /signup
  GET  /signup      the signup page (same visual system as the login page)
  GET  /login       the login page, wired to the same users table
  POST /api/signup  {full_name, email, password} -> 201 user | 409 duplicate | 422 invalid
  POST /api/login   {email, password}            -> 200 user | 401; every attempt is recorded
  GET  /api/users   the accounts on file (no hashes), for checking a signup landed
  GET  /api/logins  the most recent sign-in attempts
  GET  /healthz     liveness plus the user count

Configuration (environment):
  PORTAL_DB   path of the SQLite file (default: data/portal.db under the project root)
"""

from __future__ import annotations

import os
import pathlib
import re

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import db

ROOT = pathlib.Path(__file__).resolve().parent.parent
STATIC = pathlib.Path(__file__).resolve().parent / "static"
DB_PATH = pathlib.Path(os.environ.get("PORTAL_DB", ROOT / "data" / "portal.db"))

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD = 8

app = FastAPI(title="Portal", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=STATIC), name="static")
db.init(DB_PATH)


class SignupIn(BaseModel):
    full_name: str = ""
    email: str = ""
    password: str = ""


class LoginIn(BaseModel):
    email: str = ""
    password: str = ""


def _clean_email(raw: str) -> str:
    email = raw.strip().lower()
    if not email or len(email) > 254 or not EMAIL_RE.match(email):
        raise HTTPException(422, "Enter a valid email address.")
    return email


def _client(request: Request) -> tuple[str | None, str | None]:
    ip = request.client.host if request.client else None
    return ip, request.headers.get("user-agent")


def _page(name: str) -> HTMLResponse:
    return HTMLResponse((STATIC / name).read_text(encoding="utf-8"))


@app.get("/")
def home() -> RedirectResponse:
    return RedirectResponse("/signup", status_code=307)


@app.get("/signup", response_class=HTMLResponse)
def signup_page() -> HTMLResponse:
    return _page("signup.html")


@app.get("/login", response_class=HTMLResponse)
def login_page() -> HTMLResponse:
    return _page("login.html")


@app.post("/api/signup", status_code=201)
def signup(body: SignupIn, request: Request) -> dict:
    full_name = " ".join(body.full_name.split())
    if not full_name or len(full_name) > 120:
        raise HTTPException(422, "Enter your full name.")
    email = _clean_email(body.email)
    if len(body.password) < MIN_PASSWORD:
        raise HTTPException(422, f"Use a password of at least {MIN_PASSWORD} characters.")
    ip, user_agent = _client(request)
    try:
        return db.create_user(
            DB_PATH,
            email=email,
            full_name=full_name,
            password=body.password,
            ip=ip,
            user_agent=user_agent,
        )
    except db.DuplicateEmail:
        raise HTTPException(409, "An account with this email already exists.")


@app.post("/api/login")
def login(body: LoginIn, request: Request) -> dict:
    email = _clean_email(body.email)
    if not body.password:
        raise HTTPException(422, "Enter your password.")
    ip, user_agent = _client(request)
    user = db.authenticate(
        DB_PATH, email=email, password=body.password, ip=ip, user_agent=user_agent
    )
    if user is None:
        raise HTTPException(401, "Email or password is incorrect.")
    return {"ok": True, "user": user}


@app.get("/api/users")
def users() -> list[dict]:
    return db.list_users(DB_PATH)


@app.get("/api/logins")
def logins(limit: int = 100) -> list[dict]:
    return db.list_logins(DB_PATH, limit=max(1, min(limit, 1000)))


@app.get("/healthz")
def healthz() -> dict:
    return {"ok": True, "users": db.count_users(DB_PATH), "db": str(DB_PATH)}
