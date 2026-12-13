# LeaveFlow · Employee Leave Management System

A small, secure, database-driven full-stack application built for the **Flask Full-Stack Graded Assignment**.
It is made of **two independently runnable Flask applications**:

| App | Folder | Port | Role |
|---|---|---|---|
| **REST API** | `api_app/` (package `leave_api`) | `5001` | Authentication (JWT), RBAC, business rules, SQLAlchemy, caching, logging |
| **Client UI** | `client_app/` (package `leave_client`) | `5000` | Jinja/Bootstrap pages, jQuery AJAX, server-side session, CSRF, calls the API server-side |

```
Browser ──jQuery AJAX──▶ Flask Client (UI routes + /ajax/* + server-side session + CSRF)
                              │  HTTP + "Authorization: Bearer <JWT>"  (token never leaves the server)
                              ▼
                         Flask REST API (JWT auth + roles + ownership + validation + cache + logs)
                              │  SQLAlchemy ORM
                              ▼
                         SQLite (dev)  – tables: employees (1) ──▶ (many) leave_requests
```

> The browser **never** receives or stores the API token. The token lives in a *server-side* session
> (file-based store; the cookie only holds an opaque, HttpOnly session id).

---

## 1. Prerequisites

* Python **3.10+** (tested on 3.12) – check with `python --version`
* Git (optional, for version control)
* No Node/npm needed: Bootstrap 5.3.3 and jQuery 3.7.1 are **vendored** in `client_app/leave_client/static/vendor/` (the app works offline).

## 2. Installation (Windows PowerShell / VS Code terminal)

```powershell
cd leave_management
python -m venv .venv
.venv\Scripts\Activate.ps1          # if blocked:  Set-ExecutionPolicy -Scope Process Bypass
python -m pip install --upgrade pip
pip install -r requirements.txt     # installs API + client + pytest
python setup_env.py                 # creates api_app/.env and client_app/.env with random secrets
```

macOS / Linux: `source .venv/bin/activate` instead of the `Activate.ps1` line.

## 3. Environment variables

`setup_env.py` generates both `.env` files from the `.env.example` templates (they are git-ignored).

| App | Variable | Purpose | Default |
|---|---|---|---|
| API | `JWT_SECRET_KEY` | Signs access tokens (**required in production**; random temporary key in dev) | generated |
| API | `DATABASE_URL` | SQLAlchemy URL (SQLite or MySQL) | `sqlite:///api_app/instance/leave_dev.db` |
| API | `JWT_EXPIRES_MINUTES` | Access token lifetime | `30` |
| API | `LEAVE_CACHE_TTL` | Cache TTL in seconds | `30` |
| API | `API_HOST` / `API_PORT` | Bind address | `127.0.0.1` / `5001` |
| API/Client | `LOG_LEVEL`, `LOG_TO_FILE`, `LOG_DIR` | Logging | `INFO`, `true`, `./logs` |
| Client | `SECRET_KEY` | Signs the session id / CSRF tokens (**required in production**) | generated |
| Client | `API_BASE_URL` | Where the API runs | `http://127.0.0.1:5001` |
| Client | `SESSION_MINUTES` | Session lifetime | `30` |
| Client | `SESSION_COOKIE_SECURE` | `true` when served over HTTPS | `false` |
| both | `APP_ENV` | `production` makes missing secrets a hard error and forces Secure cookies in the client | `development` |

MySQL (optional): `pip install pymysql` and set `DATABASE_URL=mysql+pymysql://user:pass@localhost/leave_db`.

## 4. Database setup (creates the two related tables)

```powershell
cd api_app
flask --app run db upgrade          # applies the Alembic migration -> employees + leave_requests
```
(Alternative without migrations: `flask --app run init-db`.)

### Admin account (no credentials are committed)

```powershell
flask --app run create-admin --email admin@example.com --name "System Administrator"
# you are prompted for the password (hidden, min. 8 chars)
```
Optional demo data (3 employees, an admin, 5 sample requests) for the evaluation demo. **Local use only**:
```powershell
flask --app run seed-demo --password "Demo@12345"
```
Demo logins afterwards: `admin@example.com`, `alice@example.com`, `bob@example.com`, `carol@example.com`
(all with the password you passed to `seed-demo`).

