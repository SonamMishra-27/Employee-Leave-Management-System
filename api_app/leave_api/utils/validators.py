"""Server-side input validation and normalisation."""
import re
from datetime import date

from .errors import ApiError

LEAVE_TYPES = ("Casual", "Sick", "Annual", "Unpaid", "Other")
DECISION_STATUSES = ("Approved", "Rejected")
ALL_STATUSES = ("Pending", "Approved", "Rejected")
EMPLOYEE_WRITABLE = ("leave_type", "start_date", "end_date", "reason")
MAX_REASON = 500
MIN_REASON = 3
MAX_COMMENT = 500
MAX_SPAN_DAYS = 365

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def require_json_object(data):
    if not isinstance(data, dict):
        raise ApiError(400, "Request body must be a JSON object")
    return data


def clean_text(value):
    return _CTRL_RE.sub("", value).strip()


def parse_date(value, field, errors):
    if not isinstance(value, str) or not _DATE_RE.match(value.strip()):
        errors[field] = "Use the format YYYY-MM-DD"
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        errors[field] = "Not a valid calendar date"
        return None


def normalise_status(value):
    if not isinstance(value, str):
        return None
    candidate = value.strip().title()
    return candidate if candidate in ALL_STATUSES else None


def clean_leave_payload(data, existing=None, partial=False):
    """Validate an employee create/update payload.

    ``existing`` (a LeaveRequest) supplies current values for partial updates so
    the date range is always validated on the merged result.
    Returns a dict of cleaned column values.
    """
    require_json_object(data)

    # Employees may never set status / admin_comment / employee_id / id ...
    forbidden = [k for k in data if k not in EMPLOYEE_WRITABLE]
    if forbidden:
        raise ApiError(
            400, "Some fields cannot be set through this endpoint",
            details={k: "This field is not allowed" for k in forbidden},
        )
    if partial and not data:
        raise ApiError(400, "Provide at least one field to update",
                       details={f: "optional" for f in EMPLOYEE_WRITABLE})

    errors, cleaned = {}, {}

    def current(field):
        if field in data:
            return data[field]
        if existing is not None:
            value = getattr(existing, field)
            return value.isoformat() if isinstance(value, date) else value
        return None

    # leave_type
    if "leave_type" in data or not partial:
        raw = current("leave_type")
        if raw is None or raw == "":
            errors["leave_type"] = "This field is required"
        elif not isinstance(raw, str):
            errors["leave_type"] = "Must be a string"
        else:
            match = next((t for t in LEAVE_TYPES if t.lower() == raw.strip().lower()), None)
            if match is None:
                errors["leave_type"] = f"Must be one of: {', '.join(LEAVE_TYPES)}"
            else:
                cleaned["leave_type"] = match

    # reason
    if "reason" in data or not partial:
        raw = current("reason")
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            errors["reason"] = "This field is required"
        elif not isinstance(raw, str):
            errors["reason"] = "Must be a string"
        else:
            text = clean_text(raw)
            if len(text) < MIN_REASON:
                errors["reason"] = f"Must be at least {MIN_REASON} characters"
            elif len(text) > MAX_REASON:
                errors["reason"] = f"Must be at most {MAX_REASON} characters"
            else:
                cleaned["reason"] = text

    # dates
    parsed = {}
    for field in ("start_date", "end_date"):
        if field in data or not partial:
            raw = current(field)
            if raw is None or (isinstance(raw, str) and not raw.strip()):
                errors[field] = "This field is required"
            else:
                parsed[field] = parse_date(raw, field, errors)
    start = parsed.get("start_date")
    end = parsed.get("end_date")
    if existing is not None:  # merge with stored values for the cross-field check
        start = start if "start_date" in parsed else existing.start_date
        end = end if "end_date" in parsed else existing.end_date
    if start and end:
        if end < start:
            errors["end_date"] = "End date must not be before the start date"
        elif (end - start).days + 1 > MAX_SPAN_DAYS:
            errors["end_date"] = f"A request cannot span more than {MAX_SPAN_DAYS} days"
        else:
            if "start_date" in parsed and parsed["start_date"]:
                cleaned["start_date"] = parsed["start_date"]
            if "end_date" in parsed and parsed["end_date"]:
                cleaned["end_date"] = parsed["end_date"]
            if existing is None:
                cleaned["start_date"], cleaned["end_date"] = start, end

    if errors:
        raise ApiError(400, "Validation failed", details=errors, code="validation_error")
    return cleaned


