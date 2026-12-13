"""Shared fixtures for the REST API tests.

* ``app``       - fresh app using TestingConfig (in-memory SQLite, never the dev DB)
* ``client``    - Flask test client (no server needs to be running)
* users         - one Admin and two Employees with a known test password
* ``as_admin`` / ``as_employee`` / ``as_other`` - clients that send a real JWT
  obtained through the real login endpoint
Every test gets a brand-new database, so tests are independent and repeatable.
"""
import pytest

from leave_api import create_app
from leave_api.config import TestingConfig
from leave_api.extensions import db
from leave_api.models import Employee, LeaveRequest

PASSWORD = "Test-Passw0rd!"

VALID_PAYLOAD = {
    "leave_type": "Casual",
    "start_date": "2026-12-18",
    "end_date": "2026-12-20",
    "reason": "Personal work",
}


@pytest.fixture
def app():
    app = create_app(TestingConfig)
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def _make_user(name, email, role="Employee", active=True):
    user = Employee(full_name=name, email=email, role=role, is_active=active)
    user.set_password(PASSWORD)
    db.session.add(user)
    db.session.commit()
    return user


@pytest.fixture
def admin_user(app):
    return _make_user("Ada Admin", "admin@example.com", "Admin")


@pytest.fixture
def employee_user(app):
    return _make_user("Eve Employee", "employee@example.com")


@pytest.fixture
def other_user(app):
    return _make_user("Oscar Other", "other@example.com")


class ApiAs:
    """Tiny helper: a test client that always sends one user's bearer token."""

    def __init__(self, client, token):
        self.client, self.token = client, token

    def _h(self):
        return {"Authorization": f"Bearer {self.token}"}

    def get(self, url, **kw):
        return self.client.get(url, headers=self._h(), **kw)

    def post(self, url, json=None, **kw):
        return self.client.post(url, json=json, headers=self._h(), **kw)

    def put(self, url, json=None, **kw):
        return self.client.put(url, json=json, headers=self._h(), **kw)

    def patch(self, url, json=None, **kw):
        return self.client.patch(url, json=json, headers=self._h(), **kw)

    def delete(self, url, **kw):
        return self.client.delete(url, headers=self._h(), **kw)


def login_token(client, email, password=PASSWORD):
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.get_json()
    return response.get_json()["data"]["access_token"]


@pytest.fixture
def admin_token(client, admin_user):
    return login_token(client, admin_user.email)


@pytest.fixture
def employee_token(client, employee_user):
    return login_token(client, employee_user.email)


@pytest.fixture
def as_admin(client, admin_token):
    return ApiAs(client, admin_token)


@pytest.fixture
def as_employee(client, employee_token):
    return ApiAs(client, employee_token)


@pytest.fixture
def as_other(client, other_user):
    return ApiAs(client, login_token(client, other_user.email))


@pytest.fixture
def make_leave(app):
    """Factory creating a LeaveRequest directly in the DB."""
    def _make(employee, status="Pending", **overrides):
        data = dict(VALID_PAYLOAD, **overrides)
        from datetime import date
        leave = LeaveRequest(
            employee_id=employee.id, leave_type=data["leave_type"],
            start_date=date.fromisoformat(data["start_date"]),
            end_date=date.fromisoformat(data["end_date"]),
            reason=data["reason"], status=status)
        db.session.add(leave)
        db.session.commit()
        return leave
    return _make


@pytest.fixture
def fresh():
    """Reload a row from the DB, bypassing the test session's identity map."""
    def _fresh(model, pk):
        db.session.expire_all()
        return db.session.get(model, pk)
    return _fresh


@pytest.fixture
def valid_payload():
    return dict(VALID_PAYLOAD)
