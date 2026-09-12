# Bartholdi portal: signup and login on SQLite

The signup page uses the same visual system as the Portal Login page (Poppins and Onest,
the blue gradient, the arcs, the white card). A signup writes one row to the `users` table
of a SQLite file. The login page is served too and checks the same table, recording every
sign-in attempt in `logins`.

## Run

    uv sync --group dev
    uv run uvicorn app.main:app --host 127.0.0.1 --port 8453

Open http://127.0.0.1:8453/signup. On the box it runs as the user unit
`bartholdi-portal.service` (ops/). Public URL: https://asb.realtimedata.ai/signup,
served through the shared `apostles` Cloudflare tunnel (ops/add_subdomain.py adds the
ingress rule and the proxied CNAME; idempotent, `--dry-run` first). Tailnet mirror:
https://deathstar.tail944d3b.ts.net:8449/signup.

## Where the data lives

`data/portal.db` (override with `PORTAL_DB`). Two tables:

| table  | columns |
|--------|---------|
| users  | id, email (unique, lowercased), full_name, password_hash (scrypt, salted), created_at (UTC), signup_ip, signup_user_agent |
| logins | id, user_id, email, succeeded, at (UTC), ip, user_agent |

Passwords are never stored. Only the salted scrypt hash is.

## Check that a signup landed

    curl -s http://127.0.0.1:8453/api/users
    sqlite3 data/portal.db 'select id, email, full_name, created_at from users'

## Endpoints

| method | path | what |
|--------|------|------|
| GET | /signup | the signup page |
| GET | /login | the login page |
| POST | /api/signup | JSON {full_name, email, password}; 201 on success, 409 duplicate, 422 invalid |
| POST | /api/login | JSON {email, password}; 200 with the user, 401 otherwise; always recorded |
| GET | /api/users | accounts on file, no hashes |
| GET | /api/logins | most recent sign-in attempts |
| GET | /healthz | liveness and the user count |

## Tests

    uv run pytest -q
