"""add_universal_refs_to_chunks

Revision ID: 011
Revises: 010
Create Date: 2025-12-01 17:15:00.000000

Migración para soportar referencias a tablas universales en chunks.
Permite que chunks referencien universal_documents, universal_messages, universal_records
en lugar de solo documents (legacy).
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "011"
down_revision = "010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Eliminar el unique constraint existente de document_id (se recreará como índice parcial)
    # Usar IF EXISTS para evitar errores si no existe
    try:
        op.drop_constraint("uq_chunks_document_index", "chunks", type_="unique")
    except Exception:
        # El constraint puede no existir o tener otro nombre, continuar
        pass
    
    # Hacer document_id nullable (para permitir chunks que solo referencien tablas universales)
    op.alter_column("chunks", "document_id", nullable=True, existing_type=postgresql.UUID(as_uuid=True))
    
    # Añadir columnas para referencias a tablas universales
    op.add_column(
        "chunks",
        sa.Column("universal_document_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "chunks",
        sa.Column("universal_message_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "chunks",
        sa.Column("universal_record_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    
    # Añadir foreign keys
    op.create_foreign_key(
        "fk_chunks_universal_document_id",
        "chunks",
        "universal_documents",
        ["universal_document_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "fk_chunks_universal_message_id",
        "chunks",
        "universal_messages",
        ["universal_message_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "fk_chunks_universal_record_id",
        "chunks",
        "universal_records",
        ["universal_record_id"],
        ["id"],
        ondelete="CASCADE",
    )
    
    # Añadir índices
    op.create_index("idx_chunks_universal_document_id", "chunks", ["universal_document_id"])
    op.create_index("idx_chunks_universal_message_id", "chunks", ["universal_message_id"])
    op.create_index("idx_chunks_universal_record_id", "chunks", ["universal_record_id"])
    
    # Añadir índices únicos parciales (PostgreSQL no permite UNIQUE con NULLs)
    # Usamos índices únicos parciales que solo se aplican cuando el campo no es NULL
    op.execute("""
        CREATE UNIQUE INDEX uq_chunks_document_index 
        ON chunks (document_id, chunk_index) 
        WHERE document_id IS NOT NULL;
    """)
    op.execute("""
        CREATE UNIQUE INDEX uq_chunks_universal_document_index 
        ON chunks (universal_document_id, chunk_index) 
        WHERE universal_document_id IS NOT NULL;
    """)
    op.execute("""
        CREATE UNIQUE INDEX uq_chunks_universal_message_index 
        ON chunks (universal_message_id, chunk_index) 
        WHERE universal_message_id IS NOT NULL;
    """)
    op.execute("""
        CREATE UNIQUE INDEX uq_chunks_universal_record_index 
        ON chunks (universal_record_id, chunk_index) 
        WHERE universal_record_id IS NOT NULL;
    """)


def downgrade() -> None:
    # Eliminar índices únicos parciales
    op.execute("DROP INDEX IF EXISTS uq_chunks_universal_record_index;")
    op.execute("DROP INDEX IF EXISTS uq_chunks_universal_message_index;")
    op.execute("DROP INDEX IF EXISTS uq_chunks_universal_document_index;")
    op.execute("DROP INDEX IF EXISTS uq_chunks_document_index;")
    
    # Eliminar índices
    op.drop_index("idx_chunks_universal_record_id", table_name="chunks")
    op.drop_index("idx_chunks_universal_message_id", table_name="chunks")
    op.drop_index("idx_chunks_universal_document_id", table_name="chunks")
    
    # Eliminar foreign keys
    op.drop_constraint("fk_chunks_universal_record_id", "chunks", type_="foreignkey")
    op.drop_constraint("fk_chunks_universal_message_id", "chunks", type_="foreignkey")
    op.drop_constraint("fk_chunks_universal_document_id", "chunks", type_="foreignkey")
    
    # Eliminar columnas
    op.drop_column("chunks", "universal_record_id")
    op.drop_column("chunks", "universal_message_id")
    op.drop_column("chunks", "universal_document_id")
    
    # Restaurar document_id como NOT NULL y recrear el constraint original
    op.alter_column("chunks", "document_id", nullable=False, existing_type=postgresql.UUID(as_uuid=True))
    op.create_unique_constraint(
        "uq_chunks_document_index",
        "chunks",
        ["document_id", "chunk_index"],
    )
