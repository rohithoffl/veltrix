"""Logging, request IDs, security headers and error responses."""
import json
import logging
import sys
import time
import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from .config import settings
from .services.monitoring import flush_in_background, usage


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        for key in ("request_id", "method", "path", "status", "ms", "user_id", "tenant_id"):
            if hasattr(record, key):
                data[key] = getattr(record, key)
        if record.exc_info:
            data["exc"] = self.formatException(record.exc_info)
        return json.dumps(data, default=str)


def setup_logging() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter() if settings.log_json else logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(logging.INFO)
    logging.getLogger("uvicorn.access").disabled = True  # replaced by our request log


access_log = logging.getLogger("veltrix.request")
error_log = logging.getLogger("veltrix.error")


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        request.state.request_id = request_id
        start = time.perf_counter()
        response = await call_next(request)
        ms = round((time.perf_counter() - start) * 1000, 1)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Cache-Control"] = response.headers.get("Cache-Control", "no-store")
        response.headers["Permissions-Policy"] = "geolocation=(self), camera=(self), microphone=(), payment=(self)"
        response.headers["Cross-Origin-Resource-Policy"] = "cross-origin"
        if response.headers.get("content-type", "").startswith("application/json"):
            response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        if settings.is_production:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        if request.url.path not in ("/health", "/ready"):
            usage.record(getattr(request.state, "tenant_id", None), response.status_code, ms)
            if usage.due():
                flush_in_background()
        if request.url.path not in ("/health",):
            access_log.info(
                "%s %s %s %sms", request.method, request.url.path, response.status_code, ms,
                extra={
                    "request_id": request_id, "method": request.method, "path": request.url.path,
                    "status": response.status_code, "ms": ms,
                    "user_id": getattr(request.state, "user_id", None),
                    "tenant_id": getattr(request.state, "tenant_id", None),
                },
            )
        return response


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        problems = []
        for err in exc.errors():
            field = ".".join(str(p) for p in err.get("loc", []) if p not in ("body", "query", "path"))
            msg = err.get("msg", "Invalid value").removeprefix("Value error, ")
            problems.append(f"{field}: {msg}" if field else msg)
        return JSONResponse(status_code=422, content={"detail": "; ".join(problems) or "Invalid request"})

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        if isinstance(exc, HTTPException):  # pragma: no cover - FastAPI handles these first
            raise exc
        request_id = getattr(request.state, "request_id", "-")
        error_log.exception("unhandled error", extra={"request_id": request_id, "path": request.url.path})
        response = JSONResponse(
            status_code=500,
            content={"detail": f"Something went wrong on our side. Reference: {request_id}"},
        )
        # Starlette sends 500s from outside the CORS middleware. Without this header the browser
        # reports a misleading "CORS error" instead of the real failure.
        origin = request.headers.get("origin")
        if origin and origin.rstrip("/") in settings.frontend_origins:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Vary"] = "Origin"
        response.headers["X-Request-ID"] = request_id
        return response
