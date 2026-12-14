"""Request pipeline: request IDs, rate limiting, timeouts, access logs,
security headers, and a last-resort catch for unexpected errors."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response

from .errors import error_response

logger = logging.getLogger("pledge")

_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
}

# The web client uses only its own files plus one web font.
APP_CSP = (
    "default-src 'self'; "
    "style-src 'self' https://fonts.googleapis.com; "
    "font-src https://fonts.gstatic.com; "
    "img-src 'self' data:; "
    "connect-src 'self'; "
    "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
)


def _rate_limit_key(request: Request) -> tuple[str, str]:
    """Pick the limiter and the bucket for this request."""
    client = request.client.host if request.client else "unknown"
    if request.method == "POST" and request.url.path == "/v1/users":
        return "register", f"ip:{client}"
    api_key = request.headers.get("x-api-key")
    if api_key:
        return "api", "key:" + hashlib.sha256(api_key.encode()).hexdigest()[:24]
    return "api", f"ip:{client}"


def install_middleware(app: FastAPI) -> None:
    """Attach the request pipeline to ``app``."""

    @app.middleware("http")
    async def pipeline(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        incoming = request.headers.get("x-request-id", "")
        request_id = incoming if _REQUEST_ID.match(incoming) else uuid.uuid4().hex
        request.state.request_id = request_id
        settings = request.app.state.settings
        path = request.url.path
        started = time.perf_counter()

        response: Response
        limited = False
        if path.startswith("/v1/") and path != "/v1/health":
            name, key = _rate_limit_key(request)
            allowed, retry_after = request.app.state.limiters[name].hit(key)
            if not allowed:
                limited = True
                response = error_response(
                    request,
                    429,
                    "rate_limited",
                    "Too many requests. Slow down and retry later.",
                    headers={"Retry-After": str(max(1, round(retry_after)))},
                )

        if not limited:
            try:
                response = await asyncio.wait_for(
                    call_next(request), timeout=settings.request_timeout_seconds
                )
            except TimeoutError:
                logger.warning(
                    "request timed out",
                    extra={"fields": {"request_id": request_id, "path": path}},
                )
                response = error_response(
                    request, 504, "timeout", "The request took too long and was stopped."
                )
            except Exception:
                logger.exception(
                    "unhandled error", extra={"fields": {"request_id": request_id, "path": path}}
                )
                response = error_response(
                    request, 500, "internal_error", "Something went wrong on our side."
                )

        response.headers["X-Request-ID"] = request_id
        for header, value in SECURITY_HEADERS.items():
            response.headers.setdefault(header, value)
        if path == "/" or path.startswith("/static/"):
            response.headers["Content-Security-Policy"] = APP_CSP

        logger.info(
            "request",
            extra={
                "fields": {
                    "request_id": request_id,
                    "method": request.method,
                    "path": path,
                    "status": response.status_code,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                    "user_id": getattr(request.state, "user_id", None),
                }
            },
        )
        return response
