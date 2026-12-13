"""Logging: audit events appear, secrets never do, errors are safe."""
import logging

from leave_api.utils.logging_config import RedactingFilter, log_event, mask_email


def _text(caplog):
    return "\n".join(r.getMessage() for r in caplog.records)


def test_login_success_and_failure_are_logged_without_secrets(caplog, client, employee_user):
    caplog.set_level(logging.INFO)
    client.post("/api/auth/login", json={"email": "employee@example.com", "password": "bad-guess-123"})
    ok = client.post("/api/auth/login",
                     json={"email": "employee@example.com", "password": "Test-Passw0rd!"})
    text = _text(caplog)
    assert "event=login_failed" in text and "event=login_success" in text
    assert f"actor_id={employee_user.id}" in text
    assert "bad-guess-123" not in text and "Test-Passw0rd!" not in text
    assert ok.get_json()["data"]["access_token"] not in text
    assert "employee@example.com" not in text  # only the masked form is logged


def test_business_events_log_request_and_actor_ids(caplog, as_employee, as_admin, employee_user,
                                                    admin_user, valid_payload):
    caplog.set_level(logging.INFO)
    leave_id = as_employee.post("/api/leaves", json=valid_payload).get_json()["data"]["id"]
    as_admin.patch(f"/api/leaves/{leave_id}/decision", json={"status": "Approved"})
    text = _text(caplog)
    assert f"event=leave_created request_id={leave_id} actor_id={employee_user.id}" in text
    assert f"event=leave_approved request_id={leave_id} actor_id={admin_user.id}" in text


def test_denied_action_and_ownership_violation_are_warnings(caplog, as_employee, as_other,
                                                             other_user, make_leave):
    caplog.set_level(logging.INFO)
    leave = make_leave(other_user)
    as_employee.get(f"/api/leaves/{leave.id}")
    as_employee.patch(f"/api/leaves/{leave.id}/decision", json={"status": "Approved"})
    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert any("event=ownership_violation" in w for w in warnings)
    assert any("event=authorization_denied" in w for w in warnings)


def test_unexpected_exception_is_logged_with_traceback_but_response_is_safe(app, caplog, client):
    @app.get("/api/boom")
    def boom():
        raise RuntimeError("super secret internal detail")

    caplog.set_level(logging.INFO)
    response = client.get("/api/boom")
    body = response.get_data(as_text=True)
    assert response.status_code == 500
    assert "super secret" not in body and "Traceback" not in body
    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert errors and errors[0].exc_info is not None


def test_startup_event_logged_without_secret_values(app, caplog):
    from leave_api import create_app
    from leave_api.config import TestingConfig
    caplog.set_level(logging.INFO)
    create_app(TestingConfig)
    text = _text(caplog)
    assert "event=api_startup" in text
    assert TestingConfig.JWT_SECRET_KEY not in text


def test_redaction_filter_masks_jwt_and_bearer_values():
    record = logging.LogRecord("x", logging.INFO, "", 0,
                               "auth Bearer abc.def.ghi and eyJhbGciOi.eyJzdWIiOi.sigsigsig", (), None)
    RedactingFilter().filter(record)
    assert "abc.def.ghi" not in record.msg and "eyJhbGciOi" not in record.msg


def test_log_event_drops_sensitive_keys_and_mask_email_hides_local_part(caplog):
    logger = logging.getLogger("leave_api.test")
    caplog.set_level(logging.INFO, logger="leave_api.test")
    log_event(logger, logging.INFO, "demo", password="hunter2", access_token="zzz", actor_id=7)
    assert "hunter2" not in caplog.text and "zzz" not in caplog.text and "actor_id=7" in caplog.text
    assert mask_email("alice@example.com") == "a***@example.com"
