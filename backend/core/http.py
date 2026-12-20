"""API Gateway Proxy Integration v1 response & request utilities."""

from __future__ import annotations

import json
import os
from typing import Any


def get_cors_origin() -> str:
    return os.environ.get("CORS_ALLOW_ORIGIN", "*") or "*"


def build_response(status_code: int, payload: Any) -> dict[str, Any]:
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json; charset=utf-8",
            "Access-Control-Allow-Origin": get_cors_origin(),
            "Access-Control-Allow-Headers": "Content-Type,Authorization,X-Actor-Name",
            "Access-Control-Allow-Methods": "GET,POST,PATCH,PUT,DELETE,OPTIONS",
            "X-BlanketRun-Runtime": os.environ.get("BLANKETRUN_RUNTIME", "local-lambda-adapter"),
        },
        "body": json.dumps(payload),
    }


def ok(data: Any, status_code: int = 200) -> dict[str, Any]:
    return build_response(status_code, data)


def error(
    status_code: int,
    message: str,
    code: str = "REQUEST_ERROR",
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {"error": message, "error_code": code}
    if details:
        body["details"] = details
    return build_response(status_code, body)


def parse_json_body(event: dict[str, Any]) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    raw = event.get("body")
    if raw is None or raw == "":
        return {}, None
    if isinstance(raw, dict):
        return raw, None
    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return None, error(400, "Invalid JSON request body.", code="INVALID_JSON")
    if not isinstance(parsed, dict):
        return None, error(400, "JSON request body must be an object.", code="INVALID_JSON_OBJECT")
    return parsed, None


def get_query_params(event: dict[str, Any]) -> dict[str, str]:
    qp = event.get("queryStringParameters") or {}
    return {str(k): str(v) for k, v in qp.items() if v is not None}


def get_path_param(event: dict[str, Any], name: str) -> str | None:
    pp = event.get("pathParameters") or {}
    val = pp.get(name)
    return str(val) if val is not None else None


def get_actor(event: dict[str, Any], fallback: str = "Coordinator") -> str:
    headers = event.get("headers") or {}
    for k, v in headers.items():
        if k.lower() == "x-actor-name" and str(v).strip():
            return str(v).strip()[:80]
    return fallback


def handle_options() -> dict[str, Any]:
    return build_response(204, {})
