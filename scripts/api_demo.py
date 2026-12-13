"""Live demonstration of the REST API: auth, ownership, RBAC, validation, cache.

Start the API first (python api_app/run.py) and seed demo data, then:
    python scripts/api_demo.py [--password Demo@12345] [--base http://127.0.0.1:5001]
Prints a readable transcript you can paste/screenshot as evidence.
"""
import argparse
import sys

import requests

p = argparse.ArgumentParser()
p.add_argument("--base", default="http://127.0.0.1:5001")
p.add_argument("--password", default="Demo@12345")
args = p.parse_args()
BASE = args.base.rstrip("/")


def show(title, resp, note=""):
    cache = resp.headers.get("X-Cache")
    extra = f"  [X-Cache: {cache}]" if cache else ""
    print(f"  {resp.request.method:6} {resp.request.path_url:<34} -> {resp.status_code}{extra} {note}")


def login(email):
    r = requests.post(f"{BASE}/api/auth/login", json={"email": email, "password": args.password}, timeout=10)
    if r.status_code != 200:
        sys.exit(f"Login failed for {email}: {r.status_code}. Seed data first (see README).")
    return {"Authorization": "Bearer " + r.json()["data"]["access_token"]}


def section(name):
    print(f"\n=== {name}")


section("1. Authentication")
bad = requests.post(f"{BASE}/api/auth/login", json={"email": "alice@example.com", "password": "wrong"}, timeout=10)
show("bad login", bad, "(generic message: " + bad.json()["error"]["message"] + ")")
alice, bob, admin = login("alice@example.com"), login("bob@example.com"), login("admin@example.com")
show("me", requests.get(f"{BASE}/api/auth/me", headers=alice, timeout=10))
show("no token", requests.get(f"{BASE}/api/leaves", timeout=10), "(401 expected)")

section("2. Employee scope & ownership")
mine = requests.get(f"{BASE}/api/leaves", headers=alice, timeout=10)
show("alice list", mine, f"-> {mine.json()['count']} own requests")
bobs = requests.get(f"{BASE}/api/leaves", headers=bob, timeout=10).json()["data"]
foreign_id = bobs[0]["id"]
show("alice reads bob's request", requests.get(f"{BASE}/api/leaves/{foreign_id}", headers=alice, timeout=10), "(denied: 404)")
show("alice edits bob's request", requests.patch(f"{BASE}/api/leaves/{foreign_id}", headers=alice, json={"reason": "hijack"}, timeout=10), "(denied: 404)")
show("alice approves a request", requests.patch(f"{BASE}/api/leaves/{foreign_id}/decision", headers=alice, json={"status": "Approved"}, timeout=10), "(denied: 403)")

section("3. Validation")
base = {"leave_type": "Casual", "start_date": "2026-12-20", "end_date": "2026-12-18", "reason": "Personal work"}
show("end before start", requests.post(f"{BASE}/api/leaves", headers=alice, json=base, timeout=10), "(400)")
show("missing fields", requests.post(f"{BASE}/api/leaves", headers=alice, json={"leave_type": "Casual"}, timeout=10), "(400)")
show("crafted status field", requests.post(f"{BASE}/api/leaves", headers=alice, json=dict(base, end_date="2026-12-22", status="Approved"), timeout=10), "(400)")

section("4. Cache hit, then invalidation after a mutation (admin list)")
show("admin list #1", requests.get(f"{BASE}/api/leaves", headers=admin, timeout=10), "<- first read: MISS")
show("admin list #2", requests.get(f"{BASE}/api/leaves", headers=admin, timeout=10), "<- served from cache: HIT")
created = requests.post(f"{BASE}/api/leaves", headers=alice, timeout=10,
                        json={"leave_type": "Sick", "start_date": "2026-12-28", "end_date": "2026-12-29", "reason": "Cache demo request"})
show("alice creates request", created, f"(new id {created.json()['data']['id']})")
after = requests.get(f"{BASE}/api/leaves", headers=admin, timeout=10)
show("admin list #3", after, f"<- MISS: fresh data, {after.json()['count']} requests incl. the new one")
show("alice list (own scope)", requests.get(f"{BASE}/api/leaves", headers=alice, timeout=10), "<- separate cache key per employee")

section("5. Admin decision, then re-decision blocked")
new_id = created.json()["data"]["id"]
d = requests.patch(f"{BASE}/api/leaves/{new_id}/decision", headers=admin, json={"status": "Approved", "admin_comment": "Approved (demo)"}, timeout=10)
show("admin approves", d, "(200)")
show("admin approves again", requests.patch(f"{BASE}/api/leaves/{new_id}/decision", headers=admin, json={"status": "Rejected"}, timeout=10), "(409: final)")
refreshed = requests.get(f"{BASE}/api/leaves", headers=admin, timeout=10)
show("admin list #4", refreshed, "<- MISS after decision; status now " + next(i["status"] for i in refreshed.json()["data"] if i["id"] == new_id))
show("alice edits approved request", requests.patch(f"{BASE}/api/leaves/{new_id}", headers=alice, json={"reason": "late change"}, timeout=10), "(409)")
print("\nDemo complete.")
