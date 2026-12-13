"""Configuration for the Flask client application (UI + server-side session)."""
import os
import secrets
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent  # .../client_app
load_dotenv(BASE_DIR / ".env")


def _bool(name, default=False):
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def _int(name, default):
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return int(default)


def _secret(name):
    value = os.getenv(name)
    if value:
        return value, False
    if os.getenv("APP_ENV", "development").lower() == "production":
        raise RuntimeError(f"{name} must be set in production")
    return secrets.token_urlsafe(48), True


_SECRET, _EPHEMERAL = _secret("SECRET_KEY")


class Config:
    APP_ENV = os.getenv("APP_ENV", "development").lower()
    TESTING = False
    SECRET_KEY = _SECRET
    SECRET_IS_EPHEMERAL = _EPHEMERAL

    API_BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:5001")
    API_TIMEOUT = _int("API_TIMEOUT", 10)
    API_TRANSPORT = None  # tests inject a callable that talks to the API test client

    # --- server-side session (data stays on the server; browser only gets an id) ---
    SESSION_TYPE = "cachelib"
    SESSION_FILE_DIR = os.getenv("SESSION_FILE_DIR", str(BASE_DIR / "flask_session"))
    SESSION_PERMANENT = True
    PERMANENT_SESSION_LIFETIME = timedelta(minutes=_int("SESSION_MINUTES", 30))
    SESSION_COOKIE_NAME = "leave_session"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _bool("SESSION_COOKIE_SECURE", False)  # True behind HTTPS

    # --- CSRF -------------------------------------------------------------
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = None  # token valid for the session lifetime

    # --- Logging ----------------------------------------------------------
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
    LOG_DIR = os.getenv("LOG_DIR", str(BASE_DIR / "logs"))
    LOG_TO_FILE = _bool("LOG_TO_FILE", True)
    LOG_MAX_BYTES = _int("LOG_MAX_BYTES", 1_000_000)
    LOG_BACKUP_COUNT = _int("LOG_BACKUP_COUNT", 5)
    LOG_PROPAGATE = False


class DevelopmentConfig(Config):
    pass


class ProductionConfig(Config):
    SESSION_COOKIE_SECURE = True


class TestingConfig(Config):
    TESTING = True
    SECRET_KEY = "test-only-client-secret-key-0123456789abcdef"
    SECRET_IS_EPHEMERAL = False
    WTF_CSRF_ENABLED = False
    LOG_TO_FILE = False
    LOG_PROPAGATE = True


def get_config():
    return ProductionConfig if Config.APP_ENV == "production" else DevelopmentConfig
