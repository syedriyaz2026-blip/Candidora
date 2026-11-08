import json
import logging
import time
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from sqlalchemy.exc import IntegrityError
from starlette.middleware.gzip import GZipMiddleware

from backend.api import (
    admin,
    agency,
    agency_portal,
    ai,
    auth,
    billing,
    candidate,
    company,
    forms,
    hr_foundation,
    jobs,
    messages,
    monitoring,
    operations,
    outreach,
    people,
    platform_admin,
    resources,
    statutory,
    vendor_audit,
    webhooks,
)
from backend.api_gateway import limiter, rate_limit_exceeded_handler
from backend.config import settings
from backend.db import SessionLocal
from backend.oauth import router as oauth_router
from backend.rbac import init_rbac
from backend.semantic_search import setup_semantic_api_routes
from backend.websocket_server import socket_app

app = FastAPI(title="Candidora API", version="0.1.0", description="Traceable job discovery and application workspace")
app.state.limiter = limiter
app.add_middleware(SlowAPIMiddleware)
app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)


@app.on_event("startup")
async def startup_init():
    with SessionLocal() as db:
        init_rbac(db)
    # Register event handler for broadcasting
    from backend.events import event_bus
    from backend.websocket_server import broadcast_event

    event_bus.subscribe("*", broadcast_event)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings().frontend_origin],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token"],
)
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)

for router in (
    auth.router,
    resources.router,
    jobs.router,
    agency.router,
    agency_portal.router,
    company.router,
    hr_foundation.router,
    people.router,
    outreach.router,
    operations.router,
    platform_admin.router,
    admin.router,
    ai.router,
    messages.router,
    monitoring.router,
    billing.router,
    candidate.router,
    webhooks.router,
    statutory.router,
    statutory.legacy_compliance_router,
    statutory.legacy_configuration_router,
    forms.router,
    vendor_audit.router,
):
    app.include_router(router)
app.include_router(oauth_router)

# Setup semantic search API routes
semantic_router = setup_semantic_api_routes()
app.include_router(semantic_router)

# Mount WebSocket server
app.mount("/ws", socket_app)

logger = logging.getLogger("jobagent.api")


def request_size_limit():
    return (settings().max_upload_mb + 1) * 1024 * 1024


async def bounded_body(request: Request, max_bytes: int):
    received, chunks, more_body = 0, [], True
    while more_body:
        message = await request._receive()
        if message["type"] == "http.disconnect":
            break
        chunk = message.get("body", b"")
        received += len(chunk)
        more_body = message.get("more_body", False)
        if received > max_bytes:
            # Return as soon as the streamed cap is crossed. Draining an
            # unbounded chunked body would let a client hold a worker open.
            return None
        chunks.append(chunk)
    return b"".join(chunks)


@app.middleware("http")
async def guard_and_log(request: Request, call_next):
    request_id, started = str(uuid4()), time.monotonic()
    origin = request.headers.get("origin")
    if request.method not in {"GET", "HEAD", "OPTIONS"} and origin and origin != settings().frontend_origin:
        return JSONResponse({"detail": "Origin not allowed"}, status_code=403)
    # Enforce both Content-Length and the actual streamed body so chunked requests cannot bypass the cap.
    max_bytes = request_size_limit()
    length = request.headers.get("content-length")
    if length is not None:
        try:
            parsed_length = int(length)
            if parsed_length < 0:
                return JSONResponse({"detail": "Invalid Content-Length"}, status_code=400)
            if parsed_length > max_bytes:
                return JSONResponse({"detail": "Request is too large"}, status_code=413)
        except ValueError:
            return JSONResponse({"detail": "Invalid Content-Length"}, status_code=400)
    body = await bounded_body(request, max_bytes)
    if body is None:
        return JSONResponse({"detail": "Request is too large"}, status_code=413)

    async def replay():
        return {"type": "http.request", "body": body, "more_body": False}

    request._receive = replay
    request._body = body
    response = await call_next(request)
    response.headers.update(
        {
            "X-Request-ID": request_id,
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
            "Referrer-Policy": "strict-origin-when-cross-origin",
            "Cache-Control": "no-store",
            "Permissions-Policy": "camera=(self), microphone=(self), display-capture=(self), geolocation=()",
        }
    )
    if settings().cookie_secure:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    logger.info(
        json.dumps(
            {
                "event": "request",
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": round((time.monotonic() - started) * 1000),
            }
        )
    )
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # Pydantic's default error includes input values, which can expose passwords in UI responses.
    errors = [{"loc": error["loc"], "msg": error["msg"], "type": error["type"]} for error in exc.errors()]
    return JSONResponse({"detail": errors}, status_code=422)


@app.exception_handler(IntegrityError)
async def conflict(request, exc):
    return JSONResponse({"detail": "This record conflicts with existing data; refresh and try again."}, status_code=409)


@app.exception_handler(Exception)
async def unexpected(request, exc):
    logger.error("request_failed path=%s type=%s", request.url.path, type(exc).__name__)
    return JSONResponse({"detail": "The request failed. Check system health and retry."}, status_code=500)
