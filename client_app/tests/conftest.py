"""Fixtures for the Flask *client* tests.

The client is wired to the REAL API application running in-process: the
gateway's HTTP transport is replaced by a function that calls the API's Flask
test client. No server has to be started, and nothing is mocked at the
database / business-logic level.
"""
import re

import pytest

from leave_api import create_app as create_api_app
from leave_api.config import TestingConfig as ApiTestingConfig
from leave_api.extensions import db
from leave_api.models import Employee, LeaveRequest
from leave_client import create_app as create_client_app
from leave_client.api_gateway import ApiResponse
from leave_client.config import TestingConfig as ClientTestingConfig

PASSWORD = "Test-Passw0rd!"


@pytest.fixture
def api_app():
    app = create_api_app(ApiTestingConfig)
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


def _add_user(name, email, role="Employee"):
    user = Employee(full_name=name, email=email, role=role)
    user.set_password(PASSWORD)
    db.session.add(user)
    db.session.commit()
    return user


@pytest.fixture
def users(api_app):
    return {
        "admin": _add_user("Ada Admin", "admin@example.com", "Admin"),
        "employee": _add_user("Eve Employee", "employee@example.com"),
        "other": _add_user("Oscar Other", "other@example.com"),
    }


def make_transport(api_app):
    api_client = api_app.test_client()

    def transport(method, path, token=None, json=None, params=None):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        response = api_client.open(path, method=method, json=json, query_string=params, headers=headers)
        return ApiResponse(response.status_code, response.get_json(silent=True),
                           response.headers.get("X-Cache"))
    return transport


def build_client_app(api_app, tmp_path, **overrides):
    class Cfg(ClientTestingConfig):
        SESSION_FILE_DIR = str(tmp_path / "sessions")
        API_TRANSPORT = staticmethod(make_transport(api_app))

    for key, value in overrides.items():
        setattr(Cfg, key, value)
    return create_client_app(Cfg)


@pytest.fixture
def client_app(api_app, users, tmp_path):
    return build_client_app(api_app, tmp_path)


@pytest.fixture
def client(client_app):
    return client_app.test_client()


def _login(client, email, password=PASSWORD):
    return client.post("/login", json={"email": email, "password": password})


@pytest.fixture
def login():
    """login(client, email, password=...) -> response (JSON login, like the AJAX form)."""
    return _login


@pytest.fixture
def password():
    return PASSWORD


@pytest.fixture
def build_app(api_app, tmp_path):
    """build_app(**config_overrides) -> a client app wired to the in-process API."""
    return lambda **overrides: build_client_app(api_app, tmp_path, **overrides)


@pytest.fixture
def employee_client(client_app, users):
    c = client_app.test_client()
    assert _login(c, "employee@example.com").status_code == 200
    return c


@pytest.fixture
def admin_client(client_app, users):
    c = client_app.test_client()
    assert _login(c, "admin@example.com").status_code == 200
    return c


@pytest.fixture
def make_leave(api_app):
    from datetime import date

    def _make(employee, status="Pending", reason="Family event"):
        leave = LeaveRequest(employee_id=employee.id, leave_type="Casual",
                             start_date=date(2026, 12, 18), end_date=date(2026, 12, 20),
                             reason=reason, status=status)
        db.session.add(leave)
        db.session.commit()
        return leave
    return _make


@pytest.fixture
def fresh():
    def _fresh(model, pk):
        db.session.expire_all()
        return db.session.get(model, pk)
    return _fresh


def _csrf_from(response):
    html = response.get_data(as_text=True)
    return re.search(r'name="csrf-token" content="([^"]+)"', html).group(1)


@pytest.fixture
def csrf_from():
    """csrf_from(response) -> the CSRF token embedded in an HTML page."""
    return _csrf_from
