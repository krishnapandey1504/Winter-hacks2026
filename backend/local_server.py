"""Local API Gateway Proxy Adapter for BlanketRun (fallback when SAM CLI / Docker are unavailable).

IMPORTANT — NOT AWS SAM execution:
  This is a thin Python stdlib HTTP server that constructs API Gateway Proxy v1
  `event` dicts and invokes the EXACT same `router.lambda_handler(event, context)`
  referenced by `template.yaml`. Use `scripts/start_sam_local.ps1` to execute via
  real `sam local start-api` containers once AWS SAM CLI and Docker Desktop are available.
"""

from __future__ import annotations

import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import router
from core.db import init_database


class LocalLambdaContext:
    function_name = "blanketrun-local-lambda"
    memory_limit_in_mb = 256
    invoked_function_arn = "arn:aws:lambda:local:000000000000:function:blanketrun-local"
    aws_request_id = "local-dev-request"


def _dispatch(method: str, raw_path: str, query: str, headers: dict[str, str], body: str) -> dict[str, Any]:
    path = raw_path.rstrip("/") or "/"
    parsed_qs = {k: v[0] for k, v in parse_qs(query, keep_blank_values=False).items() if v}

    event = {
        "resource": path,
        "path": path,
        "httpMethod": method.upper(),
        "headers": headers,
        "queryStringParameters": parsed_qs or None,
        "pathParameters": None,
        "body": body if body else None,
        "isBase64Encoded": False,
    }
    return router.lambda_handler(event, LocalLambdaContext())


class ApiGatewayRequestHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: Any) -> None:
        sys.stdout.write(f"[BlanketRun API] {self.address_string()} - {fmt % args}\n")
        sys.stdout.flush()

    def _handle(self) -> None:
        parsed = urlparse(self.path)
        content_len = int(self.headers.get("Content-Length") or "0")
        body = self.rfile.read(content_len).decode("utf-8") if content_len > 0 else ""
        hdrs = {k: v for k, v in self.headers.items()}

        try:
            resp = _dispatch(self.command, parsed.path, parsed.query, hdrs, body)
        except Exception as exc:  # pragma: no cover - defensive runtime boundary
            sys.stderr.write(f"[BlanketRun API ERROR] {self.command} {parsed.path}: {exc}\n")
            resp = {
                "statusCode": 500,
                "headers": {"Content-Type": "application/json; charset=utf-8"},
                "body": '{"error":"Internal server error while executing Lambda handler.","error_code":"INTERNAL_ERROR"}',
            }

        status_code = int(resp.get("statusCode", 500))
        payload_bytes = (resp.get("body") or "").encode("utf-8")
        self.send_response(status_code)
        for k, v in (resp.get("headers") or {}).items():
            self.send_header(k, str(v))
        self.send_header("Content-Length", str(len(payload_bytes)))
        self.end_headers()
        if self.command != "HEAD" and status_code != 204:
            self.wfile.write(payload_bytes)

    do_GET = _handle
    do_POST = _handle
    do_PATCH = _handle
    do_PUT = _handle
    do_DELETE = _handle
    do_OPTIONS = _handle


def main() -> None:
    os.environ.setdefault("BLANKETRUN_RUNTIME", "local-lambda-adapter")
    os.environ.setdefault("CORS_ALLOW_ORIGIN", "*")
    host = os.environ.get("API_HOST", "127.0.0.1")
    port = int(os.environ.get("API_PORT", "3001"))

    db_path = init_database()
    server = ThreadingHTTPServer((host, port), ApiGatewayRequestHandler)
    print(f"BlanketRun Local API Gateway Proxy Adapter listening on http://{host}:{port}")
    print(f"Runtime: {os.environ['BLANKETRUN_RUNTIME']} (custom Python adapter invoking router.lambda_handler; NOT AWS SAM)")
    print(f"SQLite persistent DB: {db_path}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down BlanketRun API server.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
