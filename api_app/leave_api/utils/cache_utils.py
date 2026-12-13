"""Scoped caching helpers.

Design
------
* Cached: the leave list and dashboard summary (read-heavy, safe to be a few
  seconds stale).  NOT cached: login responses, tokens, anything auth-related.
* TTL: ``LEAVE_CACHE_TTL`` (default 30 s).
* Key scoping: every key contains the viewer scope - ``admin`` or ``emp<ID>`` -
  plus a hash of the normalised query filters, so one employee can never be
  served another employee's private data.
* Invalidation: keys also embed a *version token*.  Any mutation (create /
  update / delete / decision) replaces the token, so all older keys become
  unreachable instantly and fresh data is read from the DB (stale entries
  simply expire after the TTL).  The token is a random value (not a counter)
  so an evicted token can never collide with old keys.
* Production alternative: use ``CACHE_TYPE=RedisCache`` so all workers share
  the cache and the version token.
"""
import hashlib
import json
import logging
import uuid

from flask import current_app

from ..extensions import cache
from .logging_config import log_event

logger = logging.getLogger("leave_api.cache")
_VERSION_KEY = "leaves:version"


def _version():
    token = cache.get(_VERSION_KEY)
    if token is None:
        token = uuid.uuid4().hex[:12]
        cache.set(_VERSION_KEY, token, timeout=0)  # 0 = no expiry
    return token


def scope_for(user):
    return "admin" if user.is_admin else f"emp{user.id}"


def make_key(kind, user, filters=None):
    digest = hashlib.sha1(
        json.dumps(filters or {}, sort_keys=True, default=str).encode()
    ).hexdigest()[:16]
    return f"leaves:{_version()}:{scope_for(user)}:{kind}:{digest}"


def cached_read(kind, user, filters, loader):
    """Return ``(payload, 'HIT'|'MISS')`` using a scoped key."""
    key = make_key(kind, user, filters)
    payload = cache.get(key)
    if payload is not None:
        log_event(logger, logging.INFO, "cache_hit", kind=kind, scope=scope_for(user))
        return payload, "HIT"
    payload = loader()
    cache.set(key, payload, timeout=current_app.config["LEAVE_CACHE_TTL"])
    log_event(logger, logging.INFO, "cache_miss", kind=kind, scope=scope_for(user))
    return payload, "MISS"


def invalidate_leave_cache(reason):
    cache.set(_VERSION_KEY, uuid.uuid4().hex[:12], timeout=0)
    log_event(logger, logging.INFO, "cache_invalidated", reason=reason)
