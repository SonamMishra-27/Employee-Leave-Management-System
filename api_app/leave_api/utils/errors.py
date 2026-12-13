"""Consistent JSON success/error envelopes and the ApiError exception.

Success: {"success": true, "data": ..., "message": "..."}
Error:   {"success": false, "error": {"code": "...", "message": "...", "details": {...}}}
"""
from flask import jsonify

_CODES = {
    400: "bad_request", 401: "unauthorized", 403: "forbidden", 404: "not_found",
    405: "method_not_allowed", 409: "conflict", 415: "unsupported_media_type",
    500: "server_error",
}


class ApiError(Exception):
    def __init__(self, status_code, message, details=None, code=None):
        super().__init__(message)
        self.status_code = status_code
        self.message = message
        self.details = details
        self.code = code or _CODES.get(status_code, "error")


def error_response(status_code, message, details=None, code=None):
    body = {
        "success": False,
        "error": {"code": code or _CODES.get(status_code, "error"), "message": message},
    }
    if details:
        body["error"]["details"] = details
    return jsonify(body), status_code


def ok(data=None, message=None, status=200, **extra):
    body = {"success": True}
    if data is not None:
        body["data"] = data
    if message:
        body["message"] = message
    body.update(extra)
    return jsonify(body), status
