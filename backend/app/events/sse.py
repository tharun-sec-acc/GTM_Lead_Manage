"""Improved SSE implementation with Redis Pub/Sub notifications.

This module provides an enhanced SSE endpoint that uses Redis Pub/Sub for
low-latency event notifications while keeping PostgreSQL as the durable
source of truth. This significantly reduces database polling overhead.
"""

import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

import redis.asyncio as redis
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_tenant_context
from app.config import settings
from app.database import get_db
from app.events.models import CustomerEvent, now

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/events", tags=["Events"])

# Redis connection pool for Pub/Sub
_redis_pool: Optional[redis.Redis] = None


async def get_redis() -> redis.Redis:
    """Get Redis connection for Pub/Sub."""
    global _redis_pool
    if _redis_pool is None:
        _redis_pool = redis.from_url(
            settings.redis_url,
            decode_responses=True,
            socket_connect_timeout=5,
            socket_timeout=5,
        )
    return _redis_pool


async def publish_event_notification(event_id: str, org_id: str, event_data: dict):
    """Publish event notification to Redis Pub/Sub."""
    try:
        redis_client = await get_redis()
        channel = f"events:{org_id}"
        message = {
            "event_id": event_id,
            "organization_id": org_id,
            "data": event_data,
            "timestamp": now().isoformat(),
        }
        await redis_client.publish(channel, json.dumps(message))
    except Exception as e:
        logger.warning(f"Failed to publish event notification: {e}")


def _read_page(org_id: str, cursor: tuple, allowed: set | None, limit: int = 200) -> list[CustomerEvent]:
    """Read a page of events from PostgreSQL."""
    with SessionLocal() as session:
        since, last_id = cursor
        
        stmt = select(CustomerEvent).where(
            CustomerEvent.organization_id == org_id,
            CustomerEvent.created_at >= since,
        )
        
        if last_id:
            stmt = stmt.where(CustomerEvent.id > last_id)
        
        if allowed:
            stmt = stmt.where(CustomerEvent.event_name.in_(allowed))
        
        stmt = stmt.order_by(CustomerEvent.created_at, CustomerEvent.id).limit(limit)
        
        return list(session.scalars(stmt).all())


@router.get("/stream")
async def stream_events(
    request: Request,
    after: str | None = Query(None, max_length=100, description="ISO time or ingestion time|event ID"),
    events: str | None = Query(None, max_length=2000, description="Comma-separated event names"),
    ctx: TenantContext = Depends(get_tenant_context),
):
    """Stream events using Redis Pub/Sub with PostgreSQL fallback."""
    org_id = ctx.org_id
    allowed = {e.strip() for e in events.split(",") if e.strip()} if events else None
    
    # Parse cursor
    raw = after or request.headers.get("Last-Event-ID") or ""
    timestamp, _, last_id = raw.partition("|")
    try:
        since = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except ValueError:
        since, last_id = now() - timedelta(seconds=30), ""
    if since.tzinfo is None:
        since = since.replace(tzinfo=timezone.utc)
    
    async def event_stream():
        cursor = (since, last_id)
        loop = asyncio.get_running_loop()
        deadline = loop.time() + 300  # 5 minute timeout
        heartbeat_interval = 15  # seconds
        last_heartbeat = loop.time()
        
        # Subscribe to Redis Pub/Sub for real-time notifications
        redis_client = await get_redis()
        pubsub = redis_client.pubsub()
        channel = f"events:{org_id}"
        await pubsub.subscribe(channel)
        
        try:
            while loop.time() < deadline and not await request.is_disconnected():
                # Check for Redis notifications first
                try:
                    message = await asyncio.wait_for(
                        pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0),
                        timeout=1.0
                    )
                    
                    if message and message["type"] == "message":
                        # Parse the notification
                        notification = json.loads(message["data"])
                        event_id = notification["event_id"]
                        
                        # Fetch the actual event from PostgreSQL
                        with SessionLocal() as session:
                            event = session.scalar(
                                select(CustomerEvent).where(
                                    CustomerEvent.id == event_id,
                                    CustomerEvent.organization_id == org_id,
                                )
                            )
                            
                            if event and (not allowed or event.event_name in allowed):
                                # Send the event
                                marker = f"{event.created_at.isoformat()}|{event.id}"
                                payload = {
                                    "id": event.id,
                                    "event": event.event_name,
                                    "time": event.event_time.isoformat(),
                                    "cursor": marker,
                                    "actor_id": event.actor_id,
                                    "lead_id": event.lead_id,
                                    "contact_id": event.contact_id,
                                    "source": event.source,
                                    "properties": event.properties or {},
                                }
                                yield f"id: {marker}\ndata: {json.dumps(payload)}\n\n"
                                cursor = (event.created_at, event.id)
                                
                except asyncio.TimeoutError:
                    # No Redis message, fall back to database polling
                    pass
                except Exception as e:
                    logger.warning(f"Redis Pub/Sub error: {e}")
                
                # Periodic database poll as fallback (every 5 seconds)
                if loop.time() - last_heartbeat >= 5:
                    try:
                        rows = await asyncio.to_thread(_read_page, org_id, cursor, allowed)
                        for ev in rows:
                            cursor = (ev.created_at, ev.id)
                            marker = f"{ev.created_at.isoformat()}|{ev.id}"
                            payload = {
                                "id": ev.id,
                                "event": ev.event_name,
                                "time": ev.event_time.isoformat(),
                                "cursor": marker,
                                "actor_id": ev.actor_id,
                                "lead_id": ev.lead_id,
                                "contact_id": ev.contact_id,
                                "source": ev.source,
                                "properties": ev.properties or {},
                            }
                            yield f"id: {marker}\ndata: {json.dumps(payload)}\n\n"
                    except Exception as e:
                        logger.exception(f"SSE database poll failed: {e}")
                        return
                
                # Send heartbeat
                if loop.time() - last_heartbeat >= heartbeat_interval:
                    yield ": keep-alive\n\n"
                    last_heartbeat = loop.time()
                
                # Small delay to prevent busy loop
                await asyncio.sleep(0.1)
                
        finally:
            await pubsub.unsubscribe(channel)
            await pubsub.close()
    
    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        }
    )
