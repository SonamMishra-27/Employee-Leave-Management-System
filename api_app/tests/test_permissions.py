"""Role-based access control and record ownership (enforced by the API)."""
from leave_api.models import LeaveRequest


def test_employee_sees_only_own_requests(as_employee, employee_user, other_user, make_leave):
    mine = make_leave(employee_user)
    make_leave(other_user, reason="Someone else's request")
    ids = [item["id"] for item in as_employee.get("/api/leaves").get_json()["data"]]
    assert ids == [mine.id]


def test_employee_filter_cannot_widen_scope(as_employee, employee_user, other_user, make_leave):
    mine = make_leave(employee_user)
    make_leave(other_user)
    response = as_employee.get(f"/api/leaves?employee_id={other_user.id}")
    assert [i["id"] for i in response.get_json()["data"]] == [mine.id]


def test_employee_cannot_read_another_employees_request(as_employee, other_user, make_leave):
    foreign = make_leave(other_user)
    assert as_employee.get(f"/api/leaves/{foreign.id}").status_code == 404


def test_employee_cannot_edit_or_cancel_another_employees_request(as_employee, other_user,
                                                                   make_leave, fresh):
    foreign = make_leave(other_user)
    assert as_employee.patch(f"/api/leaves/{foreign.id}", json={"reason": "Hacked"}).status_code == 404
    assert as_employee.delete(f"/api/leaves/{foreign.id}").status_code == 404
    stored = fresh(LeaveRequest, foreign.id)
    assert stored is not None and stored.reason == "Personal work"


def test_employee_cannot_approve_request_and_status_is_unchanged(as_employee, employee_user,
                                                                  make_leave, fresh):
    leave = make_leave(employee_user)
    response = as_employee.patch(f"/api/leaves/{leave.id}/decision", json={"status": "Approved"})
    assert response.status_code == 403
    assert fresh(LeaveRequest, leave.id).status == "Pending"


def test_employee_cannot_reject_someone_elses_request(as_employee, other_user, make_leave, fresh):
    leave = make_leave(other_user)
    assert as_employee.patch(f"/api/leaves/{leave.id}/decision",
                             json={"status": "Rejected"}).status_code == 403
    assert fresh(LeaveRequest, leave.id).status == "Pending"


def test_crafted_update_cannot_change_status_or_comment(as_employee, employee_user,
                                                        make_leave, fresh):
    leave = make_leave(employee_user)
    response = as_employee.patch(f"/api/leaves/{leave.id}",
                                 json={"status": "Approved", "admin_comment": "ok"})
    stored = fresh(LeaveRequest, leave.id)
    assert response.status_code == 400
    assert stored.status == "Pending" and stored.admin_comment is None


def test_employee_cannot_reassign_request_to_another_employee(as_employee, employee_user,
                                                               other_user, make_leave, fresh):
    leave = make_leave(employee_user)
    response = as_employee.patch(f"/api/leaves/{leave.id}", json={"employee_id": other_user.id})
    assert response.status_code == 400
    assert fresh(LeaveRequest, leave.id).employee_id == employee_user.id


def test_admin_sees_all_requests_and_can_filter(as_admin, employee_user, other_user, make_leave):
    make_leave(employee_user)
    approved = make_leave(other_user, status="Approved")
    everything = as_admin.get("/api/leaves").get_json()
    only_approved = as_admin.get("/api/leaves?status=Approved").get_json()
    only_other = as_admin.get(f"/api/leaves?employee_id={other_user.id}").get_json()
    assert everything["count"] == 2
    assert [i["id"] for i in only_approved["data"]] == [approved.id]
    assert [i["id"] for i in only_other["data"]] == [approved.id]
    assert only_approved["data"][0]["employee_name"] == "Oscar Other"


def test_admin_can_filter_by_date_range(as_admin, employee_user, make_leave):
    early = make_leave(employee_user, start_date="2026-01-05", end_date="2026-01-06")
    make_leave(employee_user, start_date="2026-06-05", end_date="2026-06-06")
    data = as_admin.get("/api/leaves?from_date=2026-01-01&to_date=2026-02-01").get_json()["data"]
    assert [i["id"] for i in data] == [early.id]


def test_admin_can_approve_pending_request_with_comment(as_admin, admin_user, employee_user,
                                                        make_leave, fresh):
    leave = make_leave(employee_user)
    response = as_admin.patch(f"/api/leaves/{leave.id}/decision",
                              json={"status": "Approved", "admin_comment": "Enjoy!"})
    stored = fresh(LeaveRequest, leave.id)
    assert response.status_code == 200
    assert stored.status == "Approved" and stored.admin_comment == "Enjoy!"


def test_admin_can_reject_pending_request(as_admin, employee_user, make_leave, fresh):
    leave = make_leave(employee_user)
    response = as_admin.patch(f"/api/leaves/{leave.id}/decision", json={"status": "rejected"})
    assert response.status_code == 200
    assert fresh(LeaveRequest, leave.id).status == "Rejected"


def test_invalid_decision_status_is_400(as_admin, employee_user, make_leave, fresh):
    leave = make_leave(employee_user)
    for bad in ("Pending", "Maybe", "", None, 5):
        response = as_admin.patch(f"/api/leaves/{leave.id}/decision", json={"status": bad})
        assert response.status_code == 400, bad
    assert fresh(LeaveRequest, leave.id).status == "Pending"


def test_final_decision_cannot_be_changed(as_admin, employee_user, make_leave, fresh):
    leave = make_leave(employee_user, status="Approved")
    response = as_admin.patch(f"/api/leaves/{leave.id}/decision", json={"status": "Rejected"})
    assert response.status_code == 409
    assert fresh(LeaveRequest, leave.id).status == "Approved"


def test_decision_on_unknown_request_is_404(as_admin):
    assert as_admin.patch("/api/leaves/99999/decision", json={"status": "Approved"}).status_code == 404


def test_admin_cannot_edit_or_cancel_employee_requests(as_admin, employee_user, make_leave, fresh):
    leave = make_leave(employee_user)
    assert as_admin.patch(f"/api/leaves/{leave.id}", json={"reason": "Admin edit"}).status_code == 403
    assert as_admin.delete(f"/api/leaves/{leave.id}").status_code == 403
    assert fresh(LeaveRequest, leave.id).reason == "Personal work"


def test_employee_cannot_use_admin_directory_endpoints(as_employee, employee_user):
    assert as_employee.get("/api/employees").status_code == 403
    assert as_employee.get(f"/api/employees/{employee_user.id}/leaves").status_code == 403


def test_admin_can_list_employees_and_view_history(as_admin, employee_user, make_leave):
    make_leave(employee_user)
    make_leave(employee_user, reason="Second request")
    directory = as_admin.get("/api/employees").get_json()["data"]
    history = as_admin.get(f"/api/employees/{employee_user.id}/leaves").get_json()
    row = next(e for e in directory if e["id"] == employee_user.id)
    assert row["total_requests"] == 2 and "password_hash" not in row
    assert history["count"] == 2 and history["employee"]["id"] == employee_user.id
