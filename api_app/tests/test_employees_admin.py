"""Admin account management: create employees, activate / deactivate."""
from leave_api.models import Employee

NEW = {"full_name": "Nina New", "email": "Nina@Example.com", "password": "Secret123", "role": "Employee"}


def test_admin_creates_employee_who_can_then_log_in(as_admin, client, fresh):
    response = as_admin.post("/api/employees", json=NEW)
    body = response.get_json()["data"]
    assert response.status_code == 201
    assert body["email"] == "nina@example.com" and "password" not in body and "password_hash" not in body
    stored = Employee.query.filter_by(email="nina@example.com").one()
    assert stored.password_hash != "Secret123" and stored.role == "Employee"
    login = client.post("/api/auth/login", json={"email": "nina@example.com", "password": "Secret123"})
    assert login.status_code == 200


def test_employee_cannot_create_accounts(as_employee):
    assert as_employee.post("/api/employees", json=NEW).status_code == 403
    assert Employee.query.filter_by(email="nina@example.com").count() == 0


def test_duplicate_email_is_409(as_admin, employee_user):
    response = as_admin.post("/api/employees", json=dict(NEW, email="EMPLOYEE@example.com"))
    assert response.status_code == 409 and "email" in response.get_json()["error"]["details"]


def test_create_employee_validation(as_admin):
    bad = {"full_name": "", "email": "not-an-email", "password": "short", "role": "Boss"}
    details = as_admin.post("/api/employees", json=bad).get_json()["error"]["details"]
    assert set(details) == {"full_name", "email", "password", "role"}
    weak = as_admin.post("/api/employees", json=dict(NEW, password="onlyletters"))
    assert weak.status_code == 400 and "password" in weak.get_json()["error"]["details"]


def test_admin_can_deactivate_and_reactivate_employee(as_admin, client, employee_user, fresh):
    off = as_admin.patch(f"/api/employees/{employee_user.id}", json={"is_active": False})
    assert off.status_code == 200 and fresh(Employee, employee_user.id).is_active is False
    blocked = client.post("/api/auth/login", json={"email": "employee@example.com", "password": "Test-Passw0rd!"})
    assert blocked.status_code == 401
    on = as_admin.patch(f"/api/employees/{employee_user.id}", json={"is_active": True})
    assert on.status_code == 200 and fresh(Employee, employee_user.id).is_active is True


def test_admin_cannot_deactivate_self_or_edit_other_fields(as_admin, admin_user, employee_user):
    assert as_admin.patch(f"/api/employees/{admin_user.id}", json={"is_active": False}).status_code == 409
    assert as_admin.patch(f"/api/employees/{employee_user.id}", json={"role": "Admin"}).status_code == 400
    assert as_admin.patch("/api/employees/99999", json={"is_active": False}).status_code == 404


def test_employee_cannot_deactivate_anyone(as_employee, other_user, fresh):
    assert as_employee.patch(f"/api/employees/{other_user.id}", json={"is_active": False}).status_code == 403
    assert fresh(Employee, other_user.id).is_active is True
