"""Leave Management REST API - application factory."""
import logging
import time

from flask import Flask, g, jsonify, request
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.exceptions import HTTPException

from .config import get_config
from .extensions import cache, db, jwt, migrate
from .utils.errors import ApiError, error_response, _CODES
from .utils.logging_config import log_event, setup_logging


def create_app(config_object=None):
    app = Flask(__name__)
    app.config.from_object(config_object or get_config())

    setup_logging(app)
    logger = logging.getLogger("leave_api.app")

    db.init_app(app)
    migrate.init_app(app, db, render_as_batch=True)
    jwt.init_app(app)
    cache.init_app(app, config={
        "CACHE_TYPE": app.config["CACHE_TYPE"],
        "CACHE_DEFAULT_TIMEOUT": app.config["CACHE_DEFAULT_TIMEOUT"],
    })

    from . import models  # noqa: F401  (register tables with SQLAlchemy)
    from .routes import auth, employees, leaves
    app.register_blueprint(auth.bp)
    app.register_blueprint(leaves.bp)
    app.register_blueprint(employees.bp)

    _register_jwt_handlers()
    _register_error_handlers(app, logger)
    _register_request_hooks(app, logger)

    from .cli import register_cli
    register_cli(app)

    @app.get("/api/health")
    def health():
        return jsonify({"success": True, "data": {"status": "ok"}})

    # --- lifecycle log (no secrets) -----------------------------------------
    db_url = app.config["SQLALCHEMY_DATABASE_URI"]
    log_event(logger, logging.INFO, "api_startup",
              env=app.config.get("APP_ENV"), testing=app.config.get("TESTING"),
              database=db_url.split(":", 1)[0],
              cache=app.config["CACHE_TYPE"], cache_ttl_s=app.config["LEAVE_CACHE_TTL"],
              access_ttl_s=int(app.config["JWT_ACCESS_TOKEN_EXPIRES"].total_seconds()),
              log_to_file=app.config["LOG_TO_FILE"])
    if app.config.get("JWT_SECRET_IS_EPHEMERAL"):
        logger.warning("event=config_warning msg='JWT_SECRET_KEY not set: using a temporary "
                       "key; tokens are invalidated on restart. Set it in api_app/.env'")
    return app


def _register_jwt_handlers():
    @jwt.unauthorized_loader
    def _missing(_reason):
        return error_response(401, "Authentication required", code="missing_token")

    @jwt.invalid_token_loader
    def _invalid(_reason):
        return error_response(401, "Invalid authentication token", code="invalid_token")

    @jwt.expired_token_loader
    def _expired(_header, _payload):
        return error_response(401, "Token has expired; please log in again", code="token_expired")

    @jwt.revoked_token_loader
    def _revoked(_header, _payload):
        return error_response(401, "Token has been revoked", code="token_revoked")


def _register_error_handlers(app, logger):
    @app.errorhandler(ApiError)
    def _api_error(err):
        return error_response(err.status_code, err.message, err.details, err.code)

    @app.errorhandler(HTTPException)
    def _http_error(err):
        code = err.code or 500
        message = {404: "Resource not found", 405: "Method not allowed"}.get(
            code, err.description if code < 500 else "Unexpected server error")
        return error_response(code, message, code=_CODES.get(code, "error"))

    @app.errorhandler(SQLAlchemyError)
    def _db_error(err):
        db.session.rollback()
        logger.exception("event=database_error")
        return error_response(500, "Unexpected server error")

    @app.errorhandler(Exception)
    def _unexpected(err):
        db.session.rollback()
        logger.exception("event=unhandled_exception path=%s", request.path)
        return error_response(500, "Unexpected server error")


def _register_request_hooks(app, logger):
    @app.before_request
    def _start_timer():
        g.start = time.perf_counter()

    @app.after_request
    def _after(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        elapsed = (time.perf_counter() - g.get("start", time.perf_counter())) * 1000
        user = g.get("current_user")
        level = logging.INFO if response.status_code < 400 else logging.WARNING
        log_event(logging.getLogger("leave_api.http"), level, "http_request",
                  method=request.method, path=request.path, status=response.status_code,
                  actor_id=user.id if user else "-", ms=f"{elapsed:.1f}")
        return response
