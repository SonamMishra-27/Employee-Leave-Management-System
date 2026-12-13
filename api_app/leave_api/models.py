"""SQLAlchemy models: Employee (1) ---- (many) LeaveRequest."""
from datetime import datetime, timezone

from flask import current_app, has_app_context
from sqlalchemy import CheckConstraint
from sqlalchemy.orm import validates
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db

ROLES = ("Admin", "Employee")
STATUSES = ("Pending", "Approved", "Rejected")


def _utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Employee(db.Model):
    __tablename__ = "employees"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), nullable=False, unique=True, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="Employee")
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=_utcnow)

    # one Employee -> many LeaveRequest (relationship configured in both directions)
    leave_requests = db.relationship(
        "LeaveRequest",
        back_populates="employee",
        cascade="all, delete-orphan",
        order_by="LeaveRequest.id",
    )

    __table_args__ = (
        CheckConstraint("role IN ('Admin', 'Employee')", name="role_valid"),
    )

    # -- helpers ------------------------------------------------------------
    @validates("email")
    def _normalise_email(self, _key, value):
        return (value or "").strip().lower()

    @validates("role")
    def _validate_role(self, _key, value):
        if value not in ROLES:
            raise ValueError(f"role must be one of {ROLES}")
        return value

    def set_password(self, plaintext):
        method = None
        if has_app_context():
            method = current_app.config.get("PASSWORD_HASH_METHOD")
        self.password_hash = (
            generate_password_hash(plaintext, method=method)
            if method else generate_password_hash(plaintext)
        )

    def check_password(self, plaintext):
        return check_password_hash(self.password_hash, plaintext)

    @property
    def is_admin(self):
        return self.role == "Admin"

    def to_dict(self):
        """Public representation. Never includes password_hash."""
        return {
            "id": self.id,
            "full_name": self.full_name,
            "email": self.email,
            "role": self.role,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    def __repr__(self):
        return f"<Employee {self.id} {self.role}>"


class LeaveRequest(db.Model):
    __tablename__ = "leave_requests"

    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(
        db.Integer, db.ForeignKey("employees.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    leave_type = db.Column(db.String(30), nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    reason = db.Column(db.String(500), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="Pending", index=True)
    admin_comment = db.Column(db.String(500), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=_utcnow)

    employee = db.relationship("Employee", back_populates="leave_requests")

    __table_args__ = (
        CheckConstraint(
            "status IN ('Pending', 'Approved', 'Rejected')", name="status_valid"
        ),
        CheckConstraint("end_date >= start_date", name="date_range_valid"),
    )

    @property
    def days(self):
        return (self.end_date - self.start_date).days + 1

    def to_dict(self, include_employee=True):
        data = {
            "id": self.id,
            "employee_id": self.employee_id,
            "leave_type": self.leave_type,
            "start_date": self.start_date.isoformat(),
            "end_date": self.end_date.isoformat(),
            "days": self.days,
            "reason": self.reason,
            "status": self.status,
            "admin_comment": self.admin_comment,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        if include_employee and self.employee is not None:
            data["employee_name"] = self.employee.full_name
            data["employee_email"] = self.employee.email
        return data

    def __repr__(self):
        return f"<LeaveRequest {self.id} {self.status}>"
