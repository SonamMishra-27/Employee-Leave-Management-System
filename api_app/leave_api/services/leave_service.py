"""Business logic for leave requests (validation, rules, persistence, cache)."""
import logging

from sqlalchemy import func, or_
from sqlalchemy.orm import joinedload

from ..extensions import db
from ..models import Employee, LeaveRequest, STATUSES
from ..utils.cache_utils import cached_read, invalidate_leave_cache
from ..utils.errors import ApiError
from ..utils.logging_config import log_event
from ..utils.validators import clean_decision_payload, clean_leave_payload

logger = logging.getLogger("leave_api.leaves")


# ---------------------------------------------------------------- reads ----
def _query_for(user, filters):
    query = LeaveRequest.query.options(joinedload(LeaveRequest.employee))
    if not user.is_admin:
        query = query.filter(LeaveRequest.employee_id == user.id)  # hard scope
    elif filters.get("employee_id"):
        query = query.filter(LeaveRequest.employee_id == filters["employee_id"])
    if filters.get("status"):
        query = query.filter(LeaveRequest.status == filters["status"])
    # date range = overlap with [from_date, to_date]
    if filters.get("from_date"):
        query = query.filter(LeaveRequest.end_date >= filters["from_date"])
    if filters.get("to_date"):
        query = query.filter(LeaveRequest.start_date <= filters["to_date"])
    if filters.get("q"):
        like = f"%{filters['q']}%"
        query = query.join(Employee).filter(
            or_(Employee.full_name.ilike(like), Employee.email.ilike(like))
        )
    return query.order_by(LeaveRequest.created_at.desc(), LeaveRequest.id.desc())


def list_leaves(user, filters):
    def load():
        return [lr.to_dict() for lr in _query_for(user, filters).all()]
    return cached_read("list", user, filters, load)


def summary(user):
    def load():
        query = db.session.query(LeaveRequest.status, func.count(LeaveRequest.id))
        if not user.is_admin:
            query = query.filter(LeaveRequest.employee_id == user.id)
        counts = {s: 0 for s in STATUSES}
        counts.update(dict(query.group_by(LeaveRequest.status).all()))
        counts["Total"] = sum(counts[s] for s in STATUSES)
        return counts
    return cached_read("summary", user, {}, load)


def get_for_user(leave_id, user):
    """Fetch a request enforcing ownership.

    Another employee's request is reported as 404 (not 403) so IDs cannot be
    enumerated; the attempt is logged as a WARNING for audit.
    """
    leave = db.session.get(LeaveRequest, leave_id)
    if leave is None:
        raise ApiError(404, "Leave request not found")
    if not user.is_admin and leave.employee_id != user.id:
        log_event(logger, logging.WARNING, "ownership_violation",
                  actor_id=user.id, request_id=leave_id)
        raise ApiError(404, "Leave request not found")
    return leave


# ------------------------------------------------------------- mutations ---
def _commit():
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise


def create_leave(user, data):
    cleaned = clean_leave_payload(data)
    leave = LeaveRequest(employee_id=user.id, status="Pending", **cleaned)
    db.session.add(leave)
    _commit()
    invalidate_leave_cache("leave_created")
    log_event(logger, logging.INFO, "leave_created", request_id=leave.id, actor_id=user.id)
    return leave


def _require_owner_pending(leave, user, action):
    if user.is_admin or leave.employee_id != user.id:
        log_event(logger, logging.WARNING, "authorization_denied",
                  actor_id=user.id, request_id=leave.id, action=action)
        raise ApiError(403, "Only the owner of a request can " + action + " it")
    if leave.status != "Pending":
        raise ApiError(409, f"Only Pending requests can be {action}ed; this one is {leave.status}",
                       code="invalid_state")


def update_leave(leave, user, data, partial):
    _require_owner_pending(leave, user, "edit")
    cleaned = clean_leave_payload(data, existing=leave, partial=partial)
    for field, value in cleaned.items():
        setattr(leave, field, value)
    _commit()
    invalidate_leave_cache("leave_updated")
    log_event(logger, logging.INFO, "leave_updated", request_id=leave.id, actor_id=user.id)
    return leave


def cancel_leave(leave, user):
    _require_owner_pending(leave, user, "cancel")
    leave_id = leave.id
    db.session.delete(leave)
    _commit()
    invalidate_leave_cache("leave_cancelled")
    log_event(logger, logging.INFO, "leave_cancelled", request_id=leave_id, actor_id=user.id)


def decide_leave(leave, admin, data):
    """Approve/reject a Pending request. Final decisions are immutable."""
    status, comment = clean_decision_payload(data)
    if leave.status != "Pending":
        raise ApiError(
            409, f"This request is already {leave.status}; final decisions cannot be changed",
            code="invalid_state")
    leave.status = status
    leave.admin_comment = comment
    _commit()
    invalidate_leave_cache("leave_decided")
    log_event(logger, logging.INFO, f"leave_{status.lower()}",
              request_id=leave.id, actor_id=admin.id)
    return leave
