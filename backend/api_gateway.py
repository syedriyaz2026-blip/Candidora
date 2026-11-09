"""API Gateway & Rate Limiting module for Candidora."""

import logging

from fastapi import Request
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from backend.config import settings
from backend.db import SessionLocal
from backend.platform_governance import record_security_event

logger = logging.getLogger(__name__)

# Rate limiter instance
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=["100/minute"],
    storage_uri=settings().rate_limit_storage_uri,
)

# Per-endpoint rate limits
RATE_LIMITS = {
    "auth": "10/minute",
    "search": "30/minute",
    "api": "60/minute",
    "admin": "20/minute",
    "upload": "5/minute",
    "webhook": "100/minute",
}


def rate_limit_exceeded_handler(request: Request, exc: RateLimitExceeded):
    """Handle rate limit exceeded errors."""
    retry_after = 60
    limit_item = getattr(getattr(exc, "limit", None), "limit", None)
    if limit_item is not None and hasattr(limit_item, "get_expiry"):
        retry_after = max(1, int(limit_item.get_expiry()))
    logger.warning(
        "Rate limit exceeded: %s - %s",
        request.client.host if request.client else "unknown",
        request.url.path,
    )
    try:
        with SessionLocal() as db:
            record_security_event(
                db,
                event_type="rate_limit.exceeded",
                severity="LOW",
                target_type="HTTP_REQUEST",
                target_id=request.url.path,
                ip_address=request.client.host if request.client else None,
                user_agent=request.headers.get("user-agent"),
                request_id=getattr(request.state, "request_id", None),
                action_taken="HTTP 429",
            )
            db.commit()
    except Exception:
        logger.exception("security_event_persist_failed rate_limit path=%s", request.url.path)
    return JSONResponse(
        status_code=429,
        content={
            "detail": "Rate limit exceeded. Please try again later.",
            "retry_after": retry_after,
        },
        headers={"Retry-After": str(retry_after)},
    )


# API Gateway configuration
API_GATEWAY_CONFIG = {
    "enabled": True,
    "version": "v1",
    "prefix": "/api/v1",
    "rate_limiting": {
        "enabled": True,
        "default_limit": "100/minute",
        "burst_limit": "20/second",
    },
    "cors": {
        # Keep this configuration aligned with the credentialed cookie-based
        # API. Wildcard origins are unsafe and are rejected by browsers when
        # credentials are enabled anyway.
        "allow_origins": [settings().frontend_origin],
        "allow_methods": ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        "allow_headers": ["Content-Type", "X-CSRF-Token"],
    },
    "security": {
        "api_key_header": "X-API-Key",
        "jwt_header": "Authorization",
    },
}


class APIGateway:
    """Simple API Gateway for request routing and rate limiting."""

    def __init__(self):
        self.limiter = limiter
        self.config = API_GATEWAY_CONFIG

    def get_limiter(self):
        return self.limiter

    def apply_rate_limit(self, endpoint_type: str = "api"):
        """Apply rate limit decorator for endpoint type."""
        limit = RATE_LIMITS.get(endpoint_type, "60/minute")
        return self.limiter.limit(limit)


# Global instance
api_gateway = APIGateway()
limiter_instance = limiter
