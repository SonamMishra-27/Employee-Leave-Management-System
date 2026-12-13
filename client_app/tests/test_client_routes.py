"""Client application: pages, session, AJAX relay, CSRF, token handling."""
import pytest

from leave_api.models import LeaveRequest

PAYLOAD = {"leave_type": "Casual", "start_date": "2026-12-18",
           "end_date": "2026-12-20", "reason": "Personal work"}


# ----------------------------------------------------------- login / session --
def test_login_page_is_public(client):
    response = client.get("/login")
    assert response.status_code == 200 and b"Sign in" in response.data


def test_valid_login_starts_session_and_redirects_by_role(client, login):
    response = login(client, "employee@example.com")
    assert response.status_code == 200
    assert response.get_json()["redirect"] == "/employee/dashboard"
    with client.session_transaction() as sess:
        assert sess["user"]["email"] == "employee@example.com" and sess["access_token"]


def test_admin_login_redirects_to_admin_dashboard(client, login):
    assert login(client, "admin@example.com").get_json()["redirect"] == "/admin/dashboard"


def test_invalid_login_returns_401_and_user_is_not_authenticated(client, login):
    response = login(client, "employee@example.com", "wrong-password")
    assert response.status_code == 401
    assert response.get_json()["error"]["message"] == "Invalid email or password."
    with client.session_transaction() as sess:
        assert "user" not in sess and "access_token" not in sess
    assert client.get("/employee/dashboard").status_code == 302


def test_form_post_login_failure_rerenders_page_with_401(client):
    response = client.post("/login", data={"email": "employee@example.com", "password": "bad"})
    assert response.status_code == 401 and b"Invalid email or password" in response.data


def test_login_with_missing_fields_is_400(client):
    assert client.post("/login", json={"email": "employee@example.com"}).status_code == 400


def test_api_token_is_never_sent_to_the_browser(client, login):
    response = login(client, "employee@example.com")
    with client.session_transaction() as sess:
        token = sess["access_token"]
    page = client.get("/employee/dashboard")
    set_cookie = " ".join(response.headers.getlist("Set-Cookie"))
    assert token not in response.get_data(as_text=True)
    assert token not in page.get_data(as_text=True)
    assert token not in set_cookie  # cookie holds only an opaque session id


def test_session_cookie_is_httponly_and_samesite(client, login):
    cookie = login(client, "employee@example.com").headers.get("Set-Cookie")
    assert "HttpOnly" in cookie and "SameSite=Lax" in cookie


def test_logout_clears_session_and_blocks_protected_pages(employee_client):
    assert employee_client.get("/employee/dashboard").status_code == 200
    response = employee_client.post("/logout", json={})
    assert response.status_code == 200 and response.get_json()["redirect"] == "/login"
    with employee_client.session_transaction() as sess:
        assert "access_token" not in sess and "user" not in sess
    assert employee_client.get("/employee/dashboard").status_code == 302
    assert employee_client.get("/ajax/leaves").status_code == 401


# ---------------------------------------------------------- protected routes --
@pytest.mark.parametrize("path", ["/employee/dashboard", "/employee/leaves",
                                  "/admin/dashboard", "/admin/employees"])
def test_unauthenticated_pages_redirect_to_login(client, path):
    response = client.get(path)
    assert response.status_code == 302 and "/login" in response.headers["Location"]


@pytest.mark.parametrize("path", ["/ajax/leaves", "/ajax/summary", "/ajax/employees", "/ajax/me"])
def test_unauthenticated_ajax_returns_401_json_with_redirect(client, path):
    response = client.get(path)
    assert response.status_code == 401 and response.get_json()["redirect"].startswith("/login")


def test_employee_cannot_open_admin_pages(employee_client):
    assert employee_client.get("/admin/dashboard").status_code == 403
    assert employee_client.get("/admin/employees").status_code == 403


def test_admin_cannot_open_employee_pages_but_can_open_admin_pages(admin_client):
    assert admin_client.get("/employee/dashboard").status_code == 403
    assert admin_client.get("/admin/dashboard").status_code == 200


def test_authenticated_pages_are_not_cacheable_and_have_security_headers(employee_client):
    response = employee_client.get("/employee/dashboard")
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "default-src 'self'" in response.headers["Content-Security-Policy"]


def test_pages_render_role_appropriate_navigation(employee_client, admin_client):
    assert b"My Leaves" in employee_client.get("/employee/dashboard").data
    assert b"All Requests" not in employee_client.get("/employee/dashboard").data
    assert b"All Requests" in admin_client.get("/admin/dashboard").data


