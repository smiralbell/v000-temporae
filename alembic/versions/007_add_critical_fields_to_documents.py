"""add_critical_fields_to_documents

Revision ID: 007
Revises: 5c6e4f043f9d
Create Date: 2025-01-XX 00:00:00.000000

FASE 1: Añadir campos críticos a documents para soportar conectores Google
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '007'
down_revision = '5c6e4f043f9d'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Añadir campos críticos a tabla documents
    # Usar execute para poder usar IF NOT EXISTS
    from sqlalchemy import text
    
    # Verificar y crear columnas solo si no existen
    op.execute(text("""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'documents' AND column_name = 'created_by') THEN
                ALTER TABLE documents ADD COLUMN created_by VARCHAR(255);
            END IF;
            
            IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'documents' AND column_name = 'creator_email') THEN
                ALTER TABLE documents ADD COLUMN creator_email VARCHAR(255);
            END IF;
            
            IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'documents' AND column_name = 'version') THEN
                ALTER TABLE documents ADD COLUMN version INTEGER DEFAULT 1 NOT NULL;
            END IF;
            
            IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'documents' AND column_name = 'language') THEN
                ALTER TABLE documents ADD COLUMN language VARCHAR(10);
            END IF;
            
            IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'documents' AND column_name = 'page_count') THEN
                ALTER TABLE documents ADD COLUMN page_count INTEGER;
            END IF;
            
            IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'documents' AND column_name = 'word_count') THEN
                ALTER TABLE documents ADD COLUMN word_count INTEGER;
            END IF;
            
            IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'documents' AND column_name = 'last_synced_at') THEN
                ALTER TABLE documents ADD COLUMN last_synced_at TIMESTAMP WITH TIME ZONE;
            END IF;
            
            IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'documents' AND column_name = 'last_extracted_at') THEN
                ALTER TABLE documents ADD COLUMN last_extracted_at TIMESTAMP WITH TIME ZONE;
            END IF;
            
            IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'documents' AND column_name = 'last_embedded_at') THEN
                ALTER TABLE documents ADD COLUMN last_embedded_at TIMESTAMP WITH TIME ZONE;
            END IF;
        END $$;
    """))
    
    # Crear índices para campos que se consultarán frecuentemente (IF NOT EXISTS)
    op.execute(text("CREATE INDEX IF NOT EXISTS idx_documents_created_by ON documents(created_by)"))
    op.execute(text("CREATE INDEX IF NOT EXISTS idx_documents_creator_email ON documents(creator_email)"))
    op.execute(text("CREATE INDEX IF NOT EXISTS idx_documents_language ON documents(language)"))
    op.execute(text("CREATE INDEX IF NOT EXISTS idx_documents_last_synced_at ON documents(last_synced_at)"))


def downgrade() -> None:
    # Eliminar índices
    op.drop_index('idx_documents_last_synced_at', table_name='documents')
    op.drop_index('idx_documents_language', table_name='documents')
    op.drop_index('idx_documents_creator_email', table_name='documents')
    op.drop_index('idx_documents_created_by', table_name='documents')
    
    # Eliminar columnas
    op.drop_column('documents', 'last_embedded_at')
    op.drop_column('documents', 'last_extracted_at')
    op.drop_column('documents', 'last_synced_at')
    op.drop_column('documents', 'word_count')
    op.drop_column('documents', 'page_count')
    op.drop_column('documents', 'language')
    op.drop_column('documents', 'version')
    op.drop_column('documents', 'creator_email')
    op.drop_column('documents', 'created_by')
