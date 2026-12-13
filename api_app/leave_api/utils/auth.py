"""Token authentication + role / ownership guards (enforced server-side)."""
import logging
from functools import wraps

from flask import g, request
from flask_jwt_extended import get_jwt_identity, verify_jwt_in_request

from ..extensions import db
from ..models import Employee
from .errors import ApiError
from .logging_config import log_event

logger = logging.getLogger("leave_api.security")


def load_current_user():
    """Validate the bearer token and load the *current* DB user.

    Role and is_active come from the database, not from the token, so a
    deactivated or demoted user loses access immediately.
    """
    verify_jwt_in_request()
    try:
        user = db.session.get(Employee, int(get_jwt_identity()))
    except (TypeError, ValueError):
        user = None
    if user is None or not user.is_active:
        raise ApiError(401, "Authentication required or token is no longer valid")
    g.current_user = user
    return user


def auth_required(roles=None):
    """Require a valid token and (optionally) one of ``roles``."""
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            user = load_current_user()
            if roles and user.role not in roles:
                log_event(logger, logging.WARNING, "authorization_denied",
                          actor_id=user.id, role=user.role,
                          method=request.method, path=request.path)
                raise ApiError(403, "You do not have permission to perform this action")
            return view(*args, **kwargs)
        return wrapper
    return decorator
