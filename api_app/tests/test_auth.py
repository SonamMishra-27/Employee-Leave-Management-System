"""Authentication: valid / invalid login, token handling."""
from datetime import timedelta

from flask_jwt_extended import create_access_token

from leave_api.extensions import db


def test_valid_login_returns_token_and_minimal_user(client, employee_user):
    response = client.post("/api/auth/login",
                           json={"email": "employee@example.com", "password": "Test-Passw0rd!"})
    body = response.get_json()
    assert response.status_code == 200
    assert body["data"]["token_type"] == "Bearer"
    assert body["data"]["access_token"]
    assert body["data"]["user"] == {"id": employee_user.id, "full_name": "Eve Employee",
                                    "email": "employee@example.com", "role": "Employee"}
    assert "password" not in response.get_data(as_text=True).lower()


def test_login_email_is_case_insensitive(client, employee_user):
    response = client.post("/api/auth/login",
                           json={"email": "  EMPLOYEE@Example.com ", "password": "Test-Passw0rd!"})
    assert response.status_code == 200


def test_invalid_password_is_rejected_with_generic_message(client, employee_user):
    response = client.post("/api/auth/login",
                           json={"email": "employee@example.com", "password": "nope"})
    assert response.status_code == 401
    assert response.get_json()["error"]["message"] == "Invalid email or password"
    assert "access_token" not in response.get_data(as_text=True)


def test_unknown_email_gives_same_error_as_wrong_password(client, employee_user):
    wrong_pw = client.post("/api/auth/login",
                           json={"email": "employee@example.com", "password": "nope"})
    unknown = client.post("/api/auth/login",
                          json={"email": "ghost@example.com", "password": "nope"})
    assert unknown.status_code == wrong_pw.status_code == 401
    assert unknown.get_json() == wrong_pw.get_json()


def test_inactive_account_cannot_login(client, employee_user):
    employee_user.is_active = False
    db.session.commit()
    response = client.post("/api/auth/login",
                           json={"email": "employee@example.com", "password": "Test-Passw0rd!"})
    assert response.status_code == 401


def test_login_requires_email_and_password(client):
    response = client.post("/api/auth/login", json={"email": "employee@example.com"})
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "validation_error"


def test_login_with_non_json_body_is_400(client):
    response = client.post("/api/auth/login", data="email=a&password=b")
    assert response.status_code == 400


def test_me_returns_current_user_without_hash(as_employee, employee_user):
    response = as_employee.get("/api/auth/me")
    assert response.status_code == 200
    assert response.get_json()["data"]["email"] == "employee@example.com"
    assert "password_hash" not in response.get_json()["data"]


def test_protected_endpoint_without_token_is_401(client):
    response = client.get("/api/leaves")
    assert response.status_code == 401
    assert response.get_json()["success"] is False


def test_garbage_token_is_401(client):
    response = client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert response.status_code == 401


def test_expired_token_is_401(app, client, employee_user):
    token = create_access_token(identity=str(employee_user.id),
                                expires_delta=timedelta(seconds=-5))
    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    assert response.get_json()["error"]["code"] == "token_expired"


def test_token_of_deactivated_user_stops_working(client, as_employee, employee_user):
    employee_user.is_active = False
    db.session.commit()
    assert as_employee.get("/api/auth/me").status_code == 401