### First login: what you will see
After `create-admin` your database has **one admin and no leave requests**, so the admin dashboard correctly shows zeros and an
empty state. You do **not** need `seed-demo` to get data:

1. Sign in as the admin → **Employees → Add employee** (name, email, temporary password) to create accounts from the UI.
2. Sign out, sign in as that employee → **My Leaves** → submit a request (it appears instantly, no reload).
3. Sign in as the admin → **All Requests** → **Review** → Approve / Reject with an optional comment.

(`seed-demo` is just a shortcut that creates 3 employees and 5 sample requests.)

## 5. Run the two applications (two terminals, venv activated in each)

```powershell
# Terminal 1 – REST API  →  http://127.0.0.1:5001
cd api_app
python run.py

# Terminal 2 – Client UI →  http://127.0.0.1:5000
cd client_app
python run.py
```
Open **http://127.0.0.1:5000** and sign in. In VS Code you can also use *Run and Debug ▸ "API + Client"*.
HTTP is for local development only – use HTTPS (reverse proxy) with `APP_ENV=production` and `SESSION_COOKIE_SECURE=true` for deployment.

## 6. Tests (pytest) – no server needs to be running

```powershell
# from the project root, venv active
pytest -v                         # all 123 tests (API + client)
pytest -q                         # concise
pytest -v api_app/tests/test_permissions.py
pytest -v client_app/tests
pytest --cov=api_app/leave_api --cov=client_app/leave_client --cov-report=term-missing
```
`pytest.ini` at the root makes both apps importable, so one command runs everything.
`pytest-flask` is optional and not required (the suite uses Flask's own test client).

* **Isolation:** every API test gets a fresh in-memory SQLite DB (`TestingConfig`); the dev database is never touched.
* **Client tests use the real API** in-process (the gateway's HTTP transport is swapped for the API's test client), so authorization, cache and DB behaviour are genuinely exercised – no mocking of core logic.
* Saved results: `docs/evidence/pytest_output.txt`, `docs/evidence/coverage_output.txt` (123 passed, ~88 % coverage).

| Required area (addendum §22) | Min | Where | Tests |
|---|---|---|---|
| Authentication / session | 2 | `api_app/tests/test_auth.py`, `client_app/tests/test_client_routes.py` | 12 + login/logout/expiry tests |
| API CRUD / validation | 3 | `test_leaves_api.py`, `test_models.py` | 18 + 6 |
| Role security / ownership | 4 | `test_permissions.py` | 18 |
| Client routes | 2 | `client_app/tests/test_client_routes.py` | 38 |
| Caching | 1 | `test_cache.py` | 11 (hit, TTL, key scoping, invalidation on create/update/cancel/decision) |
| Admin account management (extra) | – | `test_employees_admin.py` + client tests | 7 + 4 |
| Logging (extra) | – | `test_logging.py` | 7 |

## 6a. User interface

Modern gradient UI (no external CDN, works offline): split-screen login with password toggle, greeting hero, animated stat cards,
status-distribution bar, avatars, colour-coded type chips and status pills, skeleton loaders, empty states, toast notifications,
confirmation modals, a live "N days" counter on the leave form, pending-count badge in the admin navigation, and a responsive layout.
All data is loaded and updated through **jQuery AJAX** (`/ajax/*` routes of the client app) without page reloads.
Admin pages: **All Requests** (status tabs, search, employee and date-range filters, review modal) and **Employees**
(add employee, activate/deactivate switch, per-employee history).

## 7. REST API

All bodies are JSON. Success: `{"success": true, "data": …}`; error: `{"success": false, "error": {"code","message","details"?}}`.
Protected endpoints need `Authorization: Bearer <token>`.

| Method + endpoint | Purpose | Access | Notable responses |
|---|---|---|---|
| `POST /api/auth/login` | Validate credentials, issue JWT | Public | 200, 400, 401 |
| `GET /api/auth/me` | Current user | Authenticated | 200, 401 |
| `GET /api/leaves` | List requests (Admin: all + filters `status, employee_id, from_date, to_date, q`; Employee: own only) | Admin / Employee | 200 (`X-Cache`), 400 |
| `GET /api/leaves/summary` | Counts per status (dashboard) | Admin / Employee | 200 (`X-Cache`) |
| `POST /api/leaves` | Create request for current employee | Employee | 201, 400, 403 |
| `GET /api/leaves/{id}` | One request, ownership enforced | Admin / Owner | 200, 404 |
| `PUT` / `PATCH /api/leaves/{id}` | Update a **Pending** request | Owner | 200, 400, 403, 404, 409 |
| `DELETE /api/leaves/{id}` | Cancel a **Pending** request | Owner | 200, 403, 404, 409 |
| `PATCH /api/leaves/{id}/decision` | Approve / reject (+ optional `admin_comment`) | Admin | 200, 400, 403, 404, 409 |
| `GET /api/employees` | Team directory with request counts | Admin | 200, 403 |
| `POST /api/employees` | Create an account (name, email, password, role) | Admin | 201, 400, 403, 409 |
| `PATCH /api/employees/{id}` | Activate / deactivate an account (`is_active`) | Admin | 200, 400, 403, 404, 409 |
| `GET /api/employees/{id}/leaves` | Employee request history | Admin | 200, 403, 404 |
| `GET /api/health` | Liveness | Public | 200 |

### Business rules & status-code decisions (documented as required)
* Employees can read/edit/cancel **only their own** requests. Another employee's request returns **404** (not 403) so IDs cannot be enumerated; the attempt is logged as `ownership_violation`.
* Role violations (employee → decision endpoint, admin → create/edit/cancel) return **403** and are logged as `authorization_denied`.
* Employees can **never** send `status`, `admin_comment`, `employee_id`, `id` … – such crafted fields are rejected with **400**; status can only change through the Admin decision endpoint.
* `start_date ≤ end_date` (also a DB `CHECK`), ISO format `YYYY-MM-DD`, max span 365 days, leave type ∈ Casual/Sick/Annual/Unpaid/Other, reason 3–500 chars.
* Edit/cancel/decide on a non-Pending request returns **409 Conflict**. **Documented rule:** an Approved/Rejected decision is final – admins cannot change it.
* Admins do not create leave requests (the spec makes `POST /api/leaves` Employee-only).
* Role and `is_active` are re-read from the DB on every request, so deactivating a user revokes access immediately.

## 8. Caching (API) – documented design

* **Library:** Flask-Caching, `SimpleCache` for local demo (production: `CACHE_TYPE=RedisCache` so workers share it).
* **What is cached:** the leave list (`GET /api/leaves`, incl. admin filters / employee history) and the dashboard summary. Login responses, tokens and auth data are **never** cached.
* **TTL:** `LEAVE_CACHE_TTL` = **30 s**.
* **Key scoping:** `leaves:<version>:<scope>:<kind>:<hash(filters)>` where scope is `admin` or `emp<ID>` – an employee can never receive another employee's data.
* **Invalidation:** after create / update / cancel / approve / reject the version token is replaced, so every older key becomes unreachable immediately.
* **Observable:** responses carry `X-Cache: HIT|MISS` (the UI shows a `cache:` badge next to the tables) and the log records `cache_hit`, `cache_miss`, `cache_invalidated`.

Demonstration (live API, see `docs/evidence/api_demo_output.txt`):
```powershell
python scripts/api_demo.py --password "Demo@12345"
```
Excerpt: admin list `MISS` → `HIT` → employee creates a request → admin list `MISS` with the new row.

## 9. Logging

Python `logging` in both apps, `key=value` events, rotating files (`logs/api.log`, `logs/client.log`; **1 MB × 5 files** retention), levels INFO / WARNING / ERROR.
Events: startup/config (no secrets), login success/failure (masked e-mail / user id), authorization denials & ownership violations (WARNING), leave created/updated/cancelled/approved/rejected (request id + actor id), cache events, unexpected exceptions with stack trace (clients only get a safe 500 message).
A redaction filter masks JWT/Bearer values and `log_event` drops password/token/secret/hash/cookie fields. Sample output: `docs/evidence/sample_api.log`, `sample_client.log`.

## 10. Security summary

* Passwords hashed with Werkzeug (scrypt); generic login errors + timing equalisation for unknown users.
* JWT (Flask-JWT-Extended) verified on every API route; role & ownership enforced **in the API**.
* Client: server-side session (Flask-Session), HttpOnly + SameSite=Lax (+ Secure in production) cookie, **CSRF** (Flask-WTF) on every POST/PUT/PATCH/DELETE incl. login & logout via `X-CSRFToken`, expiry → session cleared → return to login.
* Output is rendered with jQuery `.text()` (never as HTML); CSP `default-src 'self'`, `X-Frame-Options: DENY`, `nosniff`, `Cache-Control: no-store` on pages.
* ORM-only queries (no string-built SQL); all input validated server-side; no CORS enabled (the browser only talks to the client app).
* Secrets only via environment/`.env` (git-ignored); sessions folder, DB and logs are git-ignored.

## 11. Project structure

```
leave_management/
├── README.md  .gitignore  pytest.ini  requirements.txt  requirements-dev.txt  setup_env.py
├── api_app/
│   ├── run.py  requirements.txt  .env.example  migrations/
│   ├── leave_api/  __init__.py (factory)  config.py  extensions.py  models.py  cli.py
│   │   ├── routes/ auth.py  leaves.py  employees.py
│   │   ├── services/ leave_service.py
│   │   └── utils/ auth.py  errors.py  validators.py  cache_utils.py  logging_config.py
│   └── tests/ conftest.py  test_auth.py  test_leaves_api.py  test_permissions.py  test_cache.py  test_models.py  test_logging.py  test_employees_admin.py
├── client_app/
│   ├── run.py  requirements.txt  .env.example
│   ├── leave_client/ __init__.py  config.py  views.py  ajax.py  api_gateway.py  auth.py  extensions.py  logging_config.py
│   │   ├── templates/ …   └── static/ css/ js/ vendor/
│   └── tests/ conftest.py  test_client_routes.py
├── scripts/ api_demo.py  client_smoke.py  ui_check.js (optional)  make_commits.ps1
└── docs/ DEMO_CHECKLIST.md  evidence/  screenshots/
```

## 12. Evidence & demo

* `docs/DEMO_CHECKLIST.md` – step-by-step script mapped to the assignment's evaluation checklist (§19) with screenshot spots.
* `docs/evidence/` – recorded outputs of real runs: pytest, coverage, API demo, client end-to-end smoke test, **UI check (real DOM, `ui_check_output.txt`)**, log samples.
* `docs/screenshots/` – put your own screenshots / recording here (see checklist).

## 13. Known limitations 

* Access tokens are short-lived (30 min) and discarded on logout, but there is no server-side token blocklist.
* `SimpleCache` is per-process (fine for the single-process demo); use Redis for multi-worker deployments.
* The file-based session store is for local use; use Redis/DB-backed sessions in production.
* No pagination on lists (not required); no password-reset flow or self-registration (admins create accounts).

## 14. Troubleshooting

| Symptom | Fix |
|---|---|
| `Activate.ps1 cannot be loaded` | `Set-ExecutionPolicy -Scope Process Bypass` then activate again |
| `ModuleNotFoundError` | venv not active, or `pip install -r requirements.txt` not run |
| Login page works but login says "service temporarily unavailable" | API not running – start `api_app/run.py` (port 5001) |
| "Port already in use" | Change `API_PORT` / `CLIENT_PORT` in the `.env` files (and `API_BASE_URL`) |
| Everyone logged out after restart | `JWT_SECRET_KEY`/`SECRET_KEY` missing → run `python setup_env.py` |
| `no such table` | Run `flask --app run db upgrade` inside `api_app` |
