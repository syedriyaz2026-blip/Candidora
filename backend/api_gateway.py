"""API Gateway & Rate Limiting module for Candidora."""

import logging

from fastapi import Request
from fastapi.responses import JSONResponse
from backend.config import settings
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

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
    logger.warning(f"Rate limit exceeded: {request.client.host if request.client else 'unknown'} - {request.url.path}")
    return JSONResponse(
        status_code=429,
        content={
            "detail": "Rate limit exceeded. Please try again later.",
            "retry_after": exc.retry_after,
        },
        headers={"Retry-After": str(exc.retry_after)},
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
