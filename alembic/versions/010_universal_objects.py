"""create_universal_objects_tables

Revision ID: 010
Revises: 009
Create Date: 2025-12-01 00:00:00.000000

FASE 3: Crear tablas universales para DOCUMENT/MESSAGE/RECORD/EVENT
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "010"
down_revision = "009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Tabla universal_documents
    op.create_table(
        "universal_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("external_id", sa.String(255), nullable=False),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("status_general", sa.String(50), nullable=True),
        sa.Column("title", sa.String(500), nullable=True),
        sa.Column("filename", sa.String(500), nullable=True),
        sa.Column("extension", sa.String(20), nullable=True),
        sa.Column("content_type", sa.String(50), nullable=True),
        sa.Column("owner", sa.String(255), nullable=True),
        sa.Column("created_at_source", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at_source", sa.DateTime(timezone=True), nullable=True),
        sa.Column("language", sa.String(10), nullable=True),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("word_count", sa.Integer(), nullable=True),
        sa.Column("location_path", sa.Text(), nullable=True),
        sa.Column("location_folder", sa.String(255), nullable=True),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("idx_universal_documents_tenant_id", "universal_documents", ["tenant_id"], unique=False)
    op.create_index("idx_universal_documents_tenant_owner", "universal_documents", ["tenant_id", "owner"], unique=False)
    op.create_index(
        "idx_universal_documents_tenant_created_source",
        "universal_documents",
        ["tenant_id", "created_at_source"],
        unique=False,
    )
    op.create_index(
        "idx_universal_documents_status",
        "universal_documents",
        ["tenant_id", "status_general"],
        unique=False,
    )

    # Tabla universal_messages
    op.create_table(
        "universal_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("external_id", sa.String(255), nullable=False),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("status_general", sa.String(50), nullable=True),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sender", sa.String(255), nullable=True),
        sa.Column("subject", sa.String(500), nullable=True),
        sa.Column("thread_id", sa.String(255), nullable=True),
        sa.Column("channel_type", sa.String(50), nullable=True),
        sa.Column("channel_id", sa.String(255), nullable=True),
        sa.Column("channel_name", sa.String(255), nullable=True),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("idx_universal_messages_tenant_id", "universal_messages", ["tenant_id"], unique=False)
    op.create_index("idx_universal_messages_tenant_sender", "universal_messages", ["tenant_id", "sender"], unique=False)
    op.create_index("idx_universal_messages_tenant_thread", "universal_messages", ["tenant_id", "thread_id"], unique=False)
    op.create_index("idx_universal_messages_tenant_timestamp", "universal_messages", ["tenant_id", "timestamp"], unique=False)
    op.create_index("idx_universal_messages_status", "universal_messages", ["tenant_id", "status_general"], unique=False)

    # Tabla universal_records
    op.create_table(
        "universal_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("external_id", sa.String(255), nullable=False),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("status_general", sa.String(50), nullable=True),
        sa.Column("entity", sa.String(50), nullable=True),
        sa.Column("title", sa.String(500), nullable=True),
        sa.Column("status", sa.String(100), nullable=True),
        sa.Column("stage", sa.String(100), nullable=True),
        sa.Column("priority", sa.String(20), nullable=True),
        sa.Column("owner", sa.String(255), nullable=True),
        sa.Column("amount", sa.Integer(), nullable=True),
        sa.Column("customer", sa.String(255), nullable=True),
        sa.Column("project", sa.String(255), nullable=True),
        sa.Column("created_at_source", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at_source", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at_source", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deadline", sa.DateTime(timezone=True), nullable=True),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("idx_universal_records_tenant_id", "universal_records", ["tenant_id"], unique=False)
    op.create_index(
        "idx_universal_records_tenant_entity_status",
        "universal_records",
        ["tenant_id", "entity", "status"],
        unique=False,
    )
    op.create_index("idx_universal_records_tenant_owner", "universal_records", ["tenant_id", "owner"], unique=False)
    op.create_index("idx_universal_records_status", "universal_records", ["tenant_id", "status_general"], unique=False)

    # Tabla universal_events
    op.create_table(
        "universal_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("external_id", sa.String(255), nullable=False),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("status_general", sa.String(50), nullable=True),
        sa.Column("title", sa.String(500), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("all_day", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("calendar", sa.String(255), nullable=True),
        sa.Column("color", sa.String(50), nullable=True),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("idx_universal_events_tenant_id", "universal_events", ["tenant_id"], unique=False)
    op.create_index("idx_universal_events_tenant_start_at", "universal_events", ["tenant_id", "start_at"], unique=False)
    op.create_index(
        "idx_universal_events_tenant_calendar_start",
        "universal_events",
        ["tenant_id", "calendar", "start_at"],
        unique=False,
    )
    op.create_index("idx_universal_events_status", "universal_events", ["tenant_id", "status_general"], unique=False)



def downgrade() -> None:
    op.drop_index("idx_universal_events_status", table_name="universal_events")
    op.drop_index("idx_universal_events_tenant_calendar_start", table_name="universal_events")
    op.drop_index("idx_universal_events_tenant_start_at", table_name="universal_events")
    op.drop_index("idx_universal_events_tenant_id", table_name="universal_events")
    op.drop_table("universal_events")

    op.drop_index("idx_universal_records_status", table_name="universal_records")
    op.drop_index("idx_universal_records_tenant_owner", table_name="universal_records")
    op.drop_index("idx_universal_records_tenant_entity_status", table_name="universal_records")
    op.drop_index("idx_universal_records_tenant_id", table_name="universal_records")
    op.drop_table("universal_records")

    op.drop_index("idx_universal_messages_status", table_name="universal_messages")
    op.drop_index("idx_universal_messages_tenant_timestamp", table_name="universal_messages")
    op.drop_index("idx_universal_messages_tenant_thread", table_name="universal_messages")
    op.drop_index("idx_universal_messages_tenant_sender", table_name="universal_messages")
    op.drop_index("idx_universal_messages_tenant_id", table_name="universal_messages")
    op.drop_table("universal_messages")

    op.drop_index("idx_universal_documents_status", table_name="universal_documents")
    op.drop_index("idx_universal_documents_tenant_created_source", table_name="universal_documents")
    op.drop_index("idx_universal_documents_tenant_owner", table_name="universal_documents")
    op.drop_index("idx_universal_documents_tenant_id", table_name="universal_documents")
    op.drop_table("universal_documents")
