"""CRUD + validation behaviour of /api/leaves."""
from leave_api.models import LeaveRequest


def test_create_leave_returns_201_and_persists_pending(as_employee, employee_user,
                                                       valid_payload, fresh):
    response = as_employee.post("/api/leaves", json=valid_payload)
    body = response.get_json()["data"]
    assert response.status_code == 201
    assert body["status"] == "Pending" and body["employee_id"] == employee_user.id
    stored = fresh(LeaveRequest, body["id"])
    assert stored.employee_id == employee_user.id and stored.reason == "Personal work"


def test_create_with_missing_fields_is_400_and_saves_nothing(as_employee, fresh):
    response = as_employee.post("/api/leaves", json={"leave_type": "Casual"})
    details = response.get_json()["error"]["details"]
    assert response.status_code == 400
    assert set(details) == {"start_date", "end_date", "reason"}
    assert LeaveRequest.query.count() == 0


def test_end_date_before_start_date_is_rejected(as_employee, valid_payload):
    valid_payload.update(start_date="2026-12-20", end_date="2026-12-18")
    response = as_employee.post("/api/leaves", json=valid_payload)
    assert response.status_code == 400
    assert "end_date" in response.get_json()["error"]["details"]
    assert LeaveRequest.query.count() == 0


def test_same_day_leave_is_allowed(as_employee, valid_payload):
    valid_payload.update(start_date="2026-12-20", end_date="2026-12-20")
    assert as_employee.post("/api/leaves", json=valid_payload).status_code == 201


def test_invalid_date_format_and_calendar_date_rejected(as_employee, valid_payload):
    valid_payload.update(start_date="20/12/2026", end_date="2026-02-30")
    details = as_employee.post("/api/leaves", json=valid_payload).get_json()["error"]["details"]
    assert "start_date" in details and "end_date" in details


def test_invalid_leave_type_is_rejected(as_employee, valid_payload):
    valid_payload["leave_type"] = "Holiday on Mars"
    response = as_employee.post("/api/leaves", json=valid_payload)
    assert response.status_code == 400 and "leave_type" in response.get_json()["error"]["details"]


def test_employee_cannot_set_status_or_comment_on_create(as_employee, valid_payload):
    valid_payload.update(status="Approved", admin_comment="self approved")
    response = as_employee.post("/api/leaves", json=valid_payload)
    assert response.status_code == 400
    assert LeaveRequest.query.count() == 0


def test_non_object_json_body_is_400(as_employee):
    assert as_employee.post("/api/leaves", json=["not", "an", "object"]).status_code == 400


def test_list_and_get_own_requests(as_employee, employee_user, make_leave):
    leave = make_leave(employee_user)
    listing = as_employee.get("/api/leaves")
    single = as_employee.get(f"/api/leaves/{leave.id}")
    assert listing.status_code == 200 and listing.get_json()["count"] == 1
    assert single.status_code == 200 and single.get_json()["data"]["id"] == leave.id


def test_get_unknown_request_is_404(as_employee):
    assert as_employee.get("/api/leaves/424242").status_code == 404


def test_invalid_status_filter_is_400(as_admin):
    assert as_admin.get("/api/leaves?status=Maybe").status_code == 400


def test_put_replaces_pending_request(as_employee, employee_user, make_leave, fresh):
    leave = make_leave(employee_user)
    payload = {"leave_type": "Sick", "start_date": "2026-12-21",
               "end_date": "2026-12-22", "reason": "Flu recovery"}
    response = as_employee.put(f"/api/leaves/{leave.id}", json=payload)
    assert response.status_code == 200
    assert fresh(LeaveRequest, leave.id).leave_type == "Sick"


def test_patch_updates_single_field_and_revalidates_dates(as_employee, employee_user,
                                                          make_leave, fresh):
    leave = make_leave(employee_user, start_date="2026-12-18", end_date="2026-12-20")
    assert as_employee.patch(f"/api/leaves/{leave.id}", json={"reason": "New reason"}).status_code == 200
    bad = as_employee.patch(f"/api/leaves/{leave.id}", json={"end_date": "2026-12-01"})
    assert bad.status_code == 400
    assert fresh(LeaveRequest, leave.id).end_date.isoformat() == "2026-12-20"


def test_employee_cannot_edit_decided_request(as_employee, employee_user, make_leave, fresh):
    leave = make_leave(employee_user, status="Approved")
    response = as_employee.patch(f"/api/leaves/{leave.id}", json={"reason": "Changed my mind"})
    assert response.status_code == 409
    assert fresh(LeaveRequest, leave.id).reason == "Personal work"


def test_cancel_pending_request_deletes_it(as_employee, employee_user, make_leave, fresh):
    leave = make_leave(employee_user)
    assert as_employee.delete(f"/api/leaves/{leave.id}").status_code == 200
    assert fresh(LeaveRequest, leave.id) is None


def test_cannot_cancel_decided_request(as_employee, employee_user, make_leave, fresh):
    leave = make_leave(employee_user, status="Rejected")
    assert as_employee.delete(f"/api/leaves/{leave.id}").status_code == 409
    assert fresh(LeaveRequest, leave.id) is not None


def test_admin_cannot_create_leave_requests(as_admin, valid_payload):
    assert as_admin.post("/api/leaves", json=valid_payload).status_code == 403


def test_unknown_route_returns_json_404(client):
    response = client.get("/api/nope")
    assert response.status_code == 404 and response.get_json()["success"] is False
