"""add_company_settings_table

Revision ID: 012
Revises: 011
Create Date: 2025-01-XX 00:00:00.000000

Crear tabla company_settings para información de empresa necesaria para análisis
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "012"
down_revision = "011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Tabla company_settings
    op.create_table(
        "company_settings",
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("objetivo", sa.Text(), nullable=False),
        sa.Column("departamentos", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("num_empleados", sa.Integer(), nullable=False),
        sa.Column("sector", sa.String(255), nullable=True),
        sa.Column("pais", sa.String(100), nullable=True),
        sa.Column("tamano_empresa", sa.String(50), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
    )
    op.create_index(
        "idx_company_settings_tenant_id",
        "company_settings",
        ["tenant_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("idx_company_settings_tenant_id", table_name="company_settings")
    op.drop_table("company_settings")
