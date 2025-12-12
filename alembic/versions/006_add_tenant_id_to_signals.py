"""add tenant_id, document_id, chunk_id to signals

Revision ID: 006_add_tenant_id_to_signals
Revises: 5c6e4f043f9d
Create Date: 2025-11-26 15:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '006_add_tenant_id_to_signals'
down_revision = '054f5b4ac78a'
branch_labels = None
depends_on = None


def upgrade():
    """
    Añade tenant_id, document_id y chunk_id como FKs explícitos en la tabla signals.
    
    IMPORTANTE: Esta migration asume que la tabla signals ya existe pero sin estos campos FK.
    Si hay datos existentes, se deben migrar manualmente después de ejecutar esta migration.
    """
    # 1. Añadir columnas nuevas (nullable inicialmente para permitir migración de datos existentes)
    op.add_column('signals', sa.Column('tenant_id', postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column('signals', sa.Column('document_id', postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column('signals', sa.Column('chunk_id', postgresql.UUID(as_uuid=True), nullable=True))
    
    # 2. Migrar datos existentes (extraer tenant_id, document_id, chunk_id de metadata JSONB)
    # NOTA: Este paso puede fallar si los datos no tienen estos campos en metadata
    # En ese caso, se debe ejecutar un script de migración de datos manualmente
    op.execute("""
        UPDATE signals
        SET
            tenant_id = (metadata->>'tenant_id')::uuid,
            document_id = (metadata->>'document_id')::uuid,
            chunk_id = (metadata->>'chunk_id')::uuid
        WHERE
            metadata->>'tenant_id' IS NOT NULL
            AND (metadata->>'tenant_id') ~ '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
    """)
    
    # 3. Hacer tenant_id NOT NULL (requerido para multi-tenant isolation)
    # NOTA: Si hay filas sin tenant_id, esto fallará. Asegúrate de migrar todos los datos primero.
    op.alter_column('signals', 'tenant_id', nullable=False)
    
    # 4. Crear FKs
    op.create_foreign_key(
        'fk_signals_tenant_id',
        'signals', 'tenants',
        ['tenant_id'], ['id'],
        ondelete='CASCADE'
    )
    
    op.create_foreign_key(
        'fk_signals_document_id',
        'signals', 'documents',
        ['document_id'], ['id'],
        ondelete='CASCADE'
    )
    
    op.create_foreign_key(
        'fk_signals_chunk_id',
        'signals', 'chunks',
        ['chunk_id'], ['id'],
        ondelete='CASCADE'
    )
    
    # 5. Crear índices para optimizar queries (IF NOT EXISTS para idempotencia)
    op.execute("CREATE INDEX IF NOT EXISTS idx_signals_tenant_id ON signals(tenant_id)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_signals_document_id ON signals(document_id)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_signals_chunk_id ON signals(chunk_id)")
    
    # 6. Crear índices compuestos para queries comunes
    op.execute("CREATE INDEX IF NOT EXISTS idx_signals_tenant_timestamp ON signals(tenant_id, timestamp)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_signals_tenant_tipo ON signals(tenant_id, tipo_senal)")
    
    print("✅ Migration completed: tenant_id, document_id, chunk_id added to signals table")
    print("⚠️  IMPORTANTE: Si hay señales existentes sin tenant_id en metadata, actualízalas manualmente")


def downgrade():
    """Revertir los cambios."""
    # Eliminar índices compuestos
    op.drop_index('idx_signals_tenant_tipo', table_name='signals')
    op.drop_index('idx_signals_tenant_timestamp', table_name='signals')
    
    # Eliminar índices simples
    op.drop_index('idx_signals_chunk_id', table_name='signals')
    op.drop_index('idx_signals_document_id', table_name='signals')
    op.drop_index('idx_signals_tenant_id', table_name='signals')
    
    # Eliminar FKs
    op.drop_constraint('fk_signals_chunk_id', 'signals', type_='foreignkey')
    op.drop_constraint('fk_signals_document_id', 'signals', type_='foreignkey')
    op.drop_constraint('fk_signals_tenant_id', 'signals', type_='foreignkey')
    
    # Eliminar columnas
    op.drop_column('signals', 'chunk_id')
    op.drop_column('signals', 'document_id')
    op.drop_column('signals', 'tenant_id')
    
    print("✅ Migration reverted: tenant_id, document_id, chunk_id removed from signals table")

