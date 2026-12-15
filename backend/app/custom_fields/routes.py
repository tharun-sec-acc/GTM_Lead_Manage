"""Custom Fields & Objects API routes."""

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from typing import Optional

from app.auth.dependencies import TenantContext, get_tenant_context
from app.database import get_db
from app.custom_fields import service
from app.custom_fields.schemas import (
    CustomFieldDefinitionCreate,
    CustomFieldDefinitionUpdate,
    CustomFieldDefinitionResponse,
    CustomFieldValueSet,
    CustomFieldValueResponse,
    CustomObjectDefinitionCreate,
    CustomObjectDefinitionUpdate,
    CustomObjectDefinitionResponse,
    CustomObjectFieldCreate,
    CustomObjectFieldResponse,
    CustomObjectRecordCreate,
    CustomObjectRecordUpdate,
    CustomObjectRecordResponse,
)

router = APIRouter(prefix="/api/custom-fields", tags=["Custom Fields & Objects"])


# Custom Field Definition Routes
@router.post("/definitions", response_model=CustomFieldDefinitionResponse, status_code=status.HTTP_201_CREATED)
def create_custom_field_definition(
    data: CustomFieldDefinitionCreate,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Create a new custom field definition."""
    try:
        return service.create_custom_field_definition(db, tenant.organization_id, tenant.user_id, data)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/definitions", response_model=list[CustomFieldDefinitionResponse])
def list_custom_field_definitions(
    entity_type: Optional[str] = Query(None, description="Filter by entity type"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """List custom field definitions for the organization."""
    return service.list_custom_field_definitions(db, tenant.organization_id, entity_type, is_active)


@router.get("/definitions/{field_id}", response_model=CustomFieldDefinitionResponse)
def get_custom_field_definition(
    field_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Get a custom field definition by ID."""
    field = service.get_custom_field_definition(db, tenant.organization_id, field_id)
    if not field:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Custom field definition not found")
    return field


@router.put("/definitions/{field_id}", response_model=CustomFieldDefinitionResponse)
def update_custom_field_definition(
    field_id: str,
    data: CustomFieldDefinitionUpdate,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Update a custom field definition."""
    try:
        return service.update_custom_field_definition(db, tenant.organization_id, field_id, data)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.delete("/definitions/{field_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_custom_field_definition(
    field_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Delete a custom field definition."""
    try:
        service.delete_custom_field_definition(db, tenant.organization_id, field_id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# Custom Field Value Routes
@router.post("/values", response_model=CustomFieldValueResponse, status_code=status.HTTP_201_CREATED)
def set_custom_field_value(
    data: CustomFieldValueSet,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Set a custom field value for an entity."""
    try:
        return service.set_custom_field_value(
            db,
            tenant.organization_id,
            data.field_definition_id,
            data.entity_id,
            data.entity_type,
            data.value,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/values/{entity_type}/{entity_id}", response_model=list[CustomFieldValueResponse])
def get_custom_field_values(
    entity_type: str,
    entity_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Get all custom field values for an entity."""
    return service.get_custom_field_values(db, tenant.organization_id, entity_id, entity_type)


@router.delete("/values/{field_definition_id}/{entity_type}/{entity_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_custom_field_value(
    field_definition_id: str,
    entity_type: str,
    entity_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Delete a custom field value."""
    service.delete_custom_field_value(db, tenant.organization_id, field_definition_id, entity_id, entity_type)


# Custom Object Definition Routes
@router.post("/objects", response_model=CustomObjectDefinitionResponse, status_code=status.HTTP_201_CREATED)
def create_custom_object_definition(
    data: CustomObjectDefinitionCreate,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Create a new custom object definition."""
    try:
        return service.create_custom_object_definition(db, tenant.organization_id, tenant.user_id, data)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/objects", response_model=list[CustomObjectDefinitionResponse])
def list_custom_object_definitions(
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    show_in_nav: Optional[bool] = Query(None, description="Filter by nav visibility"),
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """List custom object definitions for the organization."""
    return service.list_custom_object_definitions(db, tenant.organization_id, is_active, show_in_nav)


@router.get("/objects/{object_id}", response_model=CustomObjectDefinitionResponse)
def get_custom_object_definition(
    object_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Get a custom object definition by ID."""
    obj_def = service.get_custom_object_definition(db, tenant.organization_id, object_id)
    if not obj_def:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Custom object definition not found")
    return obj_def


@router.put("/objects/{object_id}", response_model=CustomObjectDefinitionResponse)
def update_custom_object_definition(
    object_id: str,
    data: CustomObjectDefinitionUpdate,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Update a custom object definition."""
    try:
        return service.update_custom_object_definition(db, tenant.organization_id, object_id, data)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.delete("/objects/{object_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_custom_object_definition(
    object_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Delete a custom object definition."""
    try:
        service.delete_custom_object_definition(db, tenant.organization_id, object_id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# Custom Object Field Routes
@router.post("/objects/{object_id}/fields", response_model=CustomObjectFieldResponse, status_code=status.HTTP_201_CREATED)
def create_custom_object_field(
    object_id: str,
    data: CustomObjectFieldCreate,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Create a new field for a custom object."""
    try:
        return service.create_custom_object_field(db, tenant.organization_id, object_id, data)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/objects/{object_id}/fields", response_model=list[CustomObjectFieldResponse])
def list_custom_object_fields(
    object_id: str,
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """List fields for a custom object."""
    return service.list_custom_object_fields(db, tenant.organization_id, object_id, is_active)


# Custom Object Record Routes
@router.post("/objects/{object_id}/records", response_model=CustomObjectRecordResponse, status_code=status.HTTP_201_CREATED)
def create_custom_object_record(
    object_id: str,
    data: CustomObjectRecordCreate,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Create a new record for a custom object."""
    try:
        return service.create_custom_object_record(db, tenant.organization_id, tenant.user_id, object_id, data)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/objects/{object_id}/records", response_model=list[CustomObjectRecordResponse])
def list_custom_object_records(
    object_id: str,
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    owner_id: Optional[str] = Query(None, description="Filter by owner"),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """List records for a custom object."""
    return service.list_custom_object_records(db, tenant.organization_id, object_id, is_active, owner_id, limit, offset)


@router.get("/records/{record_id}", response_model=CustomObjectRecordResponse)
def get_custom_object_record(
    record_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Get a custom object record by ID."""
    record = service.get_custom_object_record(db, tenant.organization_id, record_id)
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Custom object record not found")
    return record


@router.put("/records/{record_id}", response_model=CustomObjectRecordResponse)
def update_custom_object_record(
    record_id: str,
    data: CustomObjectRecordUpdate,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Update a custom object record."""
    try:
        return service.update_custom_object_record(db, tenant.organization_id, record_id, data)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.delete("/records/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_custom_object_record(
    record_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Delete a custom object record."""
    try:
        service.delete_custom_object_record(db, tenant.organization_id, record_id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
