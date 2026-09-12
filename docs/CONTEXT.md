# Context: portal signup on SQLite (2026-09-12)

## What was asked
A signup page that looks like the Portal Login artifact
(https://claude.ai/code/artifact/dc6be3f3-d3c3-4a32-97b6-6111ff55532e) and stores the new
user in a SQLite database. Earlier the same day the operator said this portal is for
Bartholdi, not the American School of Barcelona, and that a demo is due Monday 2026-09-14
proving the app captures the login so their backend can call it.

## Decisions
- FastAPI + uvicorn, the same shape as morr-map on this box. No template engine; the two
  pages are static files and talk to `/api/*` with fetch, exactly like the artifact's JS.
- SQLite via the standard library, one short connection per call, WAL journal.
- Passwords hashed with scrypt (stdlib, salted, N=2^14). No plaintext anywhere.
- Signup records ip and user agent; every login attempt (pass or fail) is a row in
  `logins` so sign-ins are traceable, which is what the Monday demo has to show.
- The login page is served from the same app and checks the same table. It is the
  artifact's page with the submit handler wired to `/api/login`.
- Visual system copied verbatim from the artifact into `app/static/portal.css` so both
  pages stay one system. The artifact's Google Fonts links are kept.

## Where
- Code: /mnt/projects/dev/bartholdi-portal, branch feat/signup-v1
- Service: user unit bartholdi-portal.service, 127.0.0.1:8453
- Public: https://asb.realtimedata.ai/signup and /login, via the shared `apostles`
  Cloudflare tunnel (ingress + proxied CNAME added 2026-09-12 by ops/add_subdomain.py).
  The zone's geo rules apply: EU, North America and Turkey only.
- Tailnet mirror: https://deathstar.tail944d3b.ts.net:8449/signup
- Data: data/portal.db (gitignored)

## Not done
- No session or cookie after login; the login endpoint returns the user and records the row.
- `/api/users` and `/api/logins` are PUBLIC on asb.realtimedata.ai for the demo (emails and
  names, no hashes). Gate them or remove them once the demo is done.

## 2026-09-12, later: signup only
Travis: "I want asb.realtimedata.ai to be the signup. thats it. nothing else." Removed the
login page, /api/login, /api/users, /api/logins, /healthz, the openapi routes, the `logins`
table and the static mount. The stylesheet is inlined in app/signup.html. The page no
longer links to a login. The empty database file was recreated so only `users` exists.

## 2026-09-12, later: email and password only
Travis: "the signup requirements are email and password. Thats it." Removed the full name
and confirm password fields from the page, the API body, and the users table. The empty
database file was recreated with the new schema.

## 2026-09-12, later: password stored as entered
Travis: "remove the salt that is too advanced for this demo population, its for student
education." The scrypt hash is gone; the `users` table has a `password` column holding the
value as typed. The trade-off was stated to him before this; it is his call and a
requirement of the demo. The empty database was recreated with the new schema.
