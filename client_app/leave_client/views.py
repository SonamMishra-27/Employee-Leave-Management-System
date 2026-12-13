"""Page routes (HTML) plus login / logout."""
import logging

from flask import (Blueprint, current_app, jsonify, redirect, render_template,
                   request, session, url_for)

from .api_gateway import call_api
from .auth import (current_user, home_for, login_required, role_required, start_session)

bp = Blueprint("pages", __name__)
logger = logging.getLogger("leave_client.views")


def _wants_json():
    return (request.is_json or request.headers.get("X-Requested-With") == "XMLHttpRequest"
            or request.accept_mimetypes.best == "application/json")


def _mask(email):
    local, _, domain = (email or "").partition("@")
    return f"{local[:1]}***@{domain}" if domain else "invalid"


@bp.get("/")
def index():
    user = current_user()
    return redirect(home_for(user) if user else url_for("pages.login"))


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        user = current_user()
        if user:
            return redirect(home_for(user))
        notice = "Your session has expired. Please log in again." if request.args.get("expired") else None
        return render_template("login.html", notice=notice)

    # ---- POST: accepts JSON (AJAX) or a classic form post ---------------------
    payload = request.get_json(silent=True) if request.is_json else request.form
    email = (payload or {}).get("email", "")
    password = (payload or {}).get("password", "")
    email = email.strip() if isinstance(email, str) else ""

    def fail(status, message, details=None):
        if _wants_json():
            body = {"success": False, "error": {"code": "login_failed", "message": message}}
            if details:
                body["error"]["details"] = details
            return jsonify(body), status
        return render_template("login.html", error=message), status

    if not email or not isinstance(password, str) or not password:
        return fail(400, "Please enter your email and password.",
                    {"email": "Required" if not email else "", "password": "Required" if not password else ""})

    result = call_api("POST", "/api/auth/login", json={"email": email, "password": password})
    if result.status == 200 and result.json.get("success"):
        data = result.json["data"]
        start_session(data["access_token"], data["expires_in"], data["user"])
        logger.info("event=client_login_success actor_id=%s role=%s", data["user"]["id"], data["user"]["role"])
        target = home_for(session["user"])
        if _wants_json():
            # NOTE: the token is deliberately NOT returned to the browser.
            return jsonify({"success": True, "redirect": target, "user": session["user"]})
        return redirect(target)

    logger.warning("event=client_login_failed user=%s api_status=%s", _mask(email), result.status)
    if result.status in (401, 400):
        return fail(401, "Invalid email or password.")
    return fail(503 if result.status >= 500 else result.status,
                result.json.get("error", {}).get("message", "Login is unavailable right now."))


@bp.post("/logout")
def logout():
    user = session.get("user")
    session.clear()
    if user:
        logger.info("event=client_logout actor_id=%s", user.get("id"))
    if _wants_json():
        return jsonify({"success": True, "redirect": url_for("pages.login")})
    return redirect(url_for("pages.login"))


@bp.get("/employee/dashboard")
@role_required("Employee")
def employee_dashboard():
    return render_template("employee_dashboard.html")


@bp.get("/employee/leaves")
@role_required("Employee")
def employee_leaves():
    return render_template("employee_leaves.html")


@bp.get("/admin/dashboard")
@role_required("Admin")
def admin_dashboard():
    return render_template("admin_dashboard.html")


@bp.get("/admin/employees")
@role_required("Admin")
def admin_employees():
    return render_template("admin_employees.html")


@bp.get("/health")
def health():
    return jsonify({"status": "ok"})
