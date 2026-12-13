"""Leave Management client - Flask UI application factory."""
import logging
from pathlib import Path

from flask import Flask, jsonify, render_template, request
from flask_wtf.csrf import CSRFError

from .auth import current_user
from .config import get_config
from .extensions import csrf, server_session
from .logging_config import log_event, setup_logging


def create_app(config_object=None):
    app = Flask(__name__)
    app.config.from_object(config_object or get_config())

    setup_logging(app)
    logger = logging.getLogger("leave_client.app")

    # server-side session storage (file system cache; swap for Redis in production)
    from cachelib.file import FileSystemCache
    session_dir = Path(app.config["SESSION_FILE_DIR"])
    session_dir.mkdir(parents=True, exist_ok=True)
    app.config["SESSION_CACHELIB"] = FileSystemCache(str(session_dir), threshold=500, mode=0o600)
    server_session.init_app(app)
    csrf.init_app(app)

    from .views import bp as pages_bp
    from .ajax import bp as ajax_bp
    app.register_blueprint(pages_bp)
    app.register_blueprint(ajax_bp)

    @app.context_processor
    def inject_user():
        return {"current_user": current_user()}

    @app.after_request
    def security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
            "frame-ancestors 'none'; form-action 'self'; base-uri 'self'")
        if not request.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store"  # no stale pages after logout
        return response

    @app.errorhandler(CSRFError)
    def csrf_error(err):
        logger.warning("event=csrf_rejected path=%s reason=%s", request.path, err.description)
        return jsonify({"success": False, "error": {
            "code": "csrf_failed",
            "message": "Security token missing or expired. Please refresh the page."}}), 400

    @app.errorhandler(404)
    def not_found(_err):
        if request.path.startswith("/ajax/"):
            return jsonify({"success": False, "error": {"code": "not_found", "message": "Not found"}}), 404
        return render_template("error.html", code=404, message="Page not found."), 404

    @app.errorhandler(Exception)
    def unexpected(err):
        from werkzeug.exceptions import HTTPException
        if isinstance(err, HTTPException):
            return err
        logger.exception("event=unhandled_exception path=%s", request.path)
        if request.path.startswith("/ajax/") or request.is_json:
            return jsonify({"success": False, "error": {
                "code": "server_error", "message": "Unexpected server error"}}), 500
        return render_template("error.html", code=500, message="Something went wrong."), 500

    log_event(logger, logging.INFO, "client_startup", env=app.config.get("APP_ENV"),
              testing=app.config.get("TESTING"), api_base_url=app.config["API_BASE_URL"],
              session_ttl_min=int(app.config["PERMANENT_SESSION_LIFETIME"].total_seconds() // 60),
              secure_cookies=app.config["SESSION_COOKIE_SECURE"],
              csrf=app.config["WTF_CSRF_ENABLED"], log_to_file=app.config["LOG_TO_FILE"])
    if app.config.get("SECRET_IS_EPHEMERAL"):
        logger.warning("event=config_warning msg='SECRET_KEY not set: using a temporary key; "
                       "sessions reset on restart. Set it in client_app/.env'")
    return app
