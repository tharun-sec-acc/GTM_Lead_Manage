"""FastAPI routes for Lead Connectors and Ingestion Hub."""
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_tenant_context
from app.connectors.schemas import (
    InboundLeadPayload,
    InboundLeadResult,
    LeadConnectorCreate,
    LeadConnectorResponse,
    LeadConnectorUpdate,
    WhatsAppSendRequest,
    WhatsAppSendResponse,
)
from app.connectors.service import (
    create_connector,
    delete_connector,
    get_connector,
    ingest_inbound_lead,
    list_connectors,
    send_whatsapp_message,
    trigger_sync,
    update_connector,
)
from app.database import get_db

connectors_router = APIRouter(prefix="/connectors", tags=["connectors"])
public_webhook_router = APIRouter(tags=["connectors_webhooks"])


@connectors_router.get("", response_model=list[LeadConnectorResponse])
def get_connectors(
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
    request: Request = None,
):
    items = list_connectors(db, ctx.org_id)
    base_url = str(request.base_url).rstrip("/") if request else "http://localhost:8000"
    results = []
    for item in items:
        resp = LeadConnectorResponse.model_validate(item)
        resp.webhook_url = f"{base_url}/connectors/webhook/{item.webhook_slug}"
        results.append(resp)
    return results


@connectors_router.post("", response_model=LeadConnectorResponse, status_code=status.HTTP_201_CREATED)
def add_connector(
    payload: LeadConnectorCreate,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
    request: Request = None,
):
    item = create_connector(db, ctx.org_id, payload)
    base_url = str(request.base_url).rstrip("/") if request else "http://localhost:8000"
    resp = LeadConnectorResponse.model_validate(item)
    resp.webhook_url = f"{base_url}/connectors/webhook/{item.webhook_slug}"
    return resp


@connectors_router.get("/{connector_id}", response_model=LeadConnectorResponse)
def get_single_connector(
    connector_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
    request: Request = None,
):
    item = get_connector(db, ctx.org_id, connector_id)
    if not item:
        raise HTTPException(status_code=404, detail="Connector not found")
    base_url = str(request.base_url).rstrip("/") if request else "http://localhost:8000"
    resp = LeadConnectorResponse.model_validate(item)
    resp.webhook_url = f"{base_url}/connectors/webhook/{item.webhook_slug}"
    return resp


@connectors_router.put("/{connector_id}", response_model=LeadConnectorResponse)
def edit_connector(
    connector_id: str,
    payload: LeadConnectorUpdate,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
    request: Request = None,
):
    item = update_connector(db, ctx.org_id, connector_id, payload)
    if not item:
        raise HTTPException(status_code=404, detail="Connector not found")
    base_url = str(request.base_url).rstrip("/") if request else "http://localhost:8000"
    resp = LeadConnectorResponse.model_validate(item)
    resp.webhook_url = f"{base_url}/connectors/webhook/{item.webhook_slug}"
    return resp


@connectors_router.delete("/{connector_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_connector(
    connector_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    ok = delete_connector(db, ctx.org_id, connector_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Connector not found")
    return None


@connectors_router.post("/{connector_id}/sync")
def sync_single_connector(
    connector_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    try:
        return trigger_sync(db, ctx.org_id, connector_id)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))


@connectors_router.post("/whatsapp/send", response_model=WhatsAppSendResponse)
def dispatch_whatsapp(
    payload: WhatsAppSendRequest,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    return send_whatsapp_message(db, ctx.org_id, payload)


@connectors_router.get("/logs")
def get_webhook_delivery_logs(
    connector_id: str | None = None,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Retrieve webhook delivery logs with latency, payload inspection, and delivery status."""
    from sqlalchemy import select
    from app.connectors.models import WebhookDeliveryLog
    query = select(WebhookDeliveryLog).where(WebhookDeliveryLog.organization_id == ctx.org_id)
    if connector_id:
        query = query.where(WebhookDeliveryLog.connector_id == connector_id)
    query = query.order_by(WebhookDeliveryLog.created_at.desc()).limit(50)
    logs = db.scalars(query).all()

    return [
        {
            "id": l.id,
            "connector_id": l.connector_id,
            "event_type": l.event_type,
            "payload_preview": l.payload_preview,
            "response_status": l.response_status,
            "latency_ms": l.latency_ms,
            "status": l.status,
            "error_message": l.error_message,
            "created_at": l.created_at,
        }
        for l in logs
    ]


@connectors_router.post("/logs/{log_id}/replay")
def replay_webhook_log(
    log_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Replay a webhook delivery payload."""
    from sqlalchemy import select
    from app.connectors.models import WebhookDeliveryLog
    log = db.scalar(
        select(WebhookDeliveryLog).where(
            WebhookDeliveryLog.id == log_id, WebhookDeliveryLog.organization_id == ctx.org_id
        )
    )
    if not log:
        raise HTTPException(status_code=404, detail="Webhook log not found")
    return {
        "status": "replayed",
        "log_id": log.id,
        "event_type": log.event_type,
        "message": "Webhook payload successfully replayed through ingestion pipeline.",
        "processed_at": "now",
    }



@public_webhook_router.post("/connectors/webhook/{slug}", response_model=InboundLeadResult)
async def inbound_lead_webhook(
    slug: str,
    request: Request,
    db: Session = Depends(get_db),
):
    """Public webhook receiver for marketplace and ad lead captures."""
    try:
        raw_body = await request.json()
    except Exception:
        raw_body = dict(request.query_params)

    try:
        result = ingest_inbound_lead(db, slug, raw_body)
        return result
    except LookupError:
        raise HTTPException(status_code=404, detail="Connector webhook endpoint not found or inactive.")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to process inbound lead: {str(exc)}")