# ------------------------------------------------------------- AJAX relays ----
def test_ajax_create_then_list_roundtrip(employee_client, users, fresh):
    created = employee_client.post("/ajax/leaves", json=PAYLOAD)
    assert created.status_code == 201
    listing = employee_client.get("/ajax/leaves").get_json()
    assert listing["count"] == 1 and listing["data"][0]["status"] == "Pending"
    assert fresh(LeaveRequest, created.get_json()["data"]["id"]).employee_id == users["employee"].id


def test_ajax_validation_errors_are_passed_through(employee_client):
    response = employee_client.post("/ajax/leaves", json=dict(PAYLOAD, end_date="2026-12-01"))
    assert response.status_code == 400
    assert "end_date" in response.get_json()["error"]["details"]


def test_ajax_list_exposes_api_cache_state(employee_client):
    first, second = employee_client.get("/ajax/leaves"), employee_client.get("/ajax/leaves")
    assert (first.get_json()["cache"], second.get_json()["cache"]) == ("MISS", "HIT")


def test_employee_ajax_cannot_approve_even_with_crafted_request(employee_client, users,
                                                                  make_leave, fresh):
    leave = make_leave(users["employee"])
    response = employee_client.patch(f"/ajax/leaves/{leave.id}/decision", json={"status": "Approved"})
    assert response.status_code == 403
    assert fresh(LeaveRequest, leave.id).status == "Pending"


def test_employee_ajax_cannot_see_another_employees_request(employee_client, users, make_leave):
    foreign = make_leave(users["other"])
    assert employee_client.get(f"/ajax/leaves/{foreign.id}").status_code == 404
    assert employee_client.delete(f"/ajax/leaves/{foreign.id}").status_code == 404


def test_employee_ajax_edit_and_cancel_own_pending_request(employee_client, users, make_leave, fresh):
    leave = make_leave(users["employee"])
    edit = employee_client.put(f"/ajax/leaves/{leave.id}", json=dict(PAYLOAD, reason="Edited reason"))
    assert edit.status_code == 200 and fresh(LeaveRequest, leave.id).reason == "Edited reason"
    assert employee_client.delete(f"/ajax/leaves/{leave.id}").status_code == 200
    assert fresh(LeaveRequest, leave.id) is None


def test_admin_ajax_lists_all_and_decides(admin_client, users, make_leave, fresh):
    leave = make_leave(users["employee"])
    make_leave(users["other"])
    assert admin_client.get("/ajax/leaves").get_json()["count"] == 2
    response = admin_client.patch(f"/ajax/leaves/{leave.id}/decision",
                                  json={"status": "Approved", "admin_comment": "Enjoy"})
    assert response.status_code == 200 and fresh(LeaveRequest, leave.id).status == "Approved"


def test_admin_ajax_employee_history(admin_client, users, make_leave):
    make_leave(users["employee"])
    response = admin_client.get(f"/ajax/employees/{users['employee'].id}/leaves")
    assert response.status_code == 200 and response.get_json()["count"] == 1


def test_employee_blocked_from_admin_ajax_routes_before_reaching_api(employee_client, users):
    assert employee_client.get("/ajax/employees").status_code == 403
    assert employee_client.get(f"/ajax/employees/{users['employee'].id}/leaves").status_code == 403


# ------------------------------------------------ expiry / failure handling ---
def test_invalid_or_expired_api_token_clears_session_and_returns_to_login(employee_client):
    with employee_client.session_transaction() as sess:
        sess["access_token"] = "tampered.or.expired"
    response = employee_client.get("/ajax/leaves")
    assert response.status_code == 401
    assert response.get_json()["redirect"] == "/login?expired=1"
    with employee_client.session_transaction() as sess:
        assert "access_token" not in sess
    assert employee_client.get("/employee/dashboard").status_code == 302


def test_locally_expired_session_requires_new_login(employee_client):
    with employee_client.session_transaction() as sess:
        sess["token_expires_at"] = 0
    assert employee_client.get("/employee/dashboard").status_code == 302
    assert employee_client.get("/ajax/summary").status_code == 401


def test_login_page_shows_session_expired_notice(client):
    assert b"session has expired" in client.get("/login?expired=1").data


