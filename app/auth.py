"""API key authentication and rate limiting.

In-memory sliding window for requests_per_minute and chars_per_hour.
Counters reset on server restart.
"""

import logging
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

from app.config import TokenConfig, settings

logger = logging.getLogger(__name__)


class RateLimiter:
    """In-memory rate limiter for API tokens."""

    def __init__(self) -> None:
        # key -> deque of request timestamps (for requests_per_minute)
        self._req_times: dict[str, deque[float]] = defaultdict(deque)
        # key -> deque of (timestamp, char_count) tuples (for chars_per_hour)
        self._char_log: dict[str, deque[tuple[float, int]]] = defaultdict(deque)

    def check_request_limit(self, token: TokenConfig) -> None:
        """Check requests_per_minute limit. Raises 429 if exceeded."""
        limit = token.requests_per_minute
        if limit <= 0:
            return

        now = time.monotonic()
        window = 60.0
        dq = self._req_times[token.key]

        # Evict old entries
        while dq and (now - dq[0]) > window:
            dq.popleft()

        if len(dq) >= limit:
            raise HTTPException(
                status_code=429,
                detail=f"Rate limit exceeded: {limit} requests/min",
            )
        dq.append(now)

    def check_chars_limit(self, token: TokenConfig, chars: int) -> None:
        """Check chars_per_hour limit. Raises 429 if exceeded."""
        limit = token.chars_per_hour
        if limit <= 0:
            return

        now = time.monotonic()
        window = 3600.0
        dq = self._char_log[token.key]

        # Evict old entries
        while dq and (now - dq[0][0]) > window:
            dq.popleft()

        total = sum(c for _, c in dq)
        if total + chars > limit:
            raise HTTPException(
                status_code=429,
                detail=f"Character limit exceeded: {limit} chars/hour",
            )

    def record_chars(self, token_key: str, chars: int) -> None:
        """Record consumed characters after successful synthesis."""
        self._char_log[token_key].append((time.monotonic(), chars))

    def get_usage(self, token: TokenConfig) -> dict:
        """Return current usage stats for a token."""
        now = time.monotonic()

        # Requests in last minute
        dq_req = self._req_times[token.key]
        while dq_req and (now - dq_req[0]) > 60.0:
            dq_req.popleft()
        requests_used = len(dq_req)

        # Chars in last hour
        dq_chars = self._char_log[token.key]
        while dq_chars and (now - dq_chars[0][0]) > 3600.0:
            dq_chars.popleft()
        chars_used = sum(c for _, c in dq_chars)

        return {
            "requests_per_minute": {
                "limit": token.requests_per_minute,
                "used": requests_used,
                "remaining": max(0, token.requests_per_minute - requests_used)
                if token.requests_per_minute > 0
                else None,
            },
            "chars_per_hour": {
                "limit": token.chars_per_hour,
                "used": chars_used,
                "remaining": max(0, token.chars_per_hour - chars_used)
                if token.chars_per_hour > 0
                else None,
            },
        }


# Singleton
rate_limiter = RateLimiter()

# Build lookup: key -> TokenConfig
_token_map: dict[str, TokenConfig] = {}
if settings.auth.enabled:
    for t in settings.auth.tokens:
        _token_map[t.key] = t
    logger.info("Auth enabled with %d token(s)", len(_token_map))


def get_token_map() -> dict[str, TokenConfig]:
    return _token_map


async def verify_auth(request: Request) -> TokenConfig | None:
    """Validate Bearer token from request. Returns TokenConfig or None if auth disabled.

    Raises 401 if auth enabled but token missing/invalid.
    Raises 429 if rate limit exceeded.
    """
    if not settings.auth.enabled:
        return None

    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")

    key = auth_header[7:]  # strip "Bearer "
    token = _token_map.get(key)
    if token is None:
        raise HTTPException(status_code=401, detail="Invalid API key")

    # Check request rate
    rate_limiter.check_request_limit(token)

    return token
