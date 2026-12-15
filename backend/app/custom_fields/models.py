"""Custom Fields & Objects models for dynamic field definitions."""

from sqlalchemy import Column, String, Integer, Boolean, DateTime, ForeignKey, Text, JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database import Base


class CustomFieldDefinition(Base):
    """Defines a custom field that can be attached to any entity type."""
    __tablename__ = "custom_field_definitions"

    id = Column(String(36), primary_key=True)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)

    # Field identification
    entity_type = Column(String(50), nullable=False, index=True)  # lead, contact, opportunity, account, etc.
    field_key = Column(String(100), nullable=False)  # unique key for the field
    field_label = Column(String(255), nullable=False)  # display label
    field_type = Column(String(50), nullable=False)  # text, number, date, select, multiselect, boolean, email, phone, url, textarea, richtext

    # Field configuration
    field_config = Column(JSON, nullable=True)  # type-specific config (options for select, validation rules, etc.)
    is_required = Column(Boolean, default=False)
    is_searchable = Column(Boolean, default=False)
    is_filterable = Column(Boolean, default=True)
    is_sortable = Column(Boolean, default=True)
    default_value = Column(Text, nullable=True)

    # Display configuration
    display_order = Column(Integer, default=0)
    placeholder = Column(String(255), nullable=True)
    help_text = Column(Text, nullable=True)

    # Access control
    visible_to_roles = Column(JSON, nullable=True)  # array of role names, null = all roles
    editable_by_roles = Column(JSON, nullable=True)  # array of role names, null = all roles

    # Status
    is_active = Column(Boolean, default=True)
    is_system = Column(Boolean, default=False)  # system fields cannot be deleted

    # Metadata
    created_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # Relationships
    values = relationship("CustomFieldValue", back_populates="field_definition", cascade="all, delete-orphan")

    __table_args__ = (
        # Unique constraint: one field_key per entity_type per organization
        {"sqlite_autoincrement": True},
    )


class CustomFieldValue(Base):
    """Stores actual values for custom fields on entities."""
    __tablename__ = "custom_field_values"

    id = Column(String(36), primary_key=True)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)

    # References
    field_definition_id = Column(String(36), ForeignKey("custom_field_definitions.id", ondelete="CASCADE"), nullable=False, index=True)
    entity_id = Column(String(36), nullable=False, index=True)  # ID of the entity (lead, contact, etc.)
    entity_type = Column(String(50), nullable=False, index=True)  # denormalized for query performance

    # Value storage (JSON to support all field types)
    value = Column(JSON, nullable=True)

    # Metadata
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # Relationships
    field_definition = relationship("app.custom_fields.models.CustomFieldDefinition", back_populates="values")

    __table_args__ = (
        # Unique constraint: one value per field per entity
        {"sqlite_autoincrement": True},
    )


class CustomObjectDefinition(Base):
    """Defines custom objects that can be created by tenants."""
    __tablename__ = "custom_object_definitions"

    id = Column(String(36), primary_key=True)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)

    # Object identification
    object_key = Column(String(100), nullable=False)  # unique key for the object
    object_label = Column(String(255), nullable=False)  # display label
    object_label_plural = Column(String(255), nullable=False)  # plural label

    # Object configuration
    description = Column(Text, nullable=True)
    icon = Column(String(50), nullable=True)  # icon name for UI
    color = Column(String(7), nullable=True)  # hex color for UI

    # Relationships to other objects
    related_objects = Column(JSON, nullable=True)  # array of {object_key, relationship_type, label}

    # Display configuration
    display_order = Column(Integer, default=0)
    show_in_nav = Column(Boolean, default=True)

    # Access control
    visible_to_roles = Column(JSON, nullable=True)
    editable_by_roles = Column(JSON, nullable=True)

    # Status
    is_active = Column(Boolean, default=True)
    is_system = Column(Boolean, default=False)

    # Metadata
    created_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # Relationships
    fields = relationship("CustomObjectField", back_populates="object_definition", cascade="all, delete-orphan")
    records = relationship("CustomObjectRecord", back_populates="object_definition", cascade="all, delete-orphan")

    __table_args__ = (
        # Unique constraint: one object_key per organization
        {"sqlite_autoincrement": True},
    )


class CustomObjectField(Base):
    """Fields specific to a custom object."""
    __tablename__ = "custom_object_fields"

    id = Column(String(36), primary_key=True)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    object_definition_id = Column(String(36), ForeignKey("custom_object_definitions.id", ondelete="CASCADE"), nullable=False, index=True)

    # Field identification
    field_key = Column(String(100), nullable=False)
    field_label = Column(String(255), nullable=False)
    field_type = Column(String(50), nullable=False)

    # Field configuration
    field_config = Column(JSON, nullable=True)
    is_required = Column(Boolean, default=False)
    is_searchable = Column(Boolean, default=False)
    is_filterable = Column(Boolean, default=True)
    is_sortable = Column(Boolean, default=True)
    default_value = Column(Text, nullable=True)

    # Display configuration
    display_order = Column(Integer, default=0)
    placeholder = Column(String(255), nullable=True)
    help_text = Column(Text, nullable=True)

    # Status
    is_active = Column(Boolean, default=True)
    is_system = Column(Boolean, default=False)

    # Metadata
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # Relationships
    object_definition = relationship("CustomObjectDefinition", back_populates="fields")


class CustomObjectRecord(Base):
    """Actual records/instances of custom objects."""
    __tablename__ = "custom_object_records"

    id = Column(String(36), primary_key=True)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    object_definition_id = Column(String(36), ForeignKey("custom_object_definitions.id", ondelete="CASCADE"), nullable=False, index=True)

    # Record data (JSON to support dynamic fields)
    data = Column(JSON, nullable=False, default=dict)

    # System fields
    record_name = Column(String(255), nullable=True)  # primary display field
    owner_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    # Status
    is_active = Column(Boolean, default=True)

    # Metadata
    created_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # Relationships
    object_definition = relationship("CustomObjectDefinition", back_populates="records")


class CustomObjectRelationship(Base):
    """Defines relationships between custom objects and/or standard entities."""
    __tablename__ = "custom_object_relationships"

    id = Column(String(36), primary_key=True)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)

    # Relationship definition
    source_object_type = Column(String(50), nullable=False)  # custom_object, lead, contact, opportunity, etc.
    source_object_id = Column(String(36), nullable=False)  # ID of the source object definition or entity
    target_object_type = Column(String(50), nullable=False)
    target_object_id = Column(String(36), nullable=False)

    # Relationship metadata
    relationship_type = Column(String(50), nullable=False)  # one_to_one, one_to_many, many_to_many
    relationship_label = Column(String(255), nullable=True)

    # Configuration
    is_required = Column(Boolean, default=False)
    cascade_delete = Column(Boolean, default=False)

    # Status
    is_active = Column(Boolean, default=True)

    # Metadata
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
