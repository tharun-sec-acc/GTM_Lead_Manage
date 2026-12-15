"""Custom Fields & Objects service layer."""

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import select, func, and_
from sqlalchemy.orm import Session, joinedload

from app.custom_fields.models import (
    CustomFieldDefinition,
    CustomFieldValue,
    CustomObjectDefinition,
    CustomObjectField,
    CustomObjectRecord,
    CustomObjectRelationship,
)
from app.custom_fields.schemas import (
    CustomFieldDefinitionCreate,
    CustomFieldDefinitionUpdate,
    CustomObjectDefinitionCreate,
    CustomObjectDefinitionUpdate,
    CustomObjectFieldCreate,
    CustomObjectRecordCreate,
    CustomObjectRecordUpdate,
)


def generate_id() -> str:
    return str(uuid.uuid4())


# Custom Field Definition Operations
def create_custom_field_definition(
    db: Session,
    org_id: str,
    user_id: str,
    data: CustomFieldDefinitionCreate,
) -> CustomFieldDefinition:
    """Create a new custom field definition."""
    # Check for duplicate field_key in same entity_type
    existing = db.scalar(
        select(CustomFieldDefinition).where(
            and_(
                CustomFieldDefinition.organization_id == org_id,
                CustomFieldDefinition.entity_type == data.entity_type,
                CustomFieldDefinition.field_key == data.field_key,
            )
        )
    )
    if existing:
        raise ValueError(f"Field key '{data.field_key}' already exists for entity type '{data.entity_type}'")

    field = CustomFieldDefinition(
        id=generate_id(),
        organization_id=org_id,
        entity_type=data.entity_type,
        field_key=data.field_key,
        field_label=data.field_label,
        field_type=data.field_type,
        field_config=data.field_config,
        is_required=data.is_required,
        is_searchable=data.is_searchable,
        is_filterable=data.is_filterable,
        is_sortable=data.is_sortable,
        default_value=data.default_value,
        display_order=data.display_order,
        placeholder=data.placeholder,
        help_text=data.help_text,
        visible_to_roles=data.visible_to_roles,
        editable_by_roles=data.editable_by_roles,
        is_active=True,
        is_system=False,
        created_by=user_id,
    )

    db.add(field)
    db.commit()
    db.refresh(field)
    return field


def get_custom_field_definition(
    db: Session,
    org_id: str,
    field_id: str,
) -> Optional[CustomFieldDefinition]:
    """Get a custom field definition by ID."""
    return db.scalar(
        select(CustomFieldDefinition).where(
            and_(
                CustomFieldDefinition.id == field_id,
                CustomFieldDefinition.organization_id == org_id,
            )
        )
    )


def list_custom_field_definitions(
    db: Session,
    org_id: str,
    entity_type: Optional[str] = None,
    is_active: Optional[bool] = None,
) -> list[CustomFieldDefinition]:
    """List custom field definitions for an organization."""
    query = select(CustomFieldDefinition).where(
        CustomFieldDefinition.organization_id == org_id
    )

    if entity_type:
        query = query.where(CustomFieldDefinition.entity_type == entity_type)

    if is_active is not None:
        query = query.where(CustomFieldDefinition.is_active == is_active)

    query = query.order_by(CustomFieldDefinition.display_order, CustomFieldDefinition.field_label)

    return list(db.scalars(query).all())


def update_custom_field_definition(
    db: Session,
    org_id: str,
    field_id: str,
    data: CustomFieldDefinitionUpdate,
) -> CustomFieldDefinition:
    """Update a custom field definition."""
    field = get_custom_field_definition(db, org_id, field_id)
    if not field:
        raise ValueError("Custom field definition not found")

    if field.is_system:
        # System fields have limited updatability
        allowed_fields = {"field_label", "help_text", "display_order", "is_active"}
        update_data = data.dict(exclude_unset=True)
        for key, value in update_data.items():
            if key in allowed_fields:
                setattr(field, key, value)
    else:
        update_data = data.dict(exclude_unset=True)
        for key, value in update_data.items():
            setattr(field, key, value)

    field.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(field)
    return field


def delete_custom_field_definition(
    db: Session,
    org_id: str,
    field_id: str,
) -> bool:
    """Delete a custom field definition."""
    field = get_custom_field_definition(db, org_id, field_id)
    if not field:
        raise ValueError("Custom field definition not found")

    if field.is_system:
        raise ValueError("Cannot delete system fields")

    db.delete(field)
    db.commit()
    return True


# Custom Field Value Operations
def set_custom_field_value(
    db: Session,
    org_id: str,
    field_definition_id: str,
    entity_id: str,
    entity_type: str,
    value: Any,
) -> CustomFieldValue:
    """Set a custom field value for an entity."""
    # Verify field definition exists and belongs to org
    field_def = get_custom_field_definition(db, org_id, field_definition_id)
    if not field_def:
        raise ValueError("Custom field definition not found")

    # Check if value already exists
    existing = db.scalar(
        select(CustomFieldValue).where(
            and_(
                CustomFieldValue.field_definition_id == field_definition_id,
                CustomFieldValue.entity_id == entity_id,
                CustomFieldValue.entity_type == entity_type,
            )
        )
    )

    if existing:
        existing.value = value
        existing.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(existing)
        return existing
    else:
        field_value = CustomFieldValue(
            id=generate_id(),
            organization_id=org_id,
            field_definition_id=field_definition_id,
            entity_id=entity_id,
            entity_type=entity_type,
            value=value,
        )
        db.add(field_value)
        db.commit()
        db.refresh(field_value)
        return field_value


