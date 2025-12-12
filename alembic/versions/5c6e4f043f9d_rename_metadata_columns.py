"""rename_metadata_columns

Revision ID: 5c6e4f043f9d
Revises: 001
Create Date: 2025-11-19 14:37:51.343984

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision = '5c6e4f043f9d'
down_revision = '001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Renombrar columna 'metadata' a 'document_metadata' en tabla 'documents'
    op.alter_column('documents', 'metadata', new_column_name='document_metadata', existing_type=postgresql.JSON)
    
    # Renombrar columna 'metadata' a 'chunk_metadata' en tabla 'chunks'
    op.alter_column('chunks', 'metadata', new_column_name='chunk_metadata', existing_type=postgresql.JSON)


def downgrade() -> None:
    # Revertir: renombrar 'document_metadata' a 'metadata' en tabla 'documents'
    op.alter_column('documents', 'document_metadata', new_column_name='metadata', existing_type=postgresql.JSON)
    
    # Revertir: renombrar 'chunk_metadata' a 'metadata' en tabla 'chunks'
    op.alter_column('chunks', 'chunk_metadata', new_column_name='metadata', existing_type=postgresql.JSON)

