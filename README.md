# asb.realtimedata.ai is the signup page. Nothing else.

One page in the Portal Login look (Poppins and Onest, the blue gradient, the arcs, the
white card). A signup writes one row to the `users` table of a SQLite file, email and
password as entered. Plain storage is a stated requirement of this demo (student
education population); do not add hashing back without asking.

## Run

    uv sync --group dev
    uv run uvicorn app.main:app --host 127.0.0.1 --port 8453

On the box it runs as the user unit `bartholdi-portal.service` (ops/) and is published at
https://asb.realtimedata.ai through the shared `apostles` Cloudflare tunnel
(ops/add_subdomain.py adds the ingress rule and the proxied CNAME; idempotent, `--dry-run`
first). Tailnet mirror: https://deathstar.tail944d3b.ts.net:8449.

## Routes

| method | path | what |
|--------|------|------|
| GET | / | the signup page |
| GET | /signup | redirects to / |
| POST | /api/signup | JSON {email, password}; 201 on success, 409 duplicate, 422 invalid |

Everything else is 404.

## Where the data lives

`data/portal.db` (override with `PORTAL_DB`). One table, `users`: id, email (unique,
lowercased), password (as entered), created_at (UTC), signup_ip, signup_user_agent.
The signup asks for email and password. That is all. Passwords are never stored, only the salted hash.

## Check that a signup landed

    sqlite3 data/portal.db 'select id, email, password, created_at from users'

## Tests

    uv run pytest -q
