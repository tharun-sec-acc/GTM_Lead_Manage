"""Custom Fields & Objects schemas."""

from pydantic import BaseModel, Field
from typing import Any, Optional
from datetime import datetime


# Custom Field Definition Schemas
class CustomFieldDefinitionCreate(BaseModel):
    entity_type: str = Field(..., description="Entity type (lead, contact, opportunity, etc.)")
    field_key: str = Field(..., min_length=1, max_length=100)
    field_label: str = Field(..., min_length=1, max_length=255)
    field_type: str = Field(..., description="Field type (text, number, date, select, etc.)")
    field_config: Optional[dict[str, Any]] = None
    is_required: bool = False
    is_searchable: bool = False
    is_filterable: bool = True
    is_sortable: bool = True
    default_value: Optional[str] = None
    display_order: int = 0
    placeholder: Optional[str] = None
    help_text: Optional[str] = None
    visible_to_roles: Optional[list[str]] = None
    editable_by_roles: Optional[list[str]] = None


class CustomFieldDefinitionUpdate(BaseModel):
    field_label: Optional[str] = None
    field_config: Optional[dict[str, Any]] = None
    is_required: Optional[bool] = None
    is_searchable: Optional[bool] = None
    is_filterable: Optional[bool] = None
    is_sortable: Optional[bool] = None
    default_value: Optional[str] = None
    display_order: Optional[int] = None
    placeholder: Optional[str] = None
    help_text: Optional[str] = None
    visible_to_roles: Optional[list[str]] = None
    editable_by_roles: Optional[list[str]] = None
    is_active: Optional[bool] = None


class CustomFieldDefinitionResponse(BaseModel):
    id: str
    organization_id: str
    entity_type: str
    field_key: str
    field_label: str
    field_type: str
    field_config: Optional[dict[str, Any]]
    is_required: bool
    is_searchable: bool
    is_filterable: bool
    is_sortable: bool
    default_value: Optional[str]
    display_order: int
    placeholder: Optional[str]
    help_text: Optional[str]
    visible_to_roles: Optional[list[str]]
    editable_by_roles: Optional[list[str]]
    is_active: bool
    is_system: bool
    created_by: Optional[str]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# Custom Field Value Schemas
class CustomFieldValueSet(BaseModel):
    field_definition_id: str
    entity_id: str
    entity_type: str
    value: Any


class CustomFieldValueResponse(BaseModel):
    id: str
    organization_id: str
    field_definition_id: str
    entity_id: str
    entity_type: str
    value: Any
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# Custom Object Definition Schemas
class CustomObjectDefinitionCreate(BaseModel):
    object_key: str = Field(..., min_length=1, max_length=100)
    object_label: str = Field(..., min_length=1, max_length=255)
    object_label_plural: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    icon: Optional[str] = None
    color: Optional[str] = None
    related_objects: Optional[list[dict[str, Any]]] = None
    display_order: int = 0
    show_in_nav: bool = True
    visible_to_roles: Optional[list[str]] = None
    editable_by_roles: Optional[list[str]] = None


class CustomObjectDefinitionUpdate(BaseModel):
    object_label: Optional[str] = None
    object_label_plural: Optional[str] = None
    description: Optional[str] = None
    icon: Optional[str] = None
    color: Optional[str] = None
    related_objects: Optional[list[dict[str, Any]]] = None
    display_order: Optional[int] = None
    show_in_nav: Optional[bool] = None
    visible_to_roles: Optional[list[str]] = None
    editable_by_roles: Optional[list[str]] = None
    is_active: Optional[bool] = None


class CustomObjectDefinitionResponse(BaseModel):
    id: str
    organization_id: str
    object_key: str
    object_label: str
    object_label_plural: str
    description: Optional[str]
    icon: Optional[str]
    color: Optional[str]
    related_objects: Optional[list[dict[str, Any]]]
    display_order: int
    show_in_nav: bool
    visible_to_roles: Optional[list[str]]
    editable_by_roles: Optional[list[str]]
    is_active: bool
    is_system: bool
    created_by: Optional[str]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# Custom Object Field Schemas
class CustomObjectFieldCreate(BaseModel):
    field_key: str = Field(..., min_length=1, max_length=100)
    field_label: str = Field(..., min_length=1, max_length=255)
    field_type: str = Field(..., description="Field type")
    field_config: Optional[dict[str, Any]] = None
    is_required: bool = False
    is_searchable: bool = False
    is_filterable: bool = True
    is_sortable: bool = True
    default_value: Optional[str] = None
    display_order: int = 0
    placeholder: Optional[str] = None
    help_text: Optional[str] = None


class CustomObjectFieldResponse(BaseModel):
    id: str
    organization_id: str
    object_definition_id: str
    field_key: str
    field_label: str
    field_type: str
    field_config: Optional[dict[str, Any]]
    is_required: bool
    is_searchable: bool
    is_filterable: bool
    is_sortable: bool
    default_value: Optional[str]
    display_order: int
    placeholder: Optional[str]
    help_text: Optional[str]
    is_active: bool
    is_system: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# Custom Object Record Schemas
class CustomObjectRecordCreate(BaseModel):
    data: dict[str, Any]
    record_name: Optional[str] = None
    owner_id: Optional[str] = None


class CustomObjectRecordUpdate(BaseModel):
    data: Optional[dict[str, Any]] = None
    record_name: Optional[str] = None
    owner_id: Optional[str] = None
    is_active: Optional[bool] = None


class CustomObjectRecordResponse(BaseModel):
    id: str
    organization_id: str
    object_definition_id: str
    data: dict[str, Any]
    record_name: Optional[str]
    owner_id: Optional[str]
    is_active: bool
    created_by: Optional[str]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
