"""Structured, secret-free logging with rotation.

* ``log_event`` writes ``event=<name> key=value ...`` lines (easy to grep/audit).
* ``RedactingFilter`` masks JWTs / Bearer tokens that might slip into a message.
* Sensitive keys (password, token, secret ...) are dropped by ``log_event``.
"""
import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

SENSITIVE_KEYS = ("password", "passwd", "hash", "token", "secret", "authorization",
                  "cookie", "jwt")
_JWT_RE = re.compile(r"eyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]*")
_BEARER_RE = re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/=-]+")

FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"


def redact(text):
    text = _JWT_RE.sub("[REDACTED_JWT]", text)
    return _BEARER_RE.sub("Bearer [REDACTED]", text)


class RedactingFilter(logging.Filter):
    def filter(self, record):
        try:
            record.msg = redact(record.getMessage())
            record.args = ()
        except Exception:  # never let logging break the app
            pass
        return True


def log_event(logger, level, event, **fields):
    """Log ``event=name k=v`` with sensitive keys removed."""
    parts = [f"event={event}"]
    for key, value in fields.items():
        if any(s in key.lower() for s in SENSITIVE_KEYS):
            continue
        parts.append(f"{key}={value}")
    logger.log(level, " ".join(parts))


def mask_email(email):
    """a***@example.com - enough to correlate, not enough to expose the account."""
    email = (email or "").strip()
    if "@" not in email:
        return "invalid"
    local, domain = email.rsplit("@", 1)
    return f"{local[:1]}***@{domain}"


def setup_logging(app, name="leave_client", filename="client.log"):
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, app.config.get("LOG_LEVEL", "INFO"), logging.INFO))
    logger.propagate = app.config.get("LOG_PROPAGATE", False)
    for handler in list(logger.handlers):  # avoid duplicates when the factory runs twice
        logger.removeHandler(handler)
        handler.close()

    formatter = logging.Formatter(FORMAT)
    console = logging.StreamHandler()
    console.setFormatter(formatter)
    console.addFilter(RedactingFilter())
    logger.addHandler(console)

    if app.config.get("LOG_TO_FILE"):
        log_dir = Path(app.config["LOG_DIR"])
        log_dir.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            log_dir / filename,
            maxBytes=app.config.get("LOG_MAX_BYTES", 1_000_000),
            backupCount=app.config.get("LOG_BACKUP_COUNT", 5),
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        file_handler.addFilter(RedactingFilter())
        logger.addHandler(file_handler)
    return logger
