"""Fixed-window rate limiting for unauthenticated authentication endpoints.

Redis is the shared store so limits hold across API replicas. When Redis is
unreachable the limiter degrades to a process-local window: throttling stays in
place for single-node deployments instead of silently disappearing.
"""

import logging
import time

from fastapi import HTTPException, Request, status

from app.config import settings

logger = logging.getLogger(__name__)

_redis_client = None
_redis_disabled = False
_local_windows: dict[str, tuple[float, int]] = {}

# Redis errors are logged once, not once per request, to keep logs readable.
_redis_warned = False


def client_ip(request: Request) -> str:
    """Peer address of the caller.

    X-Forwarded-For is deliberately not trusted: on a directly exposed API a
    spoofed header would let an attacker rotate past IP limits. Deployments
    behind a proxy still get per-account limits below.
    """
    return request.client.host if request.client else "unknown"


def _redis():
    global _redis_client, _redis_disabled
    if _redis_disabled:
        return None
    if _redis_client is None:
        try:
            import redis

            _redis_client = redis.Redis.from_url(
                settings.redis_url, socket_timeout=1.0, socket_connect_timeout=1.0
            )
        except Exception as exc:  # pragma: no cover - import/config failure
            logger.warning("Rate limiter disabled (redis unavailable): %s", exc)
            _redis_disabled = True
            return None
    return _redis_client


def _increment_local(key: str, window_seconds: int) -> int:
    now = time.monotonic()
    started, count = _local_windows.get(key, (now, 0))
    if now - started >= window_seconds:
        started, count = now, 0
    count += 1
    _local_windows[key] = (started, count)
    if len(_local_windows) > 10_000:
        for stale_key, (stale_start, _) in list(_local_windows.items()):
            if now - stale_start >= window_seconds:
                _local_windows.pop(stale_key, None)
    return count


def _increment(key: str, window_seconds: int) -> int:
    global _redis_warned
    redis_client = _redis()
    if redis_client is not None:
        try:
            pipe = redis_client.pipeline()
            pipe.incr(key, 1)
            pipe.expire(key, window_seconds, nx=True)
            count, _ = pipe.execute()
            return int(count)
        except Exception as exc:
            if not _redis_warned:
                logger.warning("Rate limiter falling back to process memory: %s", exc)
                _redis_warned = True
            global _redis_disabled
            _redis_disabled = True
    return _increment_local(key, window_seconds)


def enforce(scope: str, identifier: str, limit: int, window_seconds: int) -> None:
    """Raise 429 once `identifier` exceeds `limit` attempts in the window."""
    if limit <= 0 or not settings.rate_limit_enabled:
        return
    key = f"ratelimit:{scope}:{(identifier or 'unknown').lower()}"
    if _increment(key, window_seconds) > limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Please wait a few minutes and try again.",
            headers={"Retry-After": str(window_seconds)},
        )


def reset(scope: str, identifier: str) -> None:
    """Clear a counter, e.g. after a successful sign-in."""
    key = f"ratelimit:{scope}:{(identifier or 'unknown').lower()}"
    _local_windows.pop(key, None)
    redis_client = _redis()
    if redis_client is not None:
        try:
            redis_client.delete(key)
        except Exception:
            pass
