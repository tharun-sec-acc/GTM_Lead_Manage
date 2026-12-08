import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_tenant_context
from app.database import get_db
from app.prospecting.schemas import (
    ApolloPersonLead,
    ApolloSearchRequest,
    BatchImportRequest,
    MapsPlaceLead,
    MapsSearchRequest,
)
from app.prospecting.service import (
    batch_import_prospects,
    search_apollo_prospects,
    search_google_maps_leads,
)

logger = logging.getLogger("gtmprospecting.prospecting.routes")

router = APIRouter(prefix="/prospecting", tags=["prospecting"])


@router.post("/maps/search", response_model=list[MapsPlaceLead])
def search_maps(
    req: MapsSearchRequest,
    ctx: TenantContext = Depends(get_tenant_context),
) -> list[MapsPlaceLead]:
    """
    Search Google Places for physical B2B establishments in a geographic area.
    """
    try:
        return search_google_maps_leads(req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("Error in Google Maps search: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/apollo/search", response_model=list[ApolloPersonLead])
def search_apollo(
    req: ApolloSearchRequest,
    ctx: TenantContext = Depends(get_tenant_context),
) -> list[ApolloPersonLead]:
    """
    Query Apollo.io people and buying committees by title and company.
    """
    try:
        return search_apollo_prospects(req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("Error in Apollo search: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/import")
def import_prospects(
    req: BatchImportRequest,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Import discovered prospects (from Maps or Apollo) into the CRM as leads,
    contacts and a scheduled follow-up task.
    """
    try:
        return batch_import_prospects(
            org_id=ctx.org_id,
            prospects=req.prospects,
            target_lifecycle=req.target_lifecycle,
            session=session,
        )
    except Exception as e:
        logger.error("Error importing prospects: %s", e, exc_info=True)
        session.rollback()
        raise HTTPException(status_code=500, detail=str(e))
