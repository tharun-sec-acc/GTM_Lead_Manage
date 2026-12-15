"""Redis caching layer for Product Analytics dashboard queries."""

import json
import logging
from datetime import datetime, timezone, timedelta
from typing import Any

import redis
from app.config import settings
from app.observability import metrics

logger = logging.getLogger(__name__)

# Redis connection pool
_redis_pool = None

def get_redis() -> redis.Redis:
    """Get Redis connection with connection pooling."""
    global _redis_pool
    if _redis_pool is None:
        _redis_pool = redis.ConnectionPool.from_url(
            settings.redis_url,
            max_connections=20,
            socket_timeout=5,
            socket_connect_timeout=5,
            retry_on_timeout=True,
        )
    return redis.Redis(connection_pool=_redis_pool)


# Cache keys
CACHE_PREFIX = "analytics:"
CACHE_TTL_DASHBOARD = 300  # 5 minutes for dashboard overview
CACHE_TTL_PAGES = 600     # 10 minutes for page stats
CACHE_TTL_SESSIONS = 600  # 10 minutes for session stats
CACHE_TTL_ERRORS = 300    # 5 minutes for error stats
CACHE_TTL_INSIGHTS = 604800  # 7 days for AI insights


def get_cached_dashboard(days: int = 7) -> dict | None:
    """Get cached dashboard overview."""
    try:
        r = get_redis()
        key = f"{CACHE_PREFIX}dashboard:{days}"
        data = r.get(key)
        if data:
            metrics.record_analytics_cache_hit("dashboard")
            return json.loads(data)
        metrics.record_analytics_cache_miss("dashboard")
    except Exception as e:
        logger.warning(f"Redis cache read failed: {e}")
        metrics.record_analytics_error("cache_read")
    return None


def set_cached_dashboard(days: int, data: dict) -> None:
    """Cache dashboard overview."""
    try:
        r = get_redis()
        key = f"{CACHE_PREFIX}dashboard:{days}"
        r.setex(key, CACHE_TTL_DASHBOARD, json.dumps(data))
    except Exception as e:
        logger.warning(f"Redis cache write failed: {e}")
        metrics.record_analytics_error("cache_write")


def get_cached_pages(days: int = 30, limit: int = 20) -> dict | None:
    """Get cached pages and components stats."""
    try:
        r = get_redis()
        key = f"{CACHE_PREFIX}pages:{days}:{limit}"
        data = r.get(key)
        if data:
            metrics.record_analytics_cache_hit("pages")
            return json.loads(data)
        metrics.record_analytics_cache_miss("pages")
    except Exception as e:
        logger.warning(f"Redis cache read failed: {e}")
        metrics.record_analytics_error("cache_read")
    return None


def set_cached_pages(days: int, limit: int, data: dict) -> None:
    """Cache pages and components stats."""
    try:
        r = get_redis()
        key = f"{CACHE_PREFIX}pages:{days}:{limit}"
        r.setex(key, CACHE_TTL_PAGES, json.dumps(data))
    except Exception as e:
        logger.warning(f"Redis cache write failed: {e}")
        metrics.record_analytics_error("cache_write")


def get_cached_sessions(days: int = 30) -> dict | None:
    """Get cached session stats."""
    try:
        r = get_redis()
        key = f"{CACHE_PREFIX}sessions:{days}"
        data = r.get(key)
        if data:
            metrics.record_analytics_cache_hit("sessions")
            return json.loads(data)
        metrics.record_analytics_cache_miss("sessions")
    except Exception as e:
        logger.warning(f"Redis cache read failed: {e}")
        metrics.record_analytics_error("cache_read")
    return None


def set_cached_sessions(days: int, data: dict) -> None:
    """Cache session stats."""
    try:
        r = get_redis()
        key = f"{CACHE_PREFIX}sessions:{days}"
        r.setex(key, CACHE_TTL_SESSIONS, json.dumps(data))
    except Exception as e:
        logger.warning(f"Redis cache write failed: {e}")
        metrics.record_analytics_error("cache_write")


def get_cached_errors(days: int = 30, limit: int = 50) -> dict | None:
    """Get cached error stats."""
    try:
        r = get_redis()
        key = f"{CACHE_PREFIX}errors:{days}:{limit}"
        data = r.get(key)
        if data:
            metrics.record_analytics_cache_hit("errors")
            return json.loads(data)
        metrics.record_analytics_cache_miss("errors")
    except Exception as e:
        logger.warning(f"Redis cache read failed: {e}")
        metrics.record_analytics_error("cache_read")
    return None


def set_cached_errors(days: int, limit: int, data: dict) -> None:
    """Cache error stats."""
    try:
        r = get_redis()
        key = f"{CACHE_PREFIX}errors:{days}:{limit}"
        r.setex(key, CACHE_TTL_ERRORS, json.dumps(data))
    except Exception as e:
        logger.warning(f"Redis cache write failed: {e}")
        metrics.record_analytics_error("cache_write")


def get_cached_insights(org_id: str | None = None) -> dict | None:
    """Get cached AI insights."""
    try:
        r = get_redis()
        key = f"{CACHE_PREFIX}insights:weekly:{org_id or 'platform'}"
        data = r.get(key)
        if data:
            metrics.record_analytics_cache_hit("insights")
            return json.loads(data)
        metrics.record_analytics_cache_miss("insights")
    except Exception as e:
        logger.warning(f"Redis cache read failed: {e}")
        metrics.record_analytics_error("cache_read")
    return None


def set_cached_insights(org_id: str | None, data: dict) -> None:
    """Cache AI insights."""
    try:
        r = get_redis()
        key = f"{CACHE_PREFIX}insights:weekly:{org_id or 'platform'}"
        r.setex(key, CACHE_TTL_INSIGHTS, json.dumps(data))
    except Exception as e:
        logger.warning(f"Redis cache write failed: {e}")
        metrics.record_analytics_error("cache_write")


def invalidate_dashboard_cache(days: int | None = None) -> None:
    """Invalidate dashboard cache (call after aggregation)."""
    try:
        r = get_redis()
        if days:
            key = f"{CACHE_PREFIX}dashboard:{days}"
            r.delete(key)
        else:
            # Invalidate all dashboard caches
            pattern = f"{CACHE_PREFIX}dashboard:*"
            keys = r.keys(pattern)
            if keys:
                r.delete(*keys)
    except Exception as e:
        logger.warning(f"Redis cache invalidation failed: {e}")
        metrics.record_analytics_error("cache_invalidation")


def get_analytics_metrics() -> dict:
    """Get analytics-specific metrics for monitoring."""
    try:
        r = get_redis()
        info = r.info("stats")
        return {
            "total_connections_received": info.get("total_connections_received", 0),
            "total_commands_processed": info.get("total_commands_processed", 0),
            "keyspace_hits": info.get("keyspace_hits", 0),
            "keyspace_misses": info.get("keyspace_misses", 0),
        }
    except Exception as e:
        logger.warning(f"Failed to get Redis metrics: {e}")
        return {}
