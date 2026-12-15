"""Custom Fields & Objects tables

Revision ID: 0065_custom_fields_objects
Revises: 0064_user_behavior_analytics
Create Date: 2024-12-22 14:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0065_custom_fields_objects'
down_revision: Union[str, None] = '0064_user_behavior_analytics'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Custom Field Definitions table
    op.create_table(
        'custom_field_definitions',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('entity_type', sa.String(length=50), nullable=False),
        sa.Column('field_key', sa.String(length=100), nullable=False),
        sa.Column('field_label', sa.String(length=255), nullable=False),
        sa.Column('field_type', sa.String(length=50), nullable=False),
        sa.Column('field_config', sa.JSON(), nullable=True),
        sa.Column('is_required', sa.Boolean(), nullable=True),
        sa.Column('is_searchable', sa.Boolean(), nullable=True),
        sa.Column('is_filterable', sa.Boolean(), nullable=True),
        sa.Column('is_sortable', sa.Boolean(), nullable=True),
        sa.Column('default_value', sa.Text(), nullable=True),
        sa.Column('display_order', sa.Integer(), nullable=True),
        sa.Column('placeholder', sa.String(length=255), nullable=True),
        sa.Column('help_text', sa.Text(), nullable=True),
        sa.Column('visible_to_roles', sa.JSON(), nullable=True),
        sa.Column('editable_by_roles', sa.JSON(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=True),
        sa.Column('is_system', sa.Boolean(), nullable=True),
        sa.Column('created_by', sa.String(length=36), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_custom_field_definitions_organization_id'), 'custom_field_definitions', ['organization_id'], unique=False)
    op.create_index(op.f('ix_custom_field_definitions_entity_type'), 'custom_field_definitions', ['entity_type'], unique=False)

    # Custom Field Values table
    op.create_table(
        'custom_field_values',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('field_definition_id', sa.String(length=36), nullable=False),
        sa.Column('entity_id', sa.String(length=36), nullable=False),
        sa.Column('entity_type', sa.String(length=50), nullable=False),
        sa.Column('value', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['field_definition_id'], ['custom_field_definitions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_custom_field_values_organization_id'), 'custom_field_values', ['organization_id'], unique=False)
    op.create_index(op.f('ix_custom_field_values_field_definition_id'), 'custom_field_values', ['field_definition_id'], unique=False)
    op.create_index(op.f('ix_custom_field_values_entity_id'), 'custom_field_values', ['entity_id'], unique=False)
    op.create_index(op.f('ix_custom_field_values_entity_type'), 'custom_field_values', ['entity_type'], unique=False)

    # Custom Object Definitions table
    op.create_table(
        'custom_object_definitions',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('object_key', sa.String(length=100), nullable=False),
        sa.Column('object_label', sa.String(length=255), nullable=False),
        sa.Column('object_label_plural', sa.String(length=255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('icon', sa.String(length=50), nullable=True),
        sa.Column('color', sa.String(length=7), nullable=True),
        sa.Column('related_objects', sa.JSON(), nullable=True),
        sa.Column('display_order', sa.Integer(), nullable=True),
        sa.Column('show_in_nav', sa.Boolean(), nullable=True),
        sa.Column('visible_to_roles', sa.JSON(), nullable=True),
        sa.Column('editable_by_roles', sa.JSON(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=True),
        sa.Column('is_system', sa.Boolean(), nullable=True),
        sa.Column('created_by', sa.String(length=36), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_custom_object_definitions_organization_id'), 'custom_object_definitions', ['organization_id'], unique=False)

    # Custom Object Fields table
    op.create_table(
        'custom_object_fields',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('object_definition_id', sa.String(length=36), nullable=False),
        sa.Column('field_key', sa.String(length=100), nullable=False),
        sa.Column('field_label', sa.String(length=255), nullable=False),
        sa.Column('field_type', sa.String(length=50), nullable=False),
        sa.Column('field_config', sa.JSON(), nullable=True),
        sa.Column('is_required', sa.Boolean(), nullable=True),
        sa.Column('is_searchable', sa.Boolean(), nullable=True),
        sa.Column('is_filterable', sa.Boolean(), nullable=True),
        sa.Column('is_sortable', sa.Boolean(), nullable=True),
        sa.Column('default_value', sa.Text(), nullable=True),
        sa.Column('display_order', sa.Integer(), nullable=True),
        sa.Column('placeholder', sa.String(length=255), nullable=True),
        sa.Column('help_text', sa.Text(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=True),
        sa.Column('is_system', sa.Boolean(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['object_definition_id'], ['custom_object_definitions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_custom_object_fields_organization_id'), 'custom_object_fields', ['organization_id'], unique=False)
    op.create_index(op.f('ix_custom_object_fields_object_definition_id'), 'custom_object_fields', ['object_definition_id'], unique=False)

    # Custom Object Records table
    op.create_table(
        'custom_object_records',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('object_definition_id', sa.String(length=36), nullable=False),
        sa.Column('data', sa.JSON(), nullable=False),
        sa.Column('record_name', sa.String(length=255), nullable=True),
        sa.Column('owner_id', sa.String(length=36), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=True),
        sa.Column('created_by', sa.String(length=36), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['object_definition_id'], ['custom_object_definitions.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['owner_id'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_custom_object_records_organization_id'), 'custom_object_records', ['organization_id'], unique=False)
    op.create_index(op.f('ix_custom_object_records_object_definition_id'), 'custom_object_records', ['object_definition_id'], unique=False)

    # Custom Object Relationships table
    op.create_table(
        'custom_object_relationships',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('source_object_type', sa.String(length=50), nullable=False),
        sa.Column('source_object_id', sa.String(length=36), nullable=False),
        sa.Column('target_object_type', sa.String(length=50), nullable=False),
        sa.Column('target_object_id', sa.String(length=36), nullable=False),
        sa.Column('relationship_type', sa.String(length=50), nullable=False),
        sa.Column('relationship_label', sa.String(length=255), nullable=True),
        sa.Column('is_required', sa.Boolean(), nullable=True),
        sa.Column('cascade_delete', sa.Boolean(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_custom_object_relationships_organization_id'), 'custom_object_relationships', ['organization_id'], unique=False)


def downgrade() -> None:
    op.drop_table('custom_object_relationships')
    op.drop_table('custom_object_records')
    op.drop_table('custom_object_fields')
    op.drop_table('custom_object_definitions')
    op.drop_table('custom_field_values')
    op.drop_table('custom_field_definitions')
