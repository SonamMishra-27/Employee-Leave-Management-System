"""Flask CLI helpers:  flask --app run init-db | create-admin | seed-demo"""
from datetime import date, timedelta

import click

from .extensions import db
from .models import Employee, LeaveRequest

MIN_PASSWORD = 8


def _check_password(password):
    if len(password) < MIN_PASSWORD:
        raise click.ClickException(f"Password must be at least {MIN_PASSWORD} characters")


def register_cli(app):
    @app.cli.command("init-db")
    def init_db():
        """Create all tables (quick alternative to `flask db upgrade`)."""
        db.create_all()
        click.echo("Database tables created: employees, leave_requests")

    @app.cli.command("create-admin")
    @click.option("--email", prompt=True, help="Admin e-mail address")
    @click.option("--name", "full_name", default="System Administrator", show_default=True)
    @click.option("--password", envvar="ADMIN_PASSWORD", default=None,
                  help="Omit to be prompted (recommended); or set ADMIN_PASSWORD")
    def create_admin(email, full_name, password):
        """Create the Admin account used for evaluation (no credentials in source)."""
        if not password:
            password = click.prompt("Password", hide_input=True, confirmation_prompt=True)
        _check_password(password)
        email = email.strip().lower()
        if Employee.query.filter_by(email=email).first():
            raise click.ClickException("An account with that e-mail already exists")
        admin = Employee(full_name=full_name, email=email, role="Admin")
        admin.set_password(password)
        db.session.add(admin)
        db.session.commit()
        click.echo(f"Admin created: {email}")

    @app.cli.command("seed-demo")
    @click.option("--password", default=None,
                  help="Shared password for the demo accounts (prompted if omitted)")
    def seed_demo(password):
        """Create demo Admin + Employees + sample leave requests (local use only)."""
        if not password:
            password = click.prompt("Demo password", hide_input=True, confirmation_prompt=True)
        _check_password(password)
        people = [
            ("Demo Admin", "admin@example.com", "Admin"),
            ("Alice Employee", "alice@example.com", "Employee"),
            ("Bob Employee", "bob@example.com", "Employee"),
            ("Carol Employee", "carol@example.com", "Employee"),
        ]
        created = {}
        for name, email, role in people:
            user = Employee.query.filter_by(email=email).first()
            if user is None:
                user = Employee(full_name=name, email=email, role=role)
                user.set_password(password)
                db.session.add(user)
                click.echo(f"  + {role}: {email}")
            created[email] = user
        db.session.flush()

        if LeaveRequest.query.count() == 0:
            today = date.today()
            samples = [
                ("alice@example.com", "Annual", 10, 14, "Family vacation", "Pending", None),
                ("alice@example.com", "Sick", -12, -11, "Fever and rest", "Approved", "Get well soon"),
                ("bob@example.com", "Casual", 5, 5, "Personal errand", "Pending", None),
                ("bob@example.com", "Unpaid", 30, 40, "Extended travel", "Rejected", "Peak season, please reschedule"),
                ("carol@example.com", "Sick", 2, 3, "Medical appointment", "Pending", None),
            ]
            for email, kind, s, e, reason, status, comment in samples:
                db.session.add(LeaveRequest(
                    employee_id=created[email].id, leave_type=kind,
                    start_date=today + timedelta(days=s), end_date=today + timedelta(days=e),
                    reason=reason, status=status, admin_comment=comment))
        db.session.commit()
        click.echo("Demo data ready.")
