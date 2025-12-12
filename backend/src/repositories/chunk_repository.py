"""Chunk repository for PostgreSQL operations."""
from typing import Dict, Any, Optional, List
from uuid import UUID
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete

from backend.src.database.models import Chunk
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


class ChunkRepository:
    """Repository for chunk operations."""
    
    @staticmethod
    async def create_batch(
        db: AsyncSession,
        tenant_id: UUID,
        document_id: Optional[UUID] = None,
        chunks: List[Dict[str, Any]] = None,
        # Nuevos parámetros para tablas universales
        universal_document_id: Optional[UUID] = None,
        universal_message_id: Optional[UUID] = None,
        universal_record_id: Optional[UUID] = None,
    ) -> List[Chunk]:
        """
        Create multiple chunks for a document or universal object.
        
        Args:
            db: Database session
            tenant_id: Tenant ID
            document_id: Document ID (legacy, para tabla documents)
            chunks: List of chunk data dicts with keys:
                - content: str
                - chunk_index: int
                - chunk_type: str (optional)
                - chunk_metadata: dict (optional)
                - content_hash: str (optional)
            universal_document_id: ID de universal_documents (nuevo sistema)
            universal_message_id: ID de universal_messages (nuevo sistema)
            universal_record_id: ID de universal_records (nuevo sistema)
        
        Returns:
            List of created chunks
        
        Note: Debe proporcionarse exactamente uno de: document_id, universal_document_id, 
        universal_message_id, o universal_record_id.
        """
        if not chunks:
            ref_id = document_id or universal_document_id or universal_message_id or universal_record_id
            logger.warning(f"No chunks provided for {ref_id}")
            return []
        
        # Validar que solo se proporcione una referencia
        refs = [r for r in [document_id, universal_document_id, universal_message_id, universal_record_id] if r is not None]
        if len(refs) != 1:
            raise ValueError(
                f"Debe proporcionarse exactamente una referencia: document_id, universal_document_id, "
                f"universal_message_id, o universal_record_id. Proporcionadas: {refs}"
            )
        
        chunk_objects = []
        for idx, chunk_data in enumerate(chunks):
            try:
                chunk = Chunk(
                    tenant_id=tenant_id,
                    document_id=document_id,
                    universal_document_id=universal_document_id,
                    universal_message_id=universal_message_id,
                    universal_record_id=universal_record_id,
                    chunk_index=chunk_data.get('chunk_index', idx),
                    content=chunk_data.get('content', ''),
                    content_hash=chunk_data.get('content_hash', ''),
                    chunk_type=chunk_data.get('chunk_type', 'paragraph'),
                    chunk_metadata=chunk_data.get('chunk_metadata', {}),
                    has_embedding=False
                )
                chunk_objects.append(chunk)
                db.add(chunk)
            except Exception as e:
                logger.error(
                    f"Error creating chunk {idx} for document {document_id}: {e}",
                    exc_info=True,
                    extra={
                        "document_id": str(document_id),
                        "chunk_index": idx,
                        "chunk_data_keys": list(chunk_data.keys()) if chunk_data else []
                    }
                )
                raise
        
        # Flush to send to DB (but not commit yet - commit happens at transaction level)
        await db.flush()
        
        # Refresh to get IDs
        for chunk in chunk_objects:
            await db.refresh(chunk)
        
        # Verify chunks have IDs
        chunks_with_ids = [c for c in chunk_objects if c.id]
        if len(chunks_with_ids) != len(chunk_objects):
            logger.error(
                f"ERROR: Not all chunks got IDs after flush. Expected {len(chunk_objects)}, got {len(chunks_with_ids)}",
                extra={
                    "document_id": str(document_id),
                    "expected_count": len(chunk_objects),
                    "actual_count": len(chunks_with_ids)
                }
            )
            raise Exception(f"Failed to get IDs for all chunks. Expected {len(chunk_objects)}, got {len(chunks_with_ids)}")
        
        ref_id = document_id or universal_document_id or universal_message_id or universal_record_id
        ref_type = (
            "document" if document_id else
            "universal_document" if universal_document_id else
            "universal_message" if universal_message_id else
            "universal_record"
        )
        logger.debug(
            f"✓ Created {len(chunk_objects)} chunks for {ref_type} {ref_id} (IDs assigned, pending commit)",
            extra={
                "ref_id": str(ref_id),
                "ref_type": ref_type,
                "chunks_count": len(chunk_objects),
                "chunk_ids": [str(c.id) for c in chunk_objects[:5]]  # First 5 IDs for logging
            }
        )
        
        return chunk_objects
    
    @staticmethod
    async def update_embedding_status(
        db: AsyncSession,
        chunk_id: UUID,
        has_embedding: bool,
        embedding_provider: Optional[str] = None,
        embedding_model: Optional[str] = None
    ) -> Optional[Chunk]:
        """
        Update embedding status for a chunk.
        
        Args:
            db: Database session
            chunk_id: Chunk ID
            has_embedding: Whether chunk has embedding
            embedding_provider: Embedding provider name (optional)
            embedding_model: Embedding model name (optional)
        
        Returns:
            Updated chunk or None
        """
        from sqlalchemy import update
        
        update_data = {
            'has_embedding': has_embedding,
            'updated_at': datetime.utcnow()
        }
        if embedding_provider:
            update_data['embedding_provider'] = embedding_provider
        if embedding_model:
            update_data['embedding_model'] = embedding_model
        
        await db.execute(
            update(Chunk)
            .where(Chunk.id == chunk_id)
            .values(**update_data)
        )
        await db.flush()
        
        result = await db.execute(
            select(Chunk).where(Chunk.id == chunk_id)
        )
        return result.scalar_one_or_none()
    
    @staticmethod
    async def delete_by_document(
        db: AsyncSession,
        document_id: Optional[UUID] = None,
        tenant_id: Optional[UUID] = None,
        delete_from_qdrant: bool = True,
        # Nuevos parámetros para tablas universales
        universal_document_id: Optional[UUID] = None,
        universal_message_id: Optional[UUID] = None,
        universal_record_id: Optional[UUID] = None,
    ) -> int:
        """
        Delete all chunks for a document or universal object.
        
        FASE 1: Coordinación con Qdrant para evitar vectores huérfanos.
        
        Args:
            db: Database session
            document_id: Document ID (legacy)
            tenant_id: Tenant ID (requerido si delete_from_qdrant=True)
            delete_from_qdrant: Si True, también elimina vectores de Qdrant
            universal_document_id: ID de universal_documents (nuevo sistema)
            universal_message_id: ID de universal_messages (nuevo sistema)
            universal_record_id: ID de universal_records (nuevo sistema)
        
        Returns:
            Number of deleted chunks
        
        Note: Debe proporcionarse exactamente uno de: document_id, universal_document_id, 
        universal_message_id, o universal_record_id.
        """
        # Validar que solo se proporcione una referencia
        refs = [r for r in [document_id, universal_document_id, universal_message_id, universal_record_id] if r is not None]
        if len(refs) != 1:
            raise ValueError(
                f"Debe proporcionarse exactamente una referencia: document_id, universal_document_id, "
                f"universal_message_id, o universal_record_id. Proporcionadas: {refs}"
            )
        
        # Construir query según el tipo de referencia
        query = select(Chunk)
        if document_id:
            query = query.where(Chunk.document_id == document_id)
            ref_id = document_id
            ref_type = "document"
        elif universal_document_id:
            query = query.where(Chunk.universal_document_id == universal_document_id)
            ref_id = universal_document_id
            ref_type = "universal_document"
        elif universal_message_id:
            query = query.where(Chunk.universal_message_id == universal_message_id)
            ref_id = universal_message_id
            ref_type = "universal_message"
        else:  # universal_record_id
            query = query.where(Chunk.universal_record_id == universal_record_id)
            ref_id = universal_record_id
            ref_type = "universal_record"
        
        try:
            result = await db.execute(query)
            chunks = result.scalars().all()
            count = len(chunks)
        except Exception as e:
            error_msg = str(e)
            # Si el error es porque las columnas no existen, es un problema de migración
            if "universal_document_id does not exist" in error_msg or "universal_message_id does not exist" in error_msg or "universal_record_id does not exist" in error_msg:
                logger.error(
                    f"[CHUNK REPOSITORY] ❌ ERROR CRÍTICO: Las columnas universales no existen en PostgreSQL. "
                    f"Debes ejecutar la migración 011. Error: {e}"
                )
                raise Exception(
                    "Las columnas universales no existen en PostgreSQL. "
                    "Ejecuta el script backend/scripts/FIX_011_FINAL_DEFINITIVO.py"
                ) from e
            raise
        
        # FASE 1: Eliminar de Qdrant ANTES de eliminar de PostgreSQL
        if delete_from_qdrant and count > 0:
            if not tenant_id:
                # Obtener tenant_id del primer chunk
                if chunks:
                    tenant_id = chunks[0].tenant_id
                else:
                    logger.warning(f"[WARNING] No se puede eliminar de Qdrant: tenant_id no proporcionado y no hay chunks")
                    delete_from_qdrant = False
        
        if delete_from_qdrant and tenant_id:
            try:
                from backend.src.vector.qdrant_service import QdrantVectorService
                vector_service = QdrantVectorService()
                # Para Qdrant, usamos el ID como document_id (Qdrant no distingue entre tipos)
                qdrant_deleted = await vector_service.delete_vectors_by_document(
                    tenant_id=str(tenant_id),
                    document_id=str(ref_id)
                )
                logger.info(
                    f"[ChunkRepository] Eliminados {qdrant_deleted} vectores de Qdrant para {ref_type} {ref_id}",
                    extra={
                        "ref_id": str(ref_id),
                        "ref_type": ref_type,
                        "tenant_id": str(tenant_id),
                        "qdrant_vectors_deleted": qdrant_deleted
                    }
                )
            except Exception as qdrant_error:
                logger.error(
                    f"[ERROR] Error eliminando vectores de Qdrant para {ref_type} {ref_id}: {qdrant_error}",
                    exc_info=True,
                    extra={
                        "ref_id": str(ref_id),
                        "ref_type": ref_type,
                        "tenant_id": str(tenant_id) if tenant_id else None
                    }
                )
                # Continuar con eliminación de PostgreSQL aunque falle Qdrant
                # (mejor tener chunks sin vectores que vectores huérfanos)
        
        # Eliminar de PostgreSQL según el tipo de referencia
        delete_query = delete(Chunk)
        if document_id:
            delete_query = delete_query.where(Chunk.document_id == document_id)
        elif universal_document_id:
            delete_query = delete_query.where(Chunk.universal_document_id == universal_document_id)
        elif universal_message_id:
            delete_query = delete_query.where(Chunk.universal_message_id == universal_message_id)
        else:  # universal_record_id
            delete_query = delete_query.where(Chunk.universal_record_id == universal_record_id)
        
        await db.execute(delete_query)
        await db.flush()
        
        logger.debug(
            f"Deleted {count} chunks for {ref_type} {ref_id}",
            extra={
                "ref_id": str(ref_id),
                "ref_type": ref_type,
                "chunks_deleted": count,
                "qdrant_deleted": delete_from_qdrant
            }
        )
        
        return count
    
    @staticmethod
    async def list_by_document(
        db: AsyncSession,
        document_id: UUID
    ) -> List[Chunk]:
        """
        List all chunks for a document.
        
        Args:
            db: Database session
            document_id: Document ID
        
        Returns:
            List of chunks
        """
        result = await db.execute(
            select(Chunk)
            .where(Chunk.document_id == document_id)
            .order_by(Chunk.chunk_index)
        )
        return list(result.scalars().all())