def get_custom_field_values(
    db: Session,
    org_id: str,
    entity_id: str,
    entity_type: str,
) -> list[CustomFieldValue]:
    """Get all custom field values for an entity."""
    return list(
        db.scalars(
            select(CustomFieldValue)
            .where(
                and_(
                    CustomFieldValue.organization_id == org_id,
                    CustomFieldValue.entity_id == entity_id,
                    CustomFieldValue.entity_type == entity_type,
                )
            )
            .options(joinedload(CustomFieldValue.field_definition))
        ).all()
    )


def get_custom_field_value(
    db: Session,
    org_id: str,
    field_definition_id: str,
    entity_id: str,
    entity_type: str,
) -> Optional[CustomFieldValue]:
    """Get a specific custom field value."""
    return db.scalar(
        select(CustomFieldValue).where(
            and_(
                CustomFieldValue.organization_id == org_id,
                CustomFieldValue.field_definition_id == field_definition_id,
                CustomFieldValue.entity_id == entity_id,
                CustomFieldValue.entity_type == entity_type,
            )
        )
    )


def delete_custom_field_value(
    db: Session,
    org_id: str,
    field_definition_id: str,
    entity_id: str,
    entity_type: str,
) -> bool:
    """Delete a custom field value."""
    value = get_custom_field_value(db, org_id, field_definition_id, entity_id, entity_type)
    if value:
        db.delete(value)
        db.commit()
        return True
    return False


# Custom Object Definition Operations
def create_custom_object_definition(
    db: Session,
    org_id: str,
    user_id: str,
    data: CustomObjectDefinitionCreate,
) -> CustomObjectDefinition:
    """Create a new custom object definition."""
    # Check for duplicate object_key
    existing = db.scalar(
        select(CustomObjectDefinition).where(
            and_(
                CustomObjectDefinition.organization_id == org_id,
                CustomObjectDefinition.object_key == data.object_key,
            )
        )
    )
    if existing:
        raise ValueError(f"Object key '{data.object_key}' already exists")

    obj_def = CustomObjectDefinition(
        id=generate_id(),
        organization_id=org_id,
        object_key=data.object_key,
        object_label=data.object_label,
        object_label_plural=data.object_label_plural,
        description=data.description,
        icon=data.icon,
        color=data.color,
        related_objects=data.related_objects,
        display_order=data.display_order,
        show_in_nav=data.show_in_nav,
        visible_to_roles=data.visible_to_roles,
        editable_by_roles=data.editable_by_roles,
        is_active=True,
        is_system=False,
        created_by=user_id,
    )

    db.add(obj_def)
    db.commit()
    db.refresh(obj_def)
    return obj_def


def get_custom_object_definition(
    db: Session,
    org_id: str,
    object_id: str,
) -> Optional[CustomObjectDefinition]:
    """Get a custom object definition by ID."""
    return db.scalar(
        select(CustomObjectDefinition)
        .where(
            and_(
                CustomObjectDefinition.id == object_id,
                CustomObjectDefinition.organization_id == org_id,
            )
        )
        .options(joinedload(CustomObjectDefinition.fields))
    )


def list_custom_object_definitions(
    db: Session,
    org_id: str,
    is_active: Optional[bool] = None,
    show_in_nav: Optional[bool] = None,
) -> list[CustomObjectDefinition]:
    """List custom object definitions for an organization."""
    query = select(CustomObjectDefinition).where(
        CustomObjectDefinition.organization_id == org_id
    )

    if is_active is not None:
        query = query.where(CustomObjectDefinition.is_active == is_active)

    if show_in_nav is not None:
        query = query.where(CustomObjectDefinition.show_in_nav == show_in_nav)

    query = query.order_by(CustomObjectDefinition.display_order, CustomObjectDefinition.object_label)

    return list(db.scalars(query).all())


def update_custom_object_definition(
    db: Session,
    org_id: str,
    object_id: str,
    data: CustomObjectDefinitionUpdate,
) -> CustomObjectDefinition:
    """Update a custom object definition."""
    obj_def = get_custom_object_definition(db, org_id, object_id)
    if not obj_def:
        raise ValueError("Custom object definition not found")

    if obj_def.is_system:
        allowed_fields = {"object_label", "object_label_plural", "description", "icon", "color", "display_order", "show_in_nav", "is_active"}
        update_data = data.dict(exclude_unset=True)
        for key, value in update_data.items():
            if key in allowed_fields:
                setattr(obj_def, key, value)
    else:
        update_data = data.dict(exclude_unset=True)
        for key, value in update_data.items():
            setattr(obj_def, key, value)

    obj_def.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(obj_def)
    return obj_def