def test_api_outage_returns_503_instead_of_crashing(client_app, users, login):
    c = client_app.test_client()
    login(c, "employee@example.com")

    def down(*_a, **_k):
        raise ConnectionError("API is down")
    client_app.config["API_TRANSPORT"] = down
    response = c.get("/ajax/leaves")
    assert response.status_code == 503
    assert "temporarily unavailable" in response.get_json()["error"]["message"]


def test_login_when_api_is_down_shows_safe_message(client_app, users):
    def down(*_a, **_k):
        raise ConnectionError("boom")
    client_app.config["API_TRANSPORT"] = down
    response = client_app.test_client().post("/login", json={"email": "a@b.co", "password": "x"})
    assert response.status_code == 503 and "boom" not in response.get_data(as_text=True)


# ------------------------------------------------------------------- CSRF -----
def test_csrf_protection_rejects_state_changing_requests_without_token(users, csrf_from, build_app, password):
    app = build_app(WTF_CSRF_ENABLED=True)
    c = app.test_client()
    missing = c.post("/login", json={"email": "employee@example.com", "password": password})
    assert missing.status_code == 400 and missing.get_json()["error"]["code"] == "csrf_failed"

    token = csrf_from(c.get("/login"))
    ok = c.post("/login", json={"email": "employee@example.com", "password": password},
                headers={"X-CSRFToken": token})
    assert ok.status_code == 200

    # after login, mutating AJAX calls also need the header
    assert c.post("/ajax/leaves", json=PAYLOAD).status_code == 400
    token = csrf_from(c.get("/employee/leaves"))
    assert c.post("/ajax/leaves", json=PAYLOAD, headers={"X-CSRFToken": token}).status_code == 201


def test_logout_requires_csrf_token(users, csrf_from, build_app, password):
    app = build_app(WTF_CSRF_ENABLED=True)
    c = app.test_client()
    token = csrf_from(c.get("/login"))
    c.post("/login", json={"email": "employee@example.com", "password": password},
           headers={"X-CSRFToken": token})
    assert c.post("/logout").status_code == 400
    assert c.get("/employee/dashboard").status_code == 200  # still logged in


def test_unknown_page_returns_404_html_and_unknown_ajax_returns_json(employee_client):
    assert employee_client.get("/nope").status_code == 404
    assert employee_client.get("/ajax/nope").get_json()["error"]["code"] == "not_found"


# ------------------------------------------- pages render / employee admin ----
def test_all_employee_pages_render_with_expected_ui(employee_client):
    leaves = employee_client.get("/employee/leaves").get_data(as_text=True)
    dash = employee_client.get("/employee/dashboard").get_data(as_text=True)
    assert 'id="leave-form"' in leaves and 'id="edit-modal"' in leaves and "static/js/employee.js" in leaves
    assert 'id="summary-cards"' in dash and 'data-stat="Pending"' in dash


def test_all_admin_pages_render_with_expected_ui(admin_client):
    dash = admin_client.get("/admin/dashboard").get_data(as_text=True)
    people = admin_client.get("/admin/employees").get_data(as_text=True)
    assert 'id="filter-form"' in dash and 'id="decision-modal"' in dash
    assert 'id="employee-form"' in people and "static/js/admin.js" in people


def test_admin_can_create_and_deactivate_employee_through_ajax(admin_client, users, client_app, login):
    created = admin_client.post("/ajax/employees", json={"full_name": "Nina New", "email": "nina@example.com",
                                                          "password": "Secret123", "role": "Employee"})
    assert created.status_code == 201
    new_id = created.get_json()["data"]["id"]
    assert login(client_app.test_client(), "nina@example.com", "Secret123").status_code == 200
    assert admin_client.patch(f"/ajax/employees/{new_id}", json={"is_active": False}).status_code == 200
    assert login(client_app.test_client(), "nina@example.com", "Secret123").status_code == 401


def test_employee_cannot_create_accounts_via_ajax(employee_client):
    response = employee_client.post("/ajax/employees", json={"full_name": "X Y", "email": "x@y.co", "password": "Secret123"})
    assert response.status_code == 403


def test_ajax_create_employee_validation_errors_reach_the_form(admin_client):
    response = admin_client.post("/ajax/employees", json={"full_name": "", "email": "bad", "password": "x"})
    assert response.status_code == 400 and "email" in response.get_json()["error"]["details"]


def test_login_page_is_the_branded_split_screen(client):
    html = client.get("/login").get_data(as_text=True)
    assert "LeaveFlow" in html and 'id="pw-toggle"' in html and "Sign in" in html
