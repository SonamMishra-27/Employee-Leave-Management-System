"""Server-side HTTP gateway to the REST API.

The browser never talks to the API. Client routes call this gateway, which
attaches the access token held in the *server-side* session.
Tests inject ``API_TRANSPORT`` so the real API app is exercised in-process.
"""
import logging
from dataclasses import dataclass, field

import requests
from flask import current_app

logger = logging.getLogger("leave_client.gateway")


@dataclass
class ApiResponse:
    status: int
    json: dict = field(default_factory=dict)
    cache: str = None  # value of the API's X-Cache header (HIT / MISS)


def _http_transport(method, path, token=None, json=None, params=None):
    url = current_app.config["API_BASE_URL"].rstrip("/") + path
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    response = requests.request(method, url, headers=headers, json=json, params=params,
                                timeout=current_app.config["API_TIMEOUT"])
    try:
        payload = response.json()
    except ValueError:
        payload = None
    return ApiResponse(response.status_code, payload, response.headers.get("X-Cache"))


def call_api(method, path, token=None, json=None, params=None):
    """Call the API; never raises. Network problems become a 503 envelope."""
    transport = current_app.config.get("API_TRANSPORT") or _http_transport
    try:
        result = transport(method, path, token=token, json=json, params=params)
    except Exception as exc:  # connection refused, timeout, ...
        logger.error("event=api_unreachable method=%s path=%s error=%s",
                     method, path, type(exc).__name__)
        return ApiResponse(503, _error("service_unavailable",
                                       "The leave service is temporarily unavailable. Please try again."))
    if not isinstance(result.json, dict):
        logger.error("event=api_bad_response method=%s path=%s status=%s",
                     method, path, result.status)
        return ApiResponse(502 if result.status < 500 else result.status,
                           _error("bad_gateway", "Unexpected response from the leave service."))
    return result


def _error(code, message):
    return {"success": False, "error": {"code": code, "message": message}}
