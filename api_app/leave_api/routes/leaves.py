"""Leave request endpoints (authorisation + ownership enforced here/in services)."""
from flask import Blueprint, g, request

from ..services import leave_service as svc
from ..utils.auth import auth_required
from ..utils.errors import ApiError, ok
from ..utils.validators import clean_filters

bp = Blueprint("leaves", __name__, url_prefix="/api/leaves")


def _with_cache_header(response_tuple, cache_state):
    response, status = response_tuple
    response.headers["X-Cache"] = cache_state
    return response, status


@bp.get("")
@auth_required(roles=("Admin", "Employee"))
def list_leaves():
    filters = clean_filters(request.args, g.current_user.is_admin)
    items, state = svc.list_leaves(g.current_user, filters)
    return _with_cache_header(ok(items, count=len(items), cache=state), state)


@bp.get("/summary")
@auth_required(roles=("Admin", "Employee"))
def summary():
    counts, state = svc.summary(g.current_user)
    return _with_cache_header(ok(counts, cache=state), state)


@bp.post("")
@auth_required(roles=("Employee",))
def create_leave():
    leave = svc.create_leave(g.current_user, request.get_json(silent=True))
    return ok(leave.to_dict(), message="Leave request submitted", status=201)


@bp.get("/<int:leave_id>")
@auth_required(roles=("Admin", "Employee"))
def get_leave(leave_id):
    return ok(svc.get_for_user(leave_id, g.current_user).to_dict())


def _update(leave_id, partial):
    leave = svc.get_for_user(leave_id, g.current_user)
    svc.update_leave(leave, g.current_user, request.get_json(silent=True), partial)
    return ok(leave.to_dict(), message="Leave request updated")


@bp.put("/<int:leave_id>")
@auth_required(roles=("Admin", "Employee"))
def replace_leave(leave_id):
    return _update(leave_id, partial=False)


@bp.patch("/<int:leave_id>")
@auth_required(roles=("Admin", "Employee"))
def patch_leave(leave_id):
    return _update(leave_id, partial=True)


@bp.delete("/<int:leave_id>")
@auth_required(roles=("Admin", "Employee"))
def delete_leave(leave_id):
    leave = svc.get_for_user(leave_id, g.current_user)
    svc.cancel_leave(leave, g.current_user)
    return ok(message="Leave request cancelled")


@bp.patch("/<int:leave_id>/decision")
@auth_required(roles=("Admin",))
def decide(leave_id):
    leave = svc.get_for_user(leave_id, g.current_user)
    svc.decide_leave(leave, g.current_user, request.get_json(silent=True))
    return ok(leave.to_dict(), message=f"Leave request {leave.status.lower()}")
