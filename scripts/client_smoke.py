"""End-to-end check of the *client* over real HTTP (cookies, CSRF, AJAX routes).

Start BOTH servers and seed demo data first, then:
    python scripts/client_smoke.py [--password Demo@12345]
Shows that: the API token never reaches the browser, CSRF is enforced,
role pages are protected, AJAX create/decision work, and logout locks pages again.
"""
import argparse
import re
import sys

import requests

p = argparse.ArgumentParser()
p.add_argument("--base", default="http://127.0.0.1:5000")
p.add_argument("--password", default="Demo@12345")
args = p.parse_args()
BASE = args.base.rstrip("/")


def line(label, ok, detail=""):
    print(f"  [{'PASS' if ok else 'FAIL'}] {label} {detail}")
    if not ok:
        line.failed = True


line.failed = False


def csrf(session, path):
    html = session.get(BASE + path, timeout=10).text
    return re.search(r'name="csrf-token" content="([^"]+)"', html).group(1)


def sign_in(email):
    s = requests.Session()
    token = csrf(s, "/login")
    r = s.post(BASE + "/login", json={"email": email, "password": args.password},
               headers={"X-CSRFToken": token, "X-Requested-With": "XMLHttpRequest"}, timeout=10)
    return s, r


print("== Unauthenticated")
anon = requests.Session()
line("protected page redirects to /login", anon.get(BASE + "/employee/dashboard", allow_redirects=False, timeout=10).status_code == 302)
line("AJAX route returns 401 JSON", anon.get(BASE + "/ajax/leaves", timeout=10).status_code == 401)
line("POST without CSRF token rejected (400)", anon.post(BASE + "/login", json={"email": "a@b.co", "password": "x"}, timeout=10).status_code == 400)

print("== Employee (alice)")
s, r = sign_in("alice@example.com")
line("login OK", r.status_code == 200, r.json().get("redirect", ""))
line("API token absent from login response", "access_token" not in r.text and "eyJ" not in r.text)
cookie = s.cookies.get("leave_session", "")
line("session cookie is an opaque id (not a JWT)", not cookie.startswith("eyJ") and cookie.count(".") < 2, f"(len={len(cookie)})")
page = s.get(BASE + "/employee/leaves", timeout=10)
line("page HTML contains no JWT", "eyJ" not in page.text)
tok = csrf(s, "/employee/leaves")
h = {"X-CSRFToken": tok, "X-Requested-With": "XMLHttpRequest"}
line("admin page forbidden for employee (403)", s.get(BASE + "/admin/dashboard", timeout=10).status_code == 403)
c = s.post(BASE + "/ajax/leaves", json={"leave_type": "Casual", "start_date": "2026-12-30", "end_date": "2026-12-31", "reason": "Smoke test request"}, headers=h, timeout=10)
line("AJAX create -> 201", c.status_code == 201)
new_id = c.json()["data"]["id"]
lst = s.get(BASE + "/ajax/leaves", timeout=10).json()
line("AJAX list shows new request", any(i["id"] == new_id for i in lst["data"]), f"(cache: {lst.get('cache')})")
line("employee decision attempt -> 403", s.patch(BASE + f"/ajax/leaves/{new_id}/decision", json={"status": "Approved"}, headers=h, timeout=10).status_code == 403)
line("CSRF header missing on AJAX POST -> 400", s.post(BASE + "/ajax/leaves", json={}, timeout=10).status_code == 400)

print("== Admin")
a, r = sign_in("admin@example.com")
line("admin login OK", r.status_code == 200, r.json().get("redirect", ""))
ah = {"X-CSRFToken": csrf(a, "/admin/dashboard"), "X-Requested-With": "XMLHttpRequest"}
line("admin dashboard page 200", a.get(BASE + "/admin/dashboard", timeout=10).status_code == 200)
allr = a.get(BASE + "/ajax/leaves", timeout=10).json()
line("admin sees all requests", allr["count"] >= 2, f"({allr['count']} total, cache: {allr.get('cache')})")
d = a.patch(BASE + f"/ajax/leaves/{new_id}/decision", json={"status": "Rejected", "admin_comment": "Smoke test"}, headers=ah, timeout=10)
line("admin decision -> 200", d.status_code == 200)
line("second decision blocked (409)", a.patch(BASE + f"/ajax/leaves/{new_id}/decision", json={"status": "Approved"}, headers=ah, timeout=10).status_code == 409)
fresh = a.get(BASE + "/ajax/leaves", timeout=10).json()
line("list refreshed after decision", next(i for i in fresh["data"] if i["id"] == new_id)["status"] == "Rejected", f"(cache: {fresh.get('cache')})")

print("== Logout")
lo = s.post(BASE + "/logout", json={}, headers={"X-CSRFToken": csrf(s, "/employee/leaves"), "X-Requested-With": "XMLHttpRequest"}, timeout=10)
line("logout -> 200", lo.status_code == 200)
line("protected page locked after logout", s.get(BASE + "/employee/dashboard", allow_redirects=False, timeout=10).status_code == 302)
line("AJAX locked after logout", s.get(BASE + "/ajax/leaves", timeout=10).status_code == 401)

print("\nRESULT:", "FAILED" if line.failed else "all checks passed")
sys.exit(1 if line.failed else 0)
