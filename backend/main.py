import json
import logging
import time
from uuid import uuid4
from xml.sax.saxutils import escape

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend import models as m
from backend.api import (
    admin,
    agency,
    agency_portal,
    ai,
    apprenticeship,
    assessment,
    auth,
    billing,
    candidate,
    company,
    forms,
    gcc,
    hr_foundation,
    integrations,
    jobs,
    leads,
    learning,
    managed_services,
    marketing,
    messages,
    mobility,
    monitoring,
    notifications,
    operations,
    outreach,
    patient_support,
    people,
    platform_admin,
    public,
    relationships,
    resources,
    service_catalogue,
    statutory,
    support,
    universal,
    vendor_audit,
    webhooks,
    workforce,
)
from backend.api_gateway import limiter, rate_limit_exceeded_handler
from backend.config import settings
from backend.db import SessionLocal
from backend.oauth import router as oauth_router
from backend.platform_governance import record_security_event
from backend.rbac import init_rbac
from backend.semantic_search import setup_semantic_api_routes
from backend.seo import public_job_path, public_job_predicate
from backend.websocket_server import socket_app

production = settings().app_env == "production"
app = FastAPI(
    title="Candidora API",
    version="0.1.0",
    description="Traceable job discovery and application workspace",
    docs_url=None if production else "/docs",
    redoc_url=None if production else "/redoc",
    openapi_url=None if production else "/openapi.json",
)
app.state.limiter = limiter
app.add_middleware(SlowAPIMiddleware)
app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings().allowed_hosts)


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
    allow_origins=[settings().frontend_origin, settings().marketing_origin],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token"],
)
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)

for router in (
    auth.router,
    resources.router,
    relationships.router,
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
    marketing.router,
    monitoring.router,
    notifications.router,
    billing.router,
    leads.router,
    learning.router,
    mobility.router,
    gcc.router,
    managed_services.router,
    integrations.router,
    patient_support.router,
    apprenticeship.router,
    candidate.router,
    webhooks.router,
    statutory.router,
    statutory.legacy_compliance_router,
    statutory.legacy_configuration_router,
    universal.router,
    assessment.router,
    service_catalogue.router,
    support.router,
    forms.router,
    vendor_audit.router,
    workforce.router,
    public.router,
):
    app.include_router(router)
app.include_router(oauth_router)

# Setup semantic search API routes
semantic_router = setup_semantic_api_routes()
app.include_router(semantic_router)

# Mount WebSocket server
app.mount("/ws", socket_app)


PUBLIC_MARKETING_PATHS = (
    "/",
    "/for-candidates",
    "/for-companies",
    "/for-agencies",
    "/hr-platform",
    "/payroll-compliance",
    "/features",
    "/pricing",
    "/about",
    "/contact",
    "/resources",
    "/jobs",
    "/faq",
    "/privacy",
    "/terms",
)


@app.get("/robots.txt", response_class=PlainTextResponse, include_in_schema=False)
def robots_txt():
    origin = settings().frontend_origin.rstrip("/")
    return "\n".join(
        [
            "User-agent: *",
            "Allow: /",
            "Disallow: /api/",
            "Disallow: /dashboard",
            "Disallow: /profile",
            "Disallow: /resumes",
            "Disallow: /applications",
            "Disallow: /messages",
            "Disallow: /billing",
            "Disallow: /admin",
            "Disallow: /agency",
            "Disallow: /company",
            "Disallow: /people",
            "Disallow: /settings",
            "Disallow: /candidate",
            "Disallow: /hr",
            "Disallow: /system-health",
            "Sitemap: " + origin + "/sitemap.xml",
            "",
        ]
    )


@app.get("/sitemap.xml", include_in_schema=False)
def sitemap_xml():
    origin = settings().frontend_origin.rstrip("/")
    urls = [f"{origin}{path}" for path in PUBLIC_MARKETING_PATHS]
    with SessionLocal() as db:
        rows = db.scalars(select(m.Job).where(*public_job_predicate(m.utcnow()))).all()
        urls.extend(f"{origin}{public_job_path(job)}" for job in rows)
    entries = "".join(f"<url><loc>{escape(url)}</loc></url>" for url in urls)
    content = f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{entries}</urlset>'
    return Response(content=content, media_type="application/xml")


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
    request.state.request_id = request_id

    def rejected(detail, status_code):
        response = JSONResponse({"detail": detail}, status_code=status_code)
        response.headers["X-Request-ID"] = request_id
        return response

    origin = request.headers.get("origin")
    if request.method not in {"GET", "HEAD", "OPTIONS"} and origin and origin != settings().frontend_origin:
        return rejected("Origin not allowed", 403)
    # Enforce both Content-Length and the actual streamed body so chunked requests cannot bypass the cap.
    max_bytes = request_size_limit()
    length = request.headers.get("content-length")
    if length is not None:
        try:
            parsed_length = int(length)
            if parsed_length < 0:
                return rejected("Invalid Content-Length", 400)
            if parsed_length > max_bytes:
                return rejected("Request is too large", 413)
        except ValueError:
            return rejected("Invalid Content-Length", 400)
    body = await bounded_body(request, max_bytes)
    if body is None:
        return rejected("Request is too large", 413)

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


@app.exception_handler(HTTPException)
async def http_error(request, exc):
    # Preserve authorization failures as typed, correlated security evidence without
    # changing the response contract or exposing request credentials.
    if exc.status_code in {401, 403} and request.url.path.startswith("/api/"):
        try:
            with SessionLocal() as db:
                record_security_event(
                    db,
                    event_type="auth.unauthorized_request" if exc.status_code == 401 else "auth.forbidden_request",
                    severity="MEDIUM" if exc.status_code == 401 else "LOW",
                    target_type="HTTP_REQUEST",
                    target_id=request.url.path,
                    ip_address=request.client.host if request.client else None,
                    user_agent=request.headers.get("user-agent"),
                    request_id=getattr(request.state, "request_id", None),
                    action_taken=f"HTTP {exc.status_code}",
                )
                db.commit()
        except Exception:
            logger.exception("security_event_persist_failed path=%s", request.url.path)
    detail = exc.detail if isinstance(exc.detail, (str, list, dict)) else str(exc.detail)
    return JSONResponse({"detail": detail}, status_code=exc.status_code, headers=exc.headers)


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
