"""add_fase2_fields_to_documents

Revision ID: 008
Revises: 007
Create Date: 2025-01-XX 00:00:00.000000

FASE 2: Añadir campos adicionales para conectores Google
"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = '008'
down_revision = '007'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Añadir campos adicionales a tabla documents
    # Usar execute para poder usar IF NOT EXISTS
    from sqlalchemy import text
    
    # Verificar y crear columnas solo si no existen
    op.execute(text("""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'documents' AND column_name = 'file_type') THEN
                ALTER TABLE documents ADD COLUMN file_type VARCHAR(50);
            END IF;
            
            IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'documents' AND column_name = 'connector_type') THEN
                ALTER TABLE documents ADD COLUMN connector_type VARCHAR(50);
            END IF;
            
            IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'documents' AND column_name = 'origin_file_extension') THEN
                ALTER TABLE documents ADD COLUMN origin_file_extension VARCHAR(10);
            END IF;
            
            IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'documents' AND column_name = 'external_id') THEN
                ALTER TABLE documents ADD COLUMN external_id VARCHAR(255);
            END IF;
            
            IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'documents' AND column_name = 'source') THEN
                ALTER TABLE documents ADD COLUMN source VARCHAR(100);
            END IF;
        END $$;
    """))
    
    # Crear índices para campos que se consultarán frecuentemente (IF NOT EXISTS)
    op.execute(text("CREATE INDEX IF NOT EXISTS idx_documents_file_type ON documents(file_type)"))
    op.execute(text("CREATE INDEX IF NOT EXISTS idx_documents_connector_type ON documents(connector_type)"))
    op.execute(text("CREATE INDEX IF NOT EXISTS idx_documents_external_id ON documents(external_id)"))


def downgrade() -> None:
    # Eliminar índices
    op.drop_index('idx_documents_external_id', table_name='documents')
    op.drop_index('idx_documents_connector_type', table_name='documents')
    op.drop_index('idx_documents_file_type', table_name='documents')
    
    # Eliminar columnas
    op.drop_column('documents', 'source')
    op.drop_column('documents', 'external_id')
    op.drop_column('documents', 'origin_file_extension')
    op.drop_column('documents', 'connector_type')
    op.drop_column('documents', 'file_type')