def delete_custom_object_definition(
    db: Session,
    org_id: str,
    object_id: str,
) -> bool:
    """Delete a custom object definition."""
    obj_def = get_custom_object_definition(db, org_id, object_id)
    if not obj_def:
        raise ValueError("Custom object definition not found")

    if obj_def.is_system:
        raise ValueError("Cannot delete system objects")

    db.delete(obj_def)
    db.commit()
    return True


# Custom Object Field Operations
def create_custom_object_field(
    db: Session,
    org_id: str,
    object_definition_id: str,
    data: CustomObjectFieldCreate,
) -> CustomObjectField:
    """Create a new field for a custom object."""
    # Verify object definition exists
    obj_def = get_custom_object_definition(db, org_id, object_definition_id)
    if not obj_def:
        raise ValueError("Custom object definition not found")

    # Check for duplicate field_key
    existing = db.scalar(
        select(CustomObjectField).where(
            and_(
                CustomObjectField.object_definition_id == object_definition_id,
                CustomObjectField.field_key == data.field_key,
            )
        )
    )
    if existing:
        raise ValueError(f"Field key '{data.field_key}' already exists for this object")

    field = CustomObjectField(
        id=generate_id(),
        organization_id=org_id,
        object_definition_id=object_definition_id,
        field_key=data.field_key,
        field_label=data.field_label,
        field_type=data.field_type,
        field_config=data.field_config,
        is_required=data.is_required,
        is_searchable=data.is_searchable,
        is_filterable=data.is_filterable,
        is_sortable=data.is_sortable,
        default_value=data.default_value,
        display_order=data.display_order,
        placeholder=data.placeholder,
        help_text=data.help_text,
        is_active=True,
        is_system=False,
    )

    db.add(field)
    db.commit()
    db.refresh(field)
    return field


def list_custom_object_fields(
    db: Session,
    org_id: str,
    object_definition_id: str,
    is_active: Optional[bool] = None,
) -> list[CustomObjectField]:
    """List fields for a custom object."""
    query = select(CustomObjectField).where(
        and_(
            CustomObjectField.organization_id == org_id,
            CustomObjectField.object_definition_id == object_definition_id,
        )
    )

    if is_active is not None:
        query = query.where(CustomObjectField.is_active == is_active)

    query = query.order_by(CustomObjectField.display_order, CustomObjectField.field_label)

    return list(db.scalars(query).all())


# Custom Object Record Operations
def create_custom_object_record(
    db: Session,
    org_id: str,
    user_id: str,
    object_definition_id: str,
    data: CustomObjectRecordCreate,
) -> CustomObjectRecord:
    """Create a new record for a custom object."""
    # Verify object definition exists
    obj_def = get_custom_object_definition(db, org_id, object_definition_id)
    if not obj_def:
        raise ValueError("Custom object definition not found")

    record = CustomObjectRecord(
        id=generate_id(),
        organization_id=org_id,
        object_definition_id=object_definition_id,
        data=data.data,
        record_name=data.record_name,
        owner_id=data.owner_id,
        is_active=True,
        created_by=user_id,
    )

    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def get_custom_object_record(
    db: Session,
    org_id: str,
    record_id: str,
) -> Optional[CustomObjectRecord]:
    """Get a custom object record by ID."""
    return db.scalar(
        select(CustomObjectRecord)
        .where(
            and_(
                CustomObjectRecord.id == record_id,
                CustomObjectRecord.organization_id == org_id,
            )
        )
        .options(joinedload(CustomObjectRecord.object_definition))
    )


def list_custom_object_records(
    db: Session,
    org_id: str,
    object_definition_id: str,
    is_active: Optional[bool] = None,
    owner_id: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> list[CustomObjectRecord]:
    """List records for a custom object."""
    query = select(CustomObjectRecord).where(
        and_(
            CustomObjectRecord.organization_id == org_id,
            CustomObjectRecord.object_definition_id == object_definition_id,
        )
    )

    if is_active is not None:
        query = query.where(CustomObjectRecord.is_active == is_active)

    if owner_id:
        query = query.where(CustomObjectRecord.owner_id == owner_id)

    query = query.order_by(CustomObjectRecord.created_at.desc())
    query = query.limit(limit).offset(offset)

    return list(db.scalars(query).all())


def update_custom_object_record(
    db: Session,
    org_id: str,
    record_id: str,
    data: CustomObjectRecordUpdate,
) -> CustomObjectRecord:
    """Update a custom object record."""
    record = get_custom_object_record(db, org_id, record_id)
    if not record:
        raise ValueError("Custom object record not found")

    update_data = data.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(record, key, value)

    record.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(record)
    return record


def delete_custom_object_record(
    db: Session,
    org_id: str,
    record_id: str,
) -> bool:
    """Delete a custom object record."""
    record = get_custom_object_record(db, org_id, record_id)
    if not record:
        raise ValueError("Custom object record not found")

    db.delete(record)
    db.commit()
    return True
