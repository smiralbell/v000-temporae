"""add_connector_sync_log

Revision ID: 009
Revises: 008
Create Date: 2025-01-XX 00:00:00.000000

FASE 2: Crear tabla connector_sync_logs para tracking de sincronizaciones
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '009'
down_revision = '008'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Crear tabla connector_sync_logs
    op.create_table(
        'connector_sync_logs',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('tenant_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('tenants.id', ondelete='CASCADE'), nullable=False),
        sa.Column('connector_type', sa.String(50), nullable=False),
        sa.Column('connector_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('connectors.id', ondelete='CASCADE'), nullable=True),
        sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('success_count', sa.Integer(), server_default='0', nullable=False),
        sa.Column('error_count', sa.Integer(), server_default='0', nullable=False),
        sa.Column('errors', postgresql.JSON, server_default='[]', nullable=False),
        sa.Column('status', sa.String(20), server_default='running', nullable=False),
        sa.Column('metadata', postgresql.JSON, server_default='{}', nullable=False),  # Nombre SQL: "metadata" (atributo Python: sync_metadata)
    )
    
    # Crear índices
    op.create_index('idx_connector_sync_logs_tenant_id', 'connector_sync_logs', ['tenant_id'])
    op.create_index('idx_connector_sync_logs_connector_type', 'connector_sync_logs', ['connector_type'])
    op.create_index('idx_connector_sync_logs_connector_id', 'connector_sync_logs', ['connector_id'])
    op.create_index('idx_connector_sync_logs_started_at', 'connector_sync_logs', ['started_at'])
    op.create_index('idx_connector_sync_logs_status', 'connector_sync_logs', ['status'])
    op.create_index('idx_connector_sync_logs_tenant_type', 'connector_sync_logs', ['tenant_id', 'connector_type'])


def downgrade() -> None:
    # Eliminar índices
    op.drop_index('idx_connector_sync_logs_tenant_type', table_name='connector_sync_logs')
    op.drop_index('idx_connector_sync_logs_status', table_name='connector_sync_logs')
    op.drop_index('idx_connector_sync_logs_started_at', table_name='connector_sync_logs')
    op.drop_index('idx_connector_sync_logs_connector_id', table_name='connector_sync_logs')
    op.drop_index('idx_connector_sync_logs_connector_type', table_name='connector_sync_logs')
    op.drop_index('idx_connector_sync_logs_tenant_id', table_name='connector_sync_logs')
    
    # Eliminar tabla
    op.drop_table('connector_sync_logs')
