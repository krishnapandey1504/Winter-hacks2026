"""Unified AWS Lambda API Gateway router for BlanketRun.

Both `sam local start-api` (via `template.yaml`) and the local proxy adapter
(`backend/local_server.py`) invoke `router.lambda_handler(event, context)`.

Why a single Lambda router for local SQLite execution?
  When `sam local start-api --warm-containers EAGER` runs multiple separate
  AWS::Serverless::Function resources, Docker launches isolated containers with
  separate `/tmp` filesystems. Routing all 23 API Gateway events through one
  Lambda function guarantees every endpoint reads and writes the exact same
  SQLite database file while preserving modular domain handler files under
  `backend/handlers/`.
"""

from __future__ import annotations

import re
from typing import Any, Callable

from core.http import error, handle_options
from handlers import distributions, donations, inventory, shelters, system, volunteers

HandlerFn = Callable[[dict[str, Any], Any], dict[str, Any]]

ROUTE_TABLE: list[tuple[re.Pattern[str], HandlerFn, list[str]]] = [
    (re.compile(r"^/api/health$"), system.lambda_handler, []),
    (re.compile(r"^/api/stats$"), system.lambda_handler, []),
    (re.compile(r"^/api/audit$"), system.lambda_handler, []),
    (re.compile(r"^/api/item-types$"), system.lambda_handler, []),
    (re.compile(r"^/api/admin/reset-demo$"), system.lambda_handler, []),
    (re.compile(r"^/api/donations$"), donations.lambda_handler, []),
    (re.compile(r"^/api/donations/([^/]+)$"), donations.lambda_handler, ["id"]),
    (re.compile(r"^/api/volunteers$"), volunteers.lambda_handler, []),
    (re.compile(r"^/api/tasks$"), volunteers.lambda_handler, []),
    (re.compile(r"^/api/tasks/([^/]+)$"), volunteers.lambda_handler, ["id"]),
    (re.compile(r"^/api/tasks/([^/]+)/claim$"), volunteers.lambda_handler, ["id"]),
    (re.compile(r"^/api/tasks/([^/]+)/status$"), volunteers.lambda_handler, ["id"]),
    (re.compile(r"^/api/shelters$"), shelters.lambda_handler, []),
    (re.compile(r"^/api/shelters/([^/]+)/requests$"), shelters.lambda_handler, ["id"]),
    (re.compile(r"^/api/requests$"), shelters.lambda_handler, []),
    (re.compile(r"^/api/requests/([^/]+)$"), shelters.lambda_handler, ["id"]),
    (re.compile(r"^/api/inventory$"), inventory.lambda_handler, []),
    (re.compile(r"^/api/inventory/movements$"), inventory.lambda_handler, []),
    (re.compile(r"^/api/distributions$"), distributions.lambda_handler, []),
    (re.compile(r"^/api/distributions/([^/]+)/status$"), distributions.lambda_handler, ["id"]),
    (re.compile(r"^/api/allocations/runs$"), distributions.lambda_handler, []),
    (re.compile(r"^/api/allocations/preview$"), distributions.lambda_handler, []),
    (re.compile(r"^/api/allocations/run$"), distributions.lambda_handler, []),
]


def lambda_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    """API Gateway Proxy Integration v1 entrypoint."""
    method = (event.get("httpMethod") or "GET").upper()
    raw_path = event.get("path") or "/"
    path = raw_path.rstrip("/") or "/"

    if method == "OPTIONS":
        return handle_options()

    for pattern, handler, param_names in ROUTE_TABLE:
        match = pattern.match(path)
        if match:
            merged_params = dict(event.get("pathParameters") or {})
            for name, value in zip(param_names, match.groups()):
                merged_params.setdefault(name, value)
            routed_event = dict(event)
            routed_event["path"] = path
            routed_event["httpMethod"] = method
            routed_event["pathParameters"] = merged_params or None
            return handler(routed_event, context)

    return error(404, f"Route not found: {method} {path}", code="ROUTE_NOT_FOUND")
