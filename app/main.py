"""asb.realtimedata.ai is the signup page. Nothing else.

  GET  /            the signup page
  GET  /signup      redirects to /
  POST /api/signup  {email, password} -> 201 user | 409 duplicate | 422 invalid

Configuration (environment):
  PORTAL_DB   path of the SQLite file (default: data/portal.db under the project root)
"""

from __future__ import annotations

import os
import pathlib
import re

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel

from . import db

ROOT = pathlib.Path(__file__).resolve().parent.parent
PAGE = pathlib.Path(__file__).resolve().parent / "signup.html"
DB_PATH = pathlib.Path(os.environ.get("PORTAL_DB", ROOT / "data" / "portal.db"))

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD = 8

app = FastAPI(title="Signup", docs_url=None, redoc_url=None, openapi_url=None)
db.init(DB_PATH)


class SignupIn(BaseModel):
    email: str = ""
    password: str = ""


@app.get("/", response_class=HTMLResponse)
def signup_page() -> HTMLResponse:
    return HTMLResponse(PAGE.read_text(encoding="utf-8"))


@app.get("/signup")
def signup_alias() -> RedirectResponse:
    return RedirectResponse("/", status_code=307)


@app.post("/api/signup", status_code=201)
def signup(body: SignupIn, request: Request) -> dict:
    email = body.email.strip().lower()
    if not email or len(email) > 254 or not EMAIL_RE.match(email):
        raise HTTPException(422, "Enter a valid email address.")
    if len(body.password) < MIN_PASSWORD:
        raise HTTPException(422, f"Use a password of at least {MIN_PASSWORD} characters.")
    try:
        return db.create_user(
            DB_PATH,
            email=email,
            password=body.password,
            ip=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
        )
    except db.DuplicateEmail:
        raise HTTPException(409, "An account with this email already exists.") from None