def clean_decision_payload(data):
    require_json_object(data)
    unknown = [k for k in data if k not in ("status", "admin_comment")]
    if unknown:
        raise ApiError(400, "Unknown fields in decision",
                       details={k: "This field is not allowed" for k in unknown})
    errors = {}
    status = normalise_status(data.get("status"))
    if status not in DECISION_STATUSES:
        errors["status"] = "Must be 'Approved' or 'Rejected'"
    comment = data.get("admin_comment")
    if comment is not None:
        if not isinstance(comment, str):
            errors["admin_comment"] = "Must be a string"
        else:
            comment = clean_text(comment) or None
            if comment and len(comment) > MAX_COMMENT:
                errors["admin_comment"] = f"Must be at most {MAX_COMMENT} characters"
    if errors:
        raise ApiError(400, "Validation failed", details=errors, code="validation_error")
    return status, comment


def clean_filters(args, is_admin):
    """Validate list filters from the query string."""
    errors, filters = {}, {}
    status = args.get("status")
    if status:
        normalised = normalise_status(status)
        if normalised is None:
            errors["status"] = f"Must be one of: {', '.join(ALL_STATUSES)}"
        else:
            filters["status"] = normalised
    for field in ("from_date", "to_date"):
        if args.get(field):
            parsed = parse_date(args[field], field, errors)
            if parsed:
                filters[field] = parsed.isoformat()
    if "from_date" in filters and "to_date" in filters and filters["to_date"] < filters["from_date"]:
        errors["to_date"] = "to_date must not be before from_date"
    if is_admin:  # employees are always scoped to themselves; filter is ignored for them
        if args.get("employee_id"):
            if args["employee_id"].isdigit():
                filters["employee_id"] = int(args["employee_id"])
            else:
                errors["employee_id"] = "Must be a number"
        if args.get("q"):
            filters["q"] = clean_text(args["q"])[:100]
    if errors:
        raise ApiError(400, "Invalid filter", details=errors, code="validation_error")
    return filters


# ------------------------------------------------------------ employees ----
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ROLE_CHOICES = ("Employee", "Admin")
MIN_PASSWORD = 8
MAX_PASSWORD = 128


def clean_employee_payload(data):
    """Validate an admin 'create employee' payload."""
    require_json_object(data)
    unknown = [k for k in data if k not in ("full_name", "email", "password", "role")]
    if unknown:
        raise ApiError(400, "Unknown fields", details={k: "This field is not allowed" for k in unknown})
    errors, out = {}, {}

    name = data.get("full_name")
    if not isinstance(name, str) or not clean_text(name):
        errors["full_name"] = "This field is required"
    elif not 2 <= len(clean_text(name)) <= 120:
        errors["full_name"] = "Must be 2-120 characters"
    else:
        out["full_name"] = clean_text(name)

    email = data.get("email")
    if not isinstance(email, str) or not email.strip():
        errors["email"] = "This field is required"
    elif len(email.strip()) > 255 or not EMAIL_RE.match(email.strip()):
        errors["email"] = "Enter a valid email address"
    else:
        out["email"] = email.strip().lower()

    password = data.get("password")
    if not isinstance(password, str) or not password:
        errors["password"] = "This field is required"
    elif not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
        errors["password"] = f"Must be {MIN_PASSWORD}-{MAX_PASSWORD} characters"
    elif not (re.search(r"[A-Za-z]", password) and re.search(r"\d", password)):
        errors["password"] = "Must contain at least one letter and one number"
    else:
        out["password"] = password

    role = data.get("role", "Employee")
    if role not in ROLE_CHOICES:
        errors["role"] = "Must be 'Employee' or 'Admin'"
    else:
        out["role"] = role

    if errors:
        raise ApiError(400, "Validation failed", details=errors, code="validation_error")
    return out
