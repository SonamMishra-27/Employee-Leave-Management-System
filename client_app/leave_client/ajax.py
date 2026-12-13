"""AJAX routes used by jQuery. They call the REST API server-side with the
access token from the server-side session, so the token never reaches the browser.
"""
import logging

from flask import Blueprint, jsonify, request, session

from .api_gateway import call_api
from .auth import ajax_login_required, ajax_role_required

bp = Blueprint("ajax", __name__, url_prefix="/ajax")
logger = logging.getLogger("leave_client.ajax")

LIST_FILTERS = ("status", "employee_id", "from_date", "to_date", "q")


def relay(method, path, body=None, params=None):
    """Forward to the API, translate session expiry, keep the JSON envelope."""
    result = call_api(method, path, token=session.get("access_token"), json=body, params=params)
    payload = dict(result.json)
    if result.status == 401:
        # Expired / invalid API token -> controlled return to the login screen.
        user = session.get("user") or {}
        logger.warning("event=api_token_rejected actor_id=%s path=%s", user.get("id"), path)
        session.clear()
        payload["error"] = {"code": "session_expired",
                            "message": "Your session has expired. Please log in again."}
        payload["redirect"] = "/login?expired=1"
    elif result.status >= 500:
        logger.error("event=api_server_error path=%s status=%s", path, result.status)
    if result.cache:
        payload["cache"] = result.cache
    return jsonify(payload), result.status


def _body():
    return request.get_json(silent=True)


def _filters():
    return {k: request.args[k] for k in LIST_FILTERS if request.args.get(k)}


@bp.get("/me")
@ajax_login_required
def me():
    return jsonify({"success": True, "data": session["user"]})


@bp.get("/summary")
@ajax_login_required
def summary():
    return relay("GET", "/api/leaves/summary")


@bp.get("/leaves")
@ajax_login_required
def list_leaves():
    return relay("GET", "/api/leaves", params=_filters())


@bp.post("/leaves")
@ajax_login_required
def create_leave():
    return relay("POST", "/api/leaves", body=_body())


@bp.get("/leaves/<int:leave_id>")
@ajax_login_required
def get_leave(leave_id):
    return relay("GET", f"/api/leaves/{leave_id}")


@bp.route("/leaves/<int:leave_id>", methods=["PUT", "PATCH"])
@ajax_login_required
def update_leave(leave_id):
    return relay(request.method, f"/api/leaves/{leave_id}", body=_body())


@bp.delete("/leaves/<int:leave_id>")
@ajax_login_required
def delete_leave(leave_id):
    return relay("DELETE", f"/api/leaves/{leave_id}")


@bp.patch("/leaves/<int:leave_id>/decision")
@ajax_role_required("Admin")
def decide(leave_id):
    return relay("PATCH", f"/api/leaves/{leave_id}/decision", body=_body())


@bp.get("/employees")
@ajax_role_required("Admin")
def employees():
    return relay("GET", "/api/employees")


@bp.post("/employees")
@ajax_role_required("Admin")
def create_employee():
    return relay("POST", "/api/employees", body=_body())


@bp.patch("/employees/<int:employee_id>")
@ajax_role_required("Admin")
def update_employee(employee_id):
    return relay("PATCH", f"/api/employees/{employee_id}", body=_body())


@bp.get("/employees/<int:employee_id>/leaves")
@ajax_role_required("Admin")
def employee_history(employee_id):
    return relay("GET", f"/api/employees/{employee_id}/leaves", params=_filters())
