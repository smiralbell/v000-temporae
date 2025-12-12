"""Initial migration

Revision ID: 001
Revises: 
Create Date: 2024-01-01 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Tenants
    op.create_table(
        'tenants',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('slug', sa.String(100), unique=True, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.Column('settings', postgresql.JSON, default={}, server_default='{}'),
        sa.Column('is_active', sa.Boolean, default=True, server_default='true'),
    )
    op.create_index('idx_tenants_slug', 'tenants', ['slug'])

    # Users
    op.create_table(
        'users',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('tenant_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('tenants.id', ondelete='CASCADE'), nullable=False),
        sa.Column('email', sa.String(255), nullable=False),
        sa.Column('name', sa.String(255)),
        sa.Column('password_hash', sa.String(255)),
        sa.Column('oauth_provider', sa.String(50)),
        sa.Column('oauth_id', sa.String(255)),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.Column('last_login', sa.DateTime(timezone=True)),
        sa.Column('is_active', sa.Boolean, default=True, server_default='true'),
        sa.UniqueConstraint('tenant_id', 'email', name='uq_users_tenant_email'),
    )
    op.create_index('idx_users_tenant_id', 'users', ['tenant_id'])
    op.create_index('idx_users_email', 'users', ['email'])
    op.create_index('idx_users_oauth', 'users', ['oauth_provider', 'oauth_id'])

    # Connectors
    op.create_table(
        'connectors',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('tenant_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('tenants.id', ondelete='CASCADE'), nullable=False),
        sa.Column('type', sa.String(50), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('oauth_token', postgresql.JSON),
        sa.Column('config', postgresql.JSON, default={}, server_default='{}'),
        sa.Column('last_sync_at', sa.DateTime(timezone=True)),
        sa.Column('sync_status', sa.String(50), default='idle', server_default='idle'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.Column('is_active', sa.Boolean, default=True, server_default='true'),
    )
    op.create_index('idx_connectors_tenant_id', 'connectors', ['tenant_id'])
    op.create_index('idx_connectors_type', 'connectors', ['type'])

    # Documents
    op.create_table(
        'documents',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('tenant_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('tenants.id', ondelete='CASCADE'), nullable=False),
        sa.Column('connector_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('connectors.id', ondelete='CASCADE'), nullable=False),
        sa.Column('source_id', sa.String(255), nullable=False),
        sa.Column('source_type', sa.String(50), nullable=False),
        sa.Column('title', sa.String(500)),
        sa.Column('file_path', sa.Text),
        sa.Column('file_url', sa.Text),
        sa.Column('mime_type', sa.String(100)),
        sa.Column('file_size', sa.BigInteger),
        sa.Column('content_hash', sa.String(64)),
        sa.Column('metadata', postgresql.JSON, default={}, server_default='{}'),
        sa.Column('processing_status', sa.String(50), default='pending', server_default='pending'),
        sa.Column('processed_at', sa.DateTime(timezone=True)),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.UniqueConstraint('tenant_id', 'connector_id', 'source_id', name='uq_documents_source'),
    )
    op.create_index('idx_documents_tenant_id', 'documents', ['tenant_id'])
    op.create_index('idx_documents_connector_id', 'documents', ['connector_id'])
    op.create_index('idx_documents_source', 'documents', ['source_type', 'source_id'])
    op.create_index('idx_documents_status', 'documents', ['processing_status'])
    op.create_index('idx_documents_content_hash', 'documents', ['content_hash'])

    # Document ACL
    op.create_table(
        'document_acl',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('document_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('documents.id', ondelete='CASCADE'), nullable=False),
        sa.Column('tenant_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('tenants.id', ondelete='CASCADE'), nullable=False),
        sa.Column('acl_type', sa.String(50), nullable=False),
        sa.Column('acl_id', sa.String(255), nullable=False),
        sa.Column('permission', sa.String(50), default='read', server_default='read'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint('document_id', 'acl_type', 'acl_id', name='uq_document_acl'),
    )
    op.create_index('idx_document_acl_document_id', 'document_acl', ['document_id'])
    op.create_index('idx_document_acl_tenant_id', 'document_acl', ['tenant_id'])
    op.create_index('idx_document_acl_lookup', 'document_acl', ['acl_type', 'acl_id'])

    # Chunks
    op.create_table(
        'chunks',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('tenant_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('tenants.id', ondelete='CASCADE'), nullable=False),
        sa.Column('document_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('documents.id', ondelete='CASCADE'), nullable=False),
        sa.Column('chunk_index', sa.Integer, nullable=False),
        sa.Column('content', sa.Text, nullable=False),
        sa.Column('content_hash', sa.String(64)),
        sa.Column('chunk_type', sa.String(50)),
        sa.Column('metadata', postgresql.JSON, default={}, server_default='{}'),
        sa.Column('embedding_provider', sa.String(50)),
        sa.Column('embedding_model', sa.String(100)),
        sa.Column('has_embedding', sa.Boolean, default=False, server_default='false'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.UniqueConstraint('document_id', 'chunk_index', name='uq_chunks_document_index'),
    )
    op.create_index('idx_chunks_tenant_id', 'chunks', ['tenant_id'])
    op.create_index('idx_chunks_document_id', 'chunks', ['document_id'])
    op.create_index('idx_chunks_content_hash', 'chunks', ['content_hash'])
    op.create_index('idx_chunks_has_embedding', 'chunks', ['has_embedding'])

    # Sync Logs
    op.create_table(
        'sync_logs',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('tenant_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('tenants.id', ondelete='CASCADE'), nullable=False),
        sa.Column('connector_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('connectors.id', ondelete='CASCADE'), nullable=False),
        sa.Column('sync_type', sa.String(50), nullable=False),
        sa.Column('status', sa.String(50), nullable=False),
        sa.Column('documents_found', sa.Integer, default=0, server_default='0'),
        sa.Column('documents_created', sa.Integer, default=0, server_default='0'),
        sa.Column('documents_updated', sa.Integer, default=0, server_default='0'),
        sa.Column('documents_deleted', sa.Integer, default=0, server_default='0'),
        sa.Column('error_message', sa.Text),
        sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('completed_at', sa.DateTime(timezone=True)),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index('idx_sync_logs_tenant_id', 'sync_logs', ['tenant_id'])
    op.create_index('idx_sync_logs_connector_id', 'sync_logs', ['connector_id'])
    op.create_index('idx_sync_logs_status', 'sync_logs', ['status'])

    # Jobs
    op.create_table(
        'jobs',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('tenant_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('tenants.id', ondelete='CASCADE'), nullable=False),
        sa.Column('document_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('documents.id', ondelete='CASCADE'), nullable=False),
        sa.Column('job_type', sa.String(50), nullable=False),
        sa.Column('status', sa.String(50), nullable=False, default='pending', server_default='pending'),
        sa.Column('current_step', sa.String(50)),
        sa.Column('error_message', sa.Text),
        sa.Column('retry_count', sa.Integer, default=0, server_default='0'),
        sa.Column('max_retries', sa.Integer, default=3, server_default='3'),
        sa.Column('started_at', sa.DateTime(timezone=True)),
        sa.Column('completed_at', sa.DateTime(timezone=True)),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now()),
    )
    op.create_index('idx_jobs_tenant_id', 'jobs', ['tenant_id'])
    op.create_index('idx_jobs_document_id', 'jobs', ['document_id'])
    op.create_index('idx_jobs_status', 'jobs', ['status'])
    op.create_index('idx_jobs_created_at', 'jobs', ['created_at'])

    # Embeddings Provider Settings
    op.create_table(
        'embeddings_provider_settings',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('tenant_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('tenants.id', ondelete='CASCADE'), nullable=False),
        sa.Column('provider', sa.String(50), nullable=False),
        sa.Column('model', sa.String(100), nullable=False),
        sa.Column('api_key_encrypted', sa.Text),
        sa.Column('api_endpoint', sa.Text),
        sa.Column('config', postgresql.JSON, default={}, server_default='{}'),
        sa.Column('is_active', sa.Boolean, default=True, server_default='true'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.UniqueConstraint('tenant_id', 'provider', 'model', name='uq_embeddings_provider'),
    )
    op.create_index('idx_embeddings_provider_tenant_id', 'embeddings_provider_settings', ['tenant_id'])
    op.create_index('idx_embeddings_provider_active', 'embeddings_provider_settings', ['tenant_id', 'is_active'])


def downgrade() -> None:
    op.drop_table('embeddings_provider_settings')
    op.drop_table('jobs')
    op.drop_table('sync_logs')
    op.drop_table('chunks')
    op.drop_table('document_acl')
    op.drop_table('documents')
    op.drop_table('connectors')
    op.drop_table('users')
    op.drop_table('tenants')

