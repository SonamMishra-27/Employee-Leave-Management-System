"""Configuration for the Leave Management REST API.

All secrets come from environment variables (or a local, git-ignored ``.env``
file).  In development a random, process-local key is generated when a secret
is missing (tokens then stop working after a restart).  In production a missing
secret is a hard error.
"""
import os
import secrets
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent  # .../api_app
load_dotenv(BASE_DIR / ".env")


def _int(name, default):
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return int(default)


def _bool(name, default=False):
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def _secret(name):
    """Return (value, is_ephemeral). Production requires an explicit secret."""
    value = os.getenv(name)
    if value:
        return value, False
    if os.getenv("APP_ENV", "development").lower() == "production":
        raise RuntimeError(f"{name} must be set in production")
    return secrets.token_urlsafe(48), True


_JWT_SECRET, _JWT_EPHEMERAL = _secret("JWT_SECRET_KEY")


class Config:
    APP_ENV = os.getenv("APP_ENV", "development").lower()
    TESTING = False
    JSON_SORT_KEYS = False

    # --- Database --------------------------------------------------------
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL", f"sqlite:///{(BASE_DIR / 'instance' / 'leave_dev.db').as_posix()}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # --- Auth / JWT ------------------------------------------------------
    JWT_SECRET_KEY = _JWT_SECRET
    JWT_SECRET_IS_EPHEMERAL = _JWT_EPHEMERAL
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=_int("JWT_EXPIRES_MINUTES", 30))
    JWT_TOKEN_LOCATION = ["headers"]
    PASSWORD_HASH_METHOD = None  # None -> Werkzeug default (scrypt)

    # --- Caching ---------------------------------------------------------
    CACHE_TYPE = os.getenv("CACHE_TYPE", "SimpleCache")
    CACHE_DEFAULT_TIMEOUT = _int("LEAVE_CACHE_TTL", 30)
    LEAVE_CACHE_TTL = _int("LEAVE_CACHE_TTL", 30)  # seconds

    # --- Logging ---------------------------------------------------------
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
    LOG_DIR = os.getenv("LOG_DIR", str(BASE_DIR / "logs"))
    LOG_TO_FILE = _bool("LOG_TO_FILE", True)
    LOG_MAX_BYTES = _int("LOG_MAX_BYTES", 1_000_000)
    LOG_BACKUP_COUNT = _int("LOG_BACKUP_COUNT", 5)
    LOG_PROPAGATE = False


class DevelopmentConfig(Config):
    pass


class ProductionConfig(Config):
    pass


class TestingConfig(Config):
    """Isolated configuration for pytest: in-memory DB, no files, short TTL."""
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    JWT_SECRET_KEY = "test-only-jwt-secret-key-not-for-real-use-0123456789"
    JWT_SECRET_IS_EPHEMERAL = False
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=5)
    PASSWORD_HASH_METHOD = "pbkdf2:sha256:1000"  # fast hashing for tests only
    CACHE_TYPE = "SimpleCache"
    CACHE_DEFAULT_TIMEOUT = 30
    LEAVE_CACHE_TTL = 30
    LOG_TO_FILE = False
    LOG_PROPAGATE = True  # lets pytest's caplog see the records


def get_config():
    return ProductionConfig if Config.APP_ENV == "production" else DevelopmentConfig
