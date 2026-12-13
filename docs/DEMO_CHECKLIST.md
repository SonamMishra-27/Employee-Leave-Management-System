# Evaluation demonstration checklist 

Prepare: venv active · `python setup_env.py` · `cd api_app && flask --app run db upgrade && flask --app run create-admin ...` · then either `flask --app run seed-demo --password "Demo@12345"` or create employees from the admin UI (Employees → Add employee).
Capture screenshots (or one screen recording) into `docs/screenshots/` using the file names below.

| # | Step | How | Screenshot |
|---|---|---|---|
| 1 | Start API; show both tables exist | Terminal 1: `cd api_app && python run.py` · Terminal 3: `python -c "import sqlite3;c=sqlite3.connect('api_app/instance/leave_dev.db');print([r[0] for r in c.execute(\"select name from sqlite_master where type='table'\")])"` | `01_api_started_tables.png` |
| 2 | Start separate client; log in as Employee | Terminal 2: `cd client_app && python run.py` → http://127.0.0.1:5000 → `alice@example.com` | `02_client_employee_login.png` |
| 2b | (Admin) create an employee from the UI | Admin → Employees → Add employee | `02b_add_employee.png` |
| 3 | Create a leave request; it appears via AJAX (no page reload) | *My Leaves* → fill form → Submit; row appears, success alert, summary updates | `03_ajax_create.png` |
| 4 | Show validation | Set end date before start date → inline error; try empty fields | `04_validation.png` |
| 5 | Edit and cancel a **Pending** request | Edit modal / Cancel button; approved ones have no actions | `05_edit_cancel.png` |
| 6 | Another employee's request is denied | Terminal: `python scripts/api_demo.py` (section 2 shows 404/403) or DevTools → Network: call `/ajax/leaves/<bob's id>` → 404 | `06_access_denied.png` |
| 7 | Log in as Admin; view all, filter, approve/reject | `admin@example.com` → *All Requests* → filter by status/employee/date → *Review* → Approve/Reject with comment | `07_admin_decision.png` |
| 8 | Employee history | Admin → *Employees* → History | `08_employee_history.png` |
| 9 | Role differences | Employee has no admin menu; open `/admin/dashboard` as employee → 403 page | `09_role_difference.png` |
| 10 | Logout; protected pages locked | Click Logout → open `/employee/dashboard` → redirected to login | `10_logout_locked.png` |
| 11 | Token is not exposed | DevTools → Application → Cookies: only opaque `leave_session`; Network responses contain no JWT; localStorage empty | `11_no_token_in_browser.png` |
| 12 | Cache before/after mutation | Admin list shows `cache: MISS`, reload shows `cache: HIT`; as employee create a request; admin list shows `MISS` again. Or run `python scripts/api_demo.py` (section 4) | `12_cache.png` |
| 13 | Logs | Open `api_app/logs/api.log` & `client_app/logs/client.log` → show login, leave_created, leave_approved, ownership_violation, authorization_denied, cache_* | `13_logs.png` |
| 14 | Tests | `pytest -v` (123 passed) and optional coverage | `14_pytest.png` |
| 15 | Client end-to-end over real HTTP | With both servers running: `python scripts/client_smoke.py --password "Demo@12345"` → all checks passed | `15_client_smoke.png` |

### Direct API denial evidence

The project already includes `scripts/api_demo.py`, which demonstrates Employee attempts to access and modify another Employee's request.

1. Start both servers and seed demo data:

   ```powershell
   cd api_app
   python run.py
   ```

   In a second terminal:

   ```powershell
   python scripts/api_demo.py --password "Demo@12345"
   ```

2. Capture the script transcript. It should show:
   - `GET /api/leaves/{bob_request_id}` as Alice -> `404`
   - `PATCH /api/leaves/{bob_request_id}` as Alice -> `404`
   - `PATCH /api/leaves/{bob_request_id}/decision` as Alice -> `403`

3. Capture the API application log immediately afterward:

   ```powershell
   code api_app/logs/api.log
   ```

   Show an entry containing `event=ownership_violation` for the read/edit attempts and `event=authorization_denied` for the Employee decision attempt.

4. Save the transcript screenshot as `32_api_direct_denial.png` and the matching log screenshot as `33_api_denial_logs.png`.

The transcript has also been saved as `docs/evidence/api_direct_denial_output.txt`. The live run completed with:

```text
GET   /api/leaves/4          -> 404
PATCH /api/leaves/4          -> 404
PATCH /api/leaves/4/decision -> 403
```

The matching API log entries are at timestamp `2026-12-13 01:30:14`:

```text
event=ownership_violation actor_id=4 request_id=4
event=http_request method=GET path=/api/leaves/4 status=404 actor_id=4
event=ownership_violation actor_id=4 request_id=4
event=http_request method=PATCH path=/api/leaves/4 status=404 actor_id=4
event=authorization_denied actor_id=4 role=Employee
event=http_request method=PATCH path=/api/leaves/4/decision status=403 actor_id=4
```

The equivalent behavior is also documented and tested in `api_app/tests/test_permissions.py` and `api_app/tests/test_logging.py`.
