"""Session helpers and access-control decorators for the client."""
import logging
import time
from functools import wraps

from flask import jsonify, redirect, render_template, session, url_for

logger = logging.getLogger("leave_client.auth")
SESSION_KEYS = ("access_token", "user", "token_expires_at")


def current_user():
    """Return the signed-in user dict, or None (clearing an expired session)."""
    if not session.get("access_token") or not session.get("user"):
        return None
    if time.time() >= session.get("token_expires_at", 0):
        logger.info("event=session_token_expired actor_id=%s", session["user"].get("id"))
        session.clear()
        return None
    return session["user"]


def start_session(token, expires_in, user):
    session.clear()
    session["access_token"] = token          # stays on the server; never sent to the browser
    session["token_expires_at"] = time.time() + int(expires_in)
    session["user"] = {k: user[k] for k in ("id", "full_name", "email", "role")}
    session.permanent = True


def home_for(user):
    return url_for("pages.admin_dashboard" if user["role"] == "Admin" else "pages.employee_dashboard")


def _deny_json(status, code, message, **extra):
    body = {"success": False, "error": {"code": code, "message": message}}
    body.update(extra)
    return jsonify(body), status


def login_required(view):
    """Page routes: redirect to the login screen when unauthenticated."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        if current_user() is None:
            return redirect(url_for("pages.login"))
        return view(*args, **kwargs)
    return wrapper


def role_required(role):
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            user = current_user()
            if user is None:
                return redirect(url_for("pages.login"))
            if user["role"] != role:
                logger.warning("event=page_access_denied actor_id=%s role=%s required=%s",
                               user["id"], user["role"], role)
                return render_template("error.html", code=403,
                                       message="You do not have access to this page."), 403
            return view(*args, **kwargs)
        return wrapper
    return decorator


def ajax_login_required(view):
    """AJAX routes: answer 401 JSON (the JS then returns the user to login)."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        if current_user() is None:
            return _deny_json(401, "session_expired", "Your session has expired. Please log in again.",
                              redirect=url_for("pages.login", expired=1))
        return view(*args, **kwargs)
    return wrapper


def ajax_role_required(role):
    def decorator(view):
        @wraps(view)
        @ajax_login_required
        def wrapper(*args, **kwargs):
            user = session["user"]
            if user["role"] != role:
                logger.warning("event=ajax_access_denied actor_id=%s role=%s required=%s",
                               user["id"], user["role"], role)
                return _deny_json(403, "forbidden", "You do not have permission to do that.")
            return view(*args, **kwargs)
        return wrapper
    return decorator
