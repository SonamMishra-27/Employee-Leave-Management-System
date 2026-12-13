"""Authentication endpoints. Login responses are never cached."""
import logging

from flask import Blueprint, current_app, g, request
from flask_jwt_extended import create_access_token
from werkzeug.security import generate_password_hash, check_password_hash

from ..models import Employee
from ..utils.auth import auth_required
from ..utils.errors import ApiError, ok
from ..utils.logging_config import log_event, mask_email
from ..utils.validators import require_json_object

bp = Blueprint("auth", __name__, url_prefix="/api/auth")
logger = logging.getLogger("leave_api.auth")

# Used to equalise timing when the e-mail is unknown (mitigates user enumeration).
_DUMMY_HASH = generate_password_hash("timing-equaliser")
_GENERIC_FAIL = "Invalid email or password"


@bp.post("/login")
def login():
    data = require_json_object(request.get_json(silent=True))
    email = data.get("email")
    password = data.get("password")
    if not isinstance(email, str) or not isinstance(password, str) or not email.strip() or not password:
        raise ApiError(400, "Email and password are required",
                       details={"email": "Required", "password": "Required"},
                       code="validation_error")

    email = email.strip().lower()
    user = Employee.query.filter_by(email=email).first()
    if user is None:
        check_password_hash(_DUMMY_HASH, password)
        valid = False
    else:
        valid = user.check_password(password) and user.is_active

    if not valid:
        log_event(logger, logging.WARNING, "login_failed",
                  user=mask_email(email), ip=request.remote_addr)
        raise ApiError(401, _GENERIC_FAIL, code="invalid_credentials")

    token = create_access_token(identity=str(user.id), additional_claims={"role": user.role})
    expires_in = int(current_app.config["JWT_ACCESS_TOKEN_EXPIRES"].total_seconds())
    log_event(logger, logging.INFO, "login_success", actor_id=user.id, role=user.role)
    return ok({
        "access_token": token,
        "token_type": "Bearer",
        "expires_in": expires_in,
        "user": {"id": user.id, "full_name": user.full_name,
                 "email": user.email, "role": user.role},
    }, message="Login successful")


@bp.get("/me")
@auth_required()
def me():
    return ok(g.current_user.to_dict())
