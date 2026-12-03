"""JSON API v2 consumed by the web client."""

from __future__ import annotations

import functools
import json
from collections.abc import Callable
from decimal import Decimal
from typing import Any

from flask import Blueprint, g, jsonify, request

bp = Blueprint("api_v2", __name__, url_prefix="/api/v2")


class ApiError(Exception):
    def __init__(
        self,
        message: str,
        status: int = 400,
        code: str = "invalid_request",
        field: str | None = None,
    ):
        super().__init__(message)
        self.message, self.status, self.code, self.field = message, status, code, field


@bp.errorhandler(ApiError)
def _api_error(exc: ApiError):
    payload = {"error": exc.message, "code": exc.code}
    if exc.field:
        payload["field"] = exc.field
    return jsonify(payload), exc.status


def error(message: str, status: int = 400, code: str = "invalid_request", field: str | None = None):
    payload = {"error": message, "code": code}
    if field:
        payload["field"] = field
    return jsonify(payload), status


def json_body() -> dict[str, Any]:
    """Parse JSON with Decimal floats so share quantities never pass through binary floats."""
    raw = request.get_data(cache=True)
    if not raw:
        return {}
    try:
        body = json.loads(raw, parse_float=Decimal)
    except ValueError as exc:
        raise ApiError("Request body must be valid JSON.") from exc
    if not isinstance(body, dict):
        raise ApiError("Request body must be a JSON object.")
    return body


def login_required(view: Callable[..., Any]) -> Callable[..., Any]:
    @functools.wraps(view)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        if g.user is None:
            return error("Sign in to continue.", 401, "unauthenticated")
        return view(*args, **kwargs)

    return wrapped


def enforce_rate_limit(scope: str, user_limit: int, ip_limit: int) -> Any | None:
    """Apply per-user and per-IP one-minute fixed-window limits to an API route."""
    from datetime import timedelta

    from .. import auth
    from ..rate_limit import consume_fixed_window, rate_limit_response

    window = timedelta(minutes=1)
    ip = auth.client_ip()
    checks = [(f"{scope}:ip:{ip}", ip_limit)]
    if getattr(g, "user", None) is not None:
        checks.insert(0, (f"{scope}:user:{g.user.id}", user_limit))
    for key, limit in checks:
        retry = consume_fixed_window(key, limit, window)
        if retry:
            return rate_limit_response(retry)
    return None


def int_field(
    body: dict[str, Any], name: str, *, required: bool = True, code: str = "invalid_field"
) -> int | None:
    value = body.get(name)
    if value is None:
        if required:
            raise ApiError(f"{name} is required.", code=code, field=name)
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise ApiError(f"{name} must be an integer number of cents.", code=code, field=name)
    return value


from . import account, auth_routes, trading  # noqa: E402,F401
