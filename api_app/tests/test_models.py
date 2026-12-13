"""Database design: relationship, constraints, hashing."""
from datetime import date

import pytest
from sqlalchemy.exc import IntegrityError

from leave_api.extensions import db
from leave_api.models import Employee, LeaveRequest


def test_one_to_many_relationship_both_directions(employee_user, make_leave):
    first = make_leave(employee_user)
    second = make_leave(employee_user, reason="Second request")
    assert [lr.id for lr in employee_user.leave_requests] == [first.id, second.id]
    assert first.employee is employee_user


def test_password_is_hashed_not_plaintext(employee_user):
    assert employee_user.password_hash != "Test-Passw0rd!"
    assert "Test-Passw0rd!" not in employee_user.password_hash
    assert employee_user.check_password("Test-Passw0rd!")
    assert not employee_user.check_password("wrong")


def test_email_must_be_unique(employee_user):
    duplicate = Employee(full_name="Dup", email="EMPLOYEE@example.com", role="Employee")
    duplicate.set_password("x" * 10)
    db.session.add(duplicate)
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_role_must_be_admin_or_employee(app):
    with pytest.raises(ValueError):
        Employee(full_name="Bad", email="bad@example.com", role="Manager")


def test_db_rejects_end_date_before_start_date(employee_user):
    db.session.add(LeaveRequest(
        employee_id=employee_user.id, leave_type="Casual", reason="Bad dates",
        start_date=date(2026, 12, 20), end_date=date(2026, 12, 18)))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_db_rejects_invalid_status_and_orphan_employee(employee_user):
    db.session.add(LeaveRequest(
        employee_id=employee_user.id, leave_type="Casual", reason="x y z",
        start_date=date(2026, 12, 18), end_date=date(2026, 12, 19), status="Maybe"))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()
    db.session.add(LeaveRequest(
        employee_id=9999, leave_type="Casual", reason="x y z",
        start_date=date(2026, 12, 18), end_date=date(2026, 12, 19)))
    with pytest.raises(IntegrityError):  # foreign key is enforced
        db.session.commit()
    db.session.rollback()
