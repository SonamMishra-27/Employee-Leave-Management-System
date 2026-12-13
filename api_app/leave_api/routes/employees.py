"""Admin-only employee directory and per-employee request history."""
import logging

from flask import Blueprint, g, request
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from ..extensions import db
from ..models import Employee, LeaveRequest
from ..services import leave_service as svc
from ..utils.auth import auth_required
from ..utils.errors import ApiError, ok
from ..utils.logging_config import log_event
from ..utils.validators import clean_employee_payload, clean_filters, require_json_object

bp = Blueprint("employees", __name__, url_prefix="/api/employees")
logger = logging.getLogger("leave_api.employees")


@bp.get("")
@auth_required(roles=("Admin",))
def list_employees():
    rows = (
        db.session.query(Employee, func.count(LeaveRequest.id))
        .outerjoin(LeaveRequest, LeaveRequest.employee_id == Employee.id)
        .group_by(Employee.id)
        .order_by(Employee.role, Employee.full_name)
        .all()
    )
    data = [{**emp.to_dict(), "total_requests": total} for emp, total in rows]
    return ok(data, count=len(data))


@bp.get("/<int:employee_id>/leaves")
@auth_required(roles=("Admin",))
def employee_history(employee_id):
    employee = db.session.get(Employee, employee_id)
    if employee is None:
        raise ApiError(404, "Employee not found")
    filters = clean_filters(request.args, True)
    filters["employee_id"] = employee_id
    items, state = svc.list_leaves(g.current_user, filters)
    response, status = ok(items, count=len(items), cache=state, employee=employee.to_dict())
    response.headers["X-Cache"] = state
    return response, status


@bp.post("")
@auth_required(roles=("Admin",))
def create_employee():
    cleaned = clean_employee_payload(request.get_json(silent=True))
    if Employee.query.filter_by(email=cleaned["email"]).first():
        raise ApiError(409, "An account with this email already exists",
                       details={"email": "Already registered"}, code="duplicate_email")
    employee = Employee(full_name=cleaned["full_name"], email=cleaned["email"], role=cleaned["role"])
    employee.set_password(cleaned["password"])
    db.session.add(employee)
    try:
        db.session.commit()
    except IntegrityError:  # race with another admin creating the same e-mail
        db.session.rollback()
        raise ApiError(409, "An account with this email already exists",
                       details={"email": "Already registered"}, code="duplicate_email")
    log_event(logger, logging.INFO, "employee_created", employee_id=employee.id,
              role=employee.role, actor_id=g.current_user.id)
    return ok({**employee.to_dict(), "total_requests": 0}, message="Employee account created", status=201)


@bp.patch("/<int:employee_id>")
@auth_required(roles=("Admin",))
def update_employee(employee_id):
    """Activate / deactivate an account (the only editable field)."""
    data = require_json_object(request.get_json(silent=True))
    if set(data) != {"is_active"} or not isinstance(data["is_active"], bool):
        raise ApiError(400, "Send exactly one field: is_active (true/false)",
                       details={"is_active": "Must be true or false"}, code="validation_error")
    employee = db.session.get(Employee, employee_id)
    if employee is None:
        raise ApiError(404, "Employee not found")
    if employee.id == g.current_user.id:
        raise ApiError(409, "You cannot deactivate your own account", code="invalid_state")
    employee.is_active = data["is_active"]
    db.session.commit()
    log_event(logger, logging.INFO, "employee_activated" if employee.is_active else "employee_deactivated",
              employee_id=employee.id, actor_id=g.current_user.id)
    return ok(employee.to_dict(), message="Account " + ("activated" if employee.is_active else "deactivated"))
