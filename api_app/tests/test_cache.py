"""Caching: hit, TTL, key scoping, invalidation after every mutation."""
import time

from leave_api.models import LeaveRequest


def _state(response):
    return response.headers.get("X-Cache")


def test_second_read_is_a_cache_hit(as_admin, employee_user, make_leave):
    make_leave(employee_user)
    first, second = as_admin.get("/api/leaves"), as_admin.get("/api/leaves")
    assert (_state(first), _state(second)) == ("MISS", "HIT")
    assert first.get_json()["data"] == second.get_json()["data"]


def test_create_invalidates_cached_list(as_admin, as_employee, valid_payload):
    assert _state(as_admin.get("/api/leaves")) == "MISS"
    assert _state(as_admin.get("/api/leaves")) == "HIT"
    as_employee.post("/api/leaves", json=valid_payload)
    after = as_admin.get("/api/leaves")
    assert _state(after) == "MISS" and after.get_json()["count"] == 1


def test_decision_invalidates_cache_and_returns_fresh_status(as_admin, employee_user, make_leave):
    leave = make_leave(employee_user)
    assert as_admin.get("/api/leaves").get_json()["data"][0]["status"] == "Pending"
    assert _state(as_admin.get("/api/leaves")) == "HIT"
    as_admin.patch(f"/api/leaves/{leave.id}/decision", json={"status": "Approved"})
    refreshed = as_admin.get("/api/leaves")
    assert _state(refreshed) == "MISS"
    assert refreshed.get_json()["data"][0]["status"] == "Approved"


def test_update_and_cancel_invalidate_cache(as_employee, employee_user, make_leave):
    leave = make_leave(employee_user)
    as_employee.get("/api/leaves")
    as_employee.patch(f"/api/leaves/{leave.id}", json={"reason": "Updated reason"})
    updated = as_employee.get("/api/leaves")
    assert _state(updated) == "MISS" and updated.get_json()["data"][0]["reason"] == "Updated reason"
    as_employee.delete(f"/api/leaves/{leave.id}")
    assert as_employee.get("/api/leaves").get_json()["count"] == 0


def test_private_data_is_never_shared_between_employees(as_employee, as_other, employee_user,
                                                         other_user, make_leave):
    mine = make_leave(employee_user, reason="Eve private reason")
    theirs = make_leave(other_user, reason="Oscar private reason")
    eve = as_employee.get("/api/leaves")
    oscar = as_other.get("/api/leaves")
    assert _state(oscar) == "MISS"  # not served from Eve's cache entry
    assert [i["id"] for i in eve.get_json()["data"]] == [mine.id]
    assert [i["id"] for i in oscar.get_json()["data"]] == [theirs.id]
    assert "Eve private" not in oscar.get_data(as_text=True)


def test_employee_does_not_receive_admins_cached_list(as_admin, as_employee, employee_user,
                                                      other_user, make_leave):
    make_leave(employee_user)
    make_leave(other_user)
    assert as_admin.get("/api/leaves").get_json()["count"] == 2
    employee_view = as_employee.get("/api/leaves")
    assert _state(employee_view) == "MISS" and employee_view.get_json()["count"] == 1


def test_different_filters_use_different_cache_keys(as_admin, employee_user, make_leave):
    make_leave(employee_user, status="Approved")
    make_leave(employee_user, status="Pending")
    assert as_admin.get("/api/leaves?status=Approved").get_json()["count"] == 1
    assert as_admin.get("/api/leaves?status=Pending").get_json()["count"] == 1
    assert as_admin.get("/api/leaves").get_json()["count"] == 2


def test_summary_is_cached_scoped_and_invalidated(as_admin, as_employee, employee_user,
                                                  other_user, make_leave):
    make_leave(employee_user)
    make_leave(other_user)
    assert as_admin.get("/api/leaves/summary").get_json()["data"]["Total"] == 2
    assert _state(as_admin.get("/api/leaves/summary")) == "HIT"
    mine = as_employee.get("/api/leaves/summary")
    assert mine.get_json()["data"]["Total"] == 1
    as_employee.post("/api/leaves", json={"leave_type": "Sick", "start_date": "2026-12-01",
                                          "end_date": "2026-12-02", "reason": "Cold"})
    assert as_admin.get("/api/leaves/summary").get_json()["data"]["Total"] == 3


def test_cache_entry_expires_after_ttl(app, as_admin, employee_user, make_leave):
    app.config["LEAVE_CACHE_TTL"] = 1
    make_leave(employee_user)
    as_admin.get("/api/leaves")
    assert _state(as_admin.get("/api/leaves")) == "HIT"
    time.sleep(1.2)
    assert _state(as_admin.get("/api/leaves")) == "MISS"


def test_login_responses_are_not_cached(client, employee_user):
    response = client.post("/api/auth/login",
                           json={"email": "employee@example.com", "password": "Test-Passw0rd!"})
    assert "X-Cache" not in response.headers
    assert response.headers["Cache-Control"] == "no-store"


def test_cache_does_not_hide_database_truth_after_direct_decision(as_admin, employee_user,
                                                                   make_leave, fresh):
    leave = make_leave(employee_user)
    as_admin.get("/api/leaves")
    as_admin.patch(f"/api/leaves/{leave.id}/decision", json={"status": "Rejected"})
    assert fresh(LeaveRequest, leave.id).status == "Rejected"
