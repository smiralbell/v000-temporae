"""
Módulo: Ingestion Service
Propósito: Pipeline completo de ingesta y procesamiento de documentos
Dependencias: parsers, chunker, embeddings, vector, database
Expone: IngestionService (pipeline de ingesta)

Este módulo implementa el pipeline de 7 pasos para procesar documentos:

STEP 1: PARSING
    - UniversalParser / DoclingParser
    - Extrae estructura semántica (paragraphs, headings, tables)
    - Timeout: PARSING_TIMEOUT (60s)

STEP 2: CHUNKING
    - ChunkerService
    - División semántica por estructura
    - Límites: MIN_CHUNK_SIZE, MAX_CHUNK_SIZE
    - Timeout: CHUNKING_TIMEOUT (30s)

STEP 3: EMBEDDINGS
    - EmbeddingService (OpenRouter API)
    - Batch processing (3 batches paralelos)
    - Caché de embeddings
    - Timeout: EMBEDDING_TIMEOUT (60s por batch)

STEP 4: ENRIQUECIMIENTO
    - Obtiene info de Document y Tenant
    - Construye rich_metadata_base

STEP 5: POSTGRESQL
    - Bulk insert/update de Chunks
    - Obtiene IDs reales (chunk_id_map)

STEP 6: QDRANT
    - Indexación vectorial con IDs reales
    - Colección por usuario
    - Validación estricta de sincronización

STEP 7: SEÑALES (opcional)
    - SignalExtractor (paralelo)
    - No bloquea pipeline si falla

Ejemplo de uso:
    service = IngestionService(tenant_id="uuid")
    result = await service.ingest_document(
        document_id="uuid",
        file_content=bytes,
        mime_type="application/pdf",
        metadata={"uploaded_by": "user_id"}
    )
"""
from typing import Dict, Any, Optional
import uuid
import logging
import time
import asyncio
import hashlib
import traceback

from backend.src.parsers.docling_parser import DoclingParser
from backend.src.parsers.universal_parser import UniversalParser
from backend.src.chunking.chunker import ChunkerService
from backend.src.embeddings.service import EmbeddingService
from backend.src.embeddings.cache import EmbeddingCache
from backend.src.vector.qdrant_service import QdrantVectorService
from backend.src.services.signal_extractor import SignalExtractor
from backend.src.database.signals_repository import save_signal_batch
from backend.src.utils.logging import get_logger
from backend.src.utils.constants import (
    MAX_FILE_SIZE,
    PARSING_TIMEOUT,
    CHUNKING_TIMEOUT,
    BATCH_SIZE_EMBEDDINGS,
    MAX_CONCURRENT_EMBEDDINGS,
    EMBEDDING_TIMEOUT,
    EMBEDDING_DIMENSIONS,
    MIN_CHUNK_SIZE,
    MAX_CHUNK_SIZE
)

logger = get_logger(__name__)


class IngestionService:
    """Service for ingesting documents."""
    
    def __init__(self, tenant_id: str):
        """
        Initialize ingestion service.
        
        Args:
            tenant_id: Tenant ID for multi-tenant isolation
        """
        self.tenant_id = tenant_id
        # Usar UniversalParser (optimizado) con fallback a DoclingParser
        try:
            self.parser = UniversalParser()
            logger.info("Using UniversalParser (optimized)")
        except Exception as e:
            logger.warning(f"UniversalParser not available, using DoclingParser: {e}")
            self.parser = DoclingParser()
        self.chunker = ChunkerService(tenant_id)
        self.embedding_service = EmbeddingService(tenant_id)
        self.embedding_cache = EmbeddingCache(tenant_id)
        self.vector_service = QdrantVectorService()
        self.signal_extractor = SignalExtractor()
        self._chunk_id_map = {}  # Para almacenar los IDs de chunks de PostgreSQL
    
    async def ingest_external_document(
        self,
        document_id: str,
        content: str,
        parsed_structure: Optional[Dict[str, Any]] = None,
        mime_type: str = "text/plain",
        metadata: Dict[str, Any] = None,
        db_session = None,
        connector_type: str = "unknown"
    ) -> Dict[str, Any]:
        """
        FASE 1: Pipeline unificado para ingestión de documentos externos (conectores).
        
        Este método es usado por conectores (Google Drive, Notion, etc.) para procesar
        documentos que ya han sido extraídos de la fuente externa.
        
        Pipeline:
        1. Crear o actualizar documento en PostgreSQL
        2. Eliminar chunks antiguos + vectores antiguos (coordinado)
        3. Chunking
        4. Generar embeddings
        5. Upsert Qdrant (con rollback si falla)
        6. Actualizar document.last_embedded_at
        7. Commit
        
        Args:
            document_id: ID del documento en PostgreSQL (UUID string)
            content: Contenido del documento (texto)
            parsed_structure: Estructura parseada opcional (headings, paragraphs, tables, lists)
            mime_type: MIME type del documento
            metadata: Metadata del documento (debe incluir tenant_id, connector_id, etc.)
            db_session: Sesión de base de datos (opcional, se crea si no se proporciona)
            connector_type: Tipo de conector ('google_drive', 'notion', 'slack', etc.)
        
        Returns:
            Dict con estadísticas: {chunks_created, embeddings_generated, status, ...}
        """
        from datetime import datetime, timezone
        from backend.src.database.connection import AsyncSessionLocal
        from backend.src.database.models import Document, Chunk
        from backend.src.repositories.document_repository import DocumentRepository
        from backend.src.repositories.chunk_repository import ChunkRepository
        from sqlalchemy import select
        
        start_time = time.time()
        metadata = metadata or {}
        tenant_id = metadata.get('tenant_id') or self.tenant_id
        
        # Usar sesión proporcionada o crear una nueva
        should_close_session = False
        if db_session is None:
            db_session = AsyncSessionLocal()
            should_close_session = True
        
        try:
            # PASO 1: Obtener o crear documento en PostgreSQL
            logger.info(f"[INGESTION UNIFICADO] Paso 1: Verificando documento {document_id}...")
            doc_uuid = uuid.UUID(document_id) if isinstance(document_id, str) else document_id
            
            doc_result = await db_session.execute(
                select(Document).where(Document.id == doc_uuid)
            )
            document = doc_result.scalar_one_or_none()
            
            if not document:
                raise ValueError(f"Document {document_id} not found in PostgreSQL. Create it first with DocumentRepository.create()")
            
            tenant_id_db = str(document.tenant_id)
            logger.info(f"[INGESTION UNIFICADO] Documento encontrado: {document.title}, Tenant: {tenant_id_db}")
            
            # PASO 2: Eliminar chunks antiguos + vectores antiguos (COORDINADO)
            logger.info(f"[INGESTION UNIFICADO] Paso 2: Eliminando chunks y vectores antiguos...")
            try:
                deleted_chunks = await ChunkRepository.delete_by_document(
                    db_session,
                    doc_uuid,
                    tenant_id=document.tenant_id,
                    delete_from_qdrant=True  # FASE 1: Coordinación automática
                )
                logger.info(f"[INGESTION UNIFICADO] Eliminados {deleted_chunks} chunks antiguos y sus vectores")
            except Exception as delete_error:
                logger.error(f"[INGESTION UNIFICADO] Error eliminando chunks antiguos: {delete_error}", exc_info=True)
                # Continuar - mejor intentar procesar que fallar completamente
            
            # PASO 3: Chunking
            logger.info(f"[INGESTION UNIFICADO] Paso 3: Chunking documento...")
            # IMPORTANTE:
            # - Si parsed_structure tiene forma "universal" (paragraphs/headings/tables/lists),
            #   usamos el chunker semántico.
            # - Si viene de conectores como Gmail/Calendar (estructura diferente),
            #   hacemos chunking directamente sobre el texto plano.
            use_structured_chunking = (
                parsed_structure is not None
                and isinstance(parsed_structure, dict)
                and any(
                    parsed_structure.get(key)
                    for key in ("paragraphs", "headings", "tables", "lists")
                )
            )
            if use_structured_chunking:
                chunks = await self.chunker.chunk(parsed_structure)
            else:
                # Fallback: chunking de texto plano (ideal para emails/eventos, etc.)
                # chunk_text devuelve dicts, los normalizamos a objetos Chunk para
                # que el resto del pipeline (embeddings, Qdrant) funcione igual.
                from backend.src.chunking.chunker import Chunk as ChunkObj
                chunk_dicts = self.chunker.chunk_text(content)
                chunks = []
                for idx, ch in enumerate(chunk_dicts):
                    # Cada dict tiene content, chunk_index, chunk_type, metadata, content_hash
                    chunks.append(
                        ChunkObj(
                            content=ch.get("content", ""),
                            chunk_index=ch.get("chunk_index", idx),
                            chunk_type=ch.get("chunk_type", "paragraph"),
                            metadata=ch.get("metadata") or {},
                        )
                    )
            
            if not chunks:
                logger.warning(f"[INGESTION UNIFICADO] No se generaron chunks para documento {document_id}")
                return {
                    "chunks_created": 0,
                    "embeddings_generated": 0,
                    "status": "completed",
                    "processing_time_seconds": time.time() - start_time,
                    "warning": "No chunks generated"
                }
            
            logger.info(f"[INGESTION UNIFICADO] Generados {len(chunks)} chunks")
            
            # PASO 4: Generar embeddings PRIMERO (antes de guardar en PostgreSQL)
            # Esto permite validar que los embeddings se generan correctamente antes de guardar chunks
            logger.info(f"[INGESTION UNIFICADO] Paso 4: Generando embeddings...")
            await self.embedding_service.initialize()
            texts = [chunk.content for chunk in chunks]
            embeddings = await self.embedding_service.generate(texts)
            
            if len(embeddings) != len(chunks):
                error_msg = f"Mismatch: {len(chunks)} chunks vs {len(embeddings)} embeddings"
                logger.error(f"[INGESTION UNIFICADO] {error_msg}")
                raise ValueError(error_msg)
            
            logger.info(f"[INGESTION UNIFICADO] Generados {len(embeddings)} embeddings")
            
            # PASO 5: Guardar chunks en PostgreSQL (pero NO commit todavía)
            logger.info(f"[INGESTION UNIFICADO] Paso 5: Guardando chunks en PostgreSQL (sin commit)...")
            chunks_list = []
            for idx, chunk_obj in enumerate(chunks):
                chunks_list.append({
                    'content': chunk_obj.content,
                    'chunk_index': chunk_obj.chunk_index,
                    'chunk_type': chunk_obj.chunk_type,
                    'chunk_metadata': chunk_obj.metadata or {},
                    'content_hash': chunk_obj.content_hash
                })
            
            created_chunks = await ChunkRepository.create_batch(
                db_session,
                document.tenant_id,
                document_id=doc_uuid,
                chunks=chunks_list
            )
            # Flush para obtener IDs pero NO commit todavía
            await db_session.flush()
            logger.info(f"[INGESTION UNIFICADO] Guardados {len(created_chunks)} chunks en PostgreSQL (flush, sin commit)")
            
            # PASO 6: Construir vectores para Qdrant
            logger.info(f"[INGESTION UNIFICADO] Paso 6: Construyendo vectores para Qdrant...")
            
            # Obtener metadata enriquecida del documento
            document_metadata = document.document_metadata or {}
            enriched_metadata = document_metadata.get('enriched', {})
            
            vectors = []
            for idx, (chunk_obj, embedding) in enumerate(zip(created_chunks, embeddings)):
                chunk_metadata = chunk_obj.chunk_metadata or {}
                page_number = (
                    chunk_metadata.get('page') or 
                    chunk_metadata.get('page_number') or
                    chunk_metadata.get('sheet_number') or
                    chunk_metadata.get('slide')
                )
                
                # Construir metadata para Qdrant según connector_type
                if connector_type == 'google_drive':
                    from backend.src.connectors.providers.gdrive_embedding_enricher import GoogleDriveEmbeddingEnricher
                    qdrant_metadata = GoogleDriveEmbeddingEnricher.enrich_metadata_for_qdrant(
                        enriched_metadata=enriched_metadata,
                        raw_content={'title': document.title, 'file_id': document.source_id},
                        document_id=str(document_id),
                        chunk_index=chunk_obj.chunk_index,
                        chunk_content=chunk_obj.content,
                        tenant_id=tenant_id_db,
                        connector_id=str(document.connector_id),
                        page_number=page_number
                    )
                elif connector_type == 'notion':
                    from backend.src.connectors.providers.notion_embedding_enricher import NotionEmbeddingEnricher
                    qdrant_metadata = NotionEmbeddingEnricher.enrich_metadata_for_qdrant(
                        enriched_metadata=enriched_metadata,
                        raw_content={'title': document.title, 'page_id': document.source_id},
                        document_id=str(document_id),
                        chunk_index=chunk_obj.chunk_index,
                        chunk_content=chunk_obj.content,
                        tenant_id=tenant_id_db,
                        connector_id=str(document.connector_id),
                        page_number=page_number
                    )
                else:
                    # Metadata genérica para otros conectores
                    ingested_at = datetime.now(timezone.utc).isoformat()
                    last_updated = document.updated_at.isoformat() if document.updated_at else ingested_at
                    qdrant_metadata = {
                        "tenant_id": tenant_id_db,
                        "connector": connector_type,
                        "document_id": str(document_id),
                        "source_id": document.source_id,
                        "document_title": document.title or 'Untitled',
                        "doc_type": document.mime_type or 'file',
                        "chunk_id": str(chunk_obj.id),
                        "chunk_index": chunk_obj.chunk_index,
                        "page_number": page_number,
                        "content": chunk_obj.content[:8000],
                        "token_count": len(chunk_obj.content) // 4,  # Estimación
                        "char_count": len(chunk_obj.content),
                        "authors": [],
                        "last_updated_at": last_updated,
                        "ingested_at": ingested_at,
                        "workspace_id": None,
                        "folder_path": None,
                        "connector_path": document.title or 'Untitled',
                        "embedding_model": "text-embedding-3-small",
                        "connector_metadata": {}
                    }
                
                vectors.append({
                    'chunk_id': str(chunk_obj.id),
                    'embedding': embedding,
                    'document_id': str(document_id),
                    'tenant_id': tenant_id_db,
                    'content': chunk_obj.content,
                    **qdrant_metadata
                })
            
            # PASO 7: Upsert en Qdrant PRIMERO (FASE 1: Sincronización coordinada)
            # Si Qdrant falla, NO se hace commit de PostgreSQL
            logger.info(f"[INGESTION UNIFICADO] Paso 7: Guardando {len(vectors)} vectores en Qdrant (ANTES de commit PostgreSQL)...")
            try:
                await self.vector_service.upsert_vectors(tenant_id_db, vectors)
                logger.info(f"[INGESTION UNIFICADO] ✅ {len(vectors)} vectores guardados en Qdrant")
            except Exception as qdrant_error:
                logger.error(
                    f"[INGESTION UNIFICADO] ❌ Error guardando en Qdrant: {qdrant_error}",
                    exc_info=True
                )
                # FASE 1: Rollback de chunks en PostgreSQL (NO se hace commit)
                await db_session.rollback()
                logger.error(f"[INGESTION UNIFICADO] Rollback realizado - chunks NO guardados en PostgreSQL")
                raise Exception(f"Error guardando en Qdrant, rollback realizado: {str(qdrant_error)}") from qdrant_error
            
            # PASO 8: Actualizar embedding status y document.last_embedded_at (todavía sin commit)
            logger.info(f"[INGESTION UNIFICADO] Paso 8: Actualizando embedding status y document.last_embedded_at...")
            for chunk_obj in created_chunks:
                await ChunkRepository.update_embedding_status(
                    db_session,
                    chunk_obj.id,
                    True,
                    'openrouter',
                    'text-embedding-3-small'
                )
            
            await DocumentRepository.update(
                db_session,
                doc_uuid,
                last_embedded_at=datetime.now(timezone.utc),
                processing_status='completed'
            )
            
            # PASO 9: Commit SOLO si Qdrant fue exitoso
            await db_session.commit()
            logger.info(f"[INGESTION UNIFICADO] ✅ Commit completado (Qdrant y PostgreSQL sincronizados)")
            
            processing_time = time.time() - start_time
            
            return {
                "chunks_created": len(created_chunks),
                "embeddings_generated": len(embeddings),
                "vectors_inserted": len(vectors),
                "status": "completed",
                "processing_time_seconds": processing_time
            }
            
        except Exception as e:
            logger.error(f"[INGESTION UNIFICADO] ❌ Error en pipeline: {e}", exc_info=True)
            if should_close_session and db_session:
                await db_session.rollback()
            raise
        finally:
            if should_close_session and db_session:
                await db_session.close()
    
    async def ingest_from_universal_message(
        self,
        universal_message_id: str,
        content: str,
        parsed_structure: Optional[Dict[str, Any]] = None,
        mime_type: str = "text/plain",
        metadata: Dict[str, Any] = None,
        db_session = None,
        connector_type: str = "unknown"
    ) -> Dict[str, Any]:
        """
        Pipeline de ingestión para mensajes desde tablas universales.
        
        Similar a ingest_external_document pero trabaja directamente con universal_messages.
        No requiere un Document en la tabla documents.
        
        Args:
            universal_message_id: ID del UniversalMessage en PostgreSQL (UUID string)
            content: Contenido del mensaje (texto)
            parsed_structure: Estructura parseada opcional
            mime_type: MIME type
            metadata: Metadata del mensaje (debe incluir tenant_id)
            db_session: Sesión de base de datos (opcional)
            connector_type: Tipo de conector ('gmail', 'slack', etc.)
        
        Returns:
            Dict con estadísticas: {chunks_created, embeddings_generated, status, ...}
        """
        from datetime import datetime, timezone
        from backend.src.database.connection import AsyncSessionLocal
        from backend.src.database.models import UniversalMessage, Chunk
        from backend.src.repositories.chunk_repository import ChunkRepository
        from sqlalchemy import select
        
        start_time = time.time()
        metadata = metadata or {}
        tenant_id = metadata.get('tenant_id') or self.tenant_id
        
        # Usar sesión proporcionada o crear una nueva
        should_close_session = False
        if db_session is None:
            db_session = AsyncSessionLocal()
            should_close_session = True
        
        try:
            # PASO 1: Obtener UniversalMessage
            logger.debug(f"[INGESTION UNIVERSAL] Paso 1: Verificando universal_message {universal_message_id}...")
            msg_uuid = uuid.UUID(universal_message_id) if isinstance(universal_message_id, str) else universal_message_id
            
            msg_result = await db_session.execute(
                select(UniversalMessage).where(UniversalMessage.id == msg_uuid)
            )
            universal_message = msg_result.scalar_one_or_none()
            
            if not universal_message:
                raise ValueError(f"UniversalMessage {universal_message_id} not found in PostgreSQL")
            
            tenant_id_db = str(universal_message.tenant_id)
            logger.debug(f"[INGESTION UNIVERSAL] UniversalMessage encontrado: {universal_message.subject}, Tenant: {tenant_id_db}")
            
            # PASO 2: Eliminar chunks antiguos + vectores antiguos
            logger.debug(f"[INGESTION UNIVERSAL] Paso 2: Eliminando chunks y vectores antiguos...")
            try:
                deleted_chunks = await ChunkRepository.delete_by_document(
                    db_session,
                    universal_message_id=msg_uuid,
                    tenant_id=universal_message.tenant_id,
                    delete_from_qdrant=True
                )
                logger.debug(f"[INGESTION UNIVERSAL] Eliminados {deleted_chunks} chunks antiguos y sus vectores")
            except Exception as delete_error:
                error_msg = str(delete_error)
                # Si el error es porque las columnas no existen, es un problema de migración
                if "universal_document_id does not exist" in error_msg or "universal_message_id does not exist" in error_msg:
                    logger.error(
                        f"[INGESTION UNIVERSAL] ❌ ERROR CRÍTICO: Las columnas universales no existen en PostgreSQL. "
                        f"Debes ejecutar la migración 011. Error: {delete_error}"
                    )
                    raise Exception(
                        "Las columnas universales no existen en PostgreSQL. "
                        "Ejecuta: python backend/scripts/FIX_011_FINAL_DEFINITIVO.py"
                    ) from delete_error
                logger.error(f"[INGESTION UNIVERSAL] Error eliminando chunks antiguos: {delete_error}", exc_info=True)
                # Continuar si es otro tipo de error (puede que no haya chunks previos)
            
            # PASO 3: Chunking (igual que ingest_external_document)
            logger.debug(f"[INGESTION UNIVERSAL] Paso 3: Chunking mensaje...")
            use_structured_chunking = (
                parsed_structure is not None
                and isinstance(parsed_structure, dict)
                and any(
                    parsed_structure.get(key)
                    for key in ("paragraphs", "headings", "tables", "lists")
                )
            )
            if use_structured_chunking:
                chunks = await self.chunker.chunk(parsed_structure)
            else:
                # Chunking sobre texto plano (para emails/mensajes)
                chunk_dicts = self.chunker.chunk_text(content)
                # Convertir dicts a objetos Chunk
                from backend.src.chunking.chunker import Chunk as ChunkObj
                chunks = [
                    ChunkObj(
                        content=chunk_dict.get('content', ''),
                        chunk_index=chunk_dict.get('chunk_index', idx),
                        chunk_type=chunk_dict.get('chunk_type', 'paragraph'),
                        metadata=chunk_dict.get('metadata', {})
                    )
                    for idx, chunk_dict in enumerate(chunk_dicts)
                ]
            
            logger.debug(f"[INGESTION UNIVERSAL] Generados {len(chunks)} chunks")
            
            # PASO 4: Generar embeddings
            logger.info(f"[INGESTION UNIVERSAL] Paso 4: Generando embeddings...")
            await self.embedding_service.initialize()
            texts = [chunk.content for chunk in chunks]
            embeddings = await self.embedding_service.generate(texts)
            
            if len(embeddings) != len(chunks):
                error_msg = f"Mismatch: {len(chunks)} chunks vs {len(embeddings)} embeddings"
                logger.error(f"[INGESTION UNIVERSAL] {error_msg}")
                raise ValueError(error_msg)
            
            logger.debug(f"[INGESTION UNIVERSAL] Generados {len(embeddings)} embeddings")
            
            # PASO 5: Guardar chunks en PostgreSQL
            logger.debug(f"[INGESTION UNIVERSAL] Paso 5: Guardando chunks en PostgreSQL (sin commit)...")
            chunks_list = []
            for idx, chunk_obj in enumerate(chunks):
                chunks_list.append({
                    'content': chunk_obj.content,
                    'chunk_index': chunk_obj.chunk_index,
                    'chunk_type': chunk_obj.chunk_type,
                    'chunk_metadata': chunk_obj.metadata or {},
                    'content_hash': chunk_obj.content_hash
                })
            
            created_chunks = await ChunkRepository.create_batch(
                db_session,
                universal_message.tenant_id,
                universal_message_id=msg_uuid,
                chunks=chunks_list
            )
            await db_session.flush()
            logger.debug(f"[INGESTION UNIVERSAL] Guardados {len(created_chunks)} chunks en PostgreSQL (flush, sin commit)")
            
            # PASO 6: Construir vectores para Qdrant
            logger.debug(f"[INGESTION UNIVERSAL] Paso 6: Construyendo vectores para Qdrant...")
            
            # Obtener metadata del payload
            message_payload = universal_message.payload or {}
            
            vectors = []
            ingested_at = datetime.now(timezone.utc).isoformat()
            last_updated = universal_message.timestamp.isoformat() if universal_message.timestamp else ingested_at
            
            for idx, (chunk_obj, embedding) in enumerate(zip(created_chunks, embeddings)):
                chunk_metadata = chunk_obj.chunk_metadata or {}
                
                # Metadata para Qdrant
                qdrant_metadata = {
                    'tenant_id': tenant_id_db,
                    'connector': connector_type,
                    'document_id': str(universal_message_id),
                    'source_id': universal_message.external_id,
                    'document_title': universal_message.subject or '',
                    'doc_type': 'message',
                    'chunk_id': str(chunk_obj.id),
                    'chunk_index': chunk_obj.chunk_index,
                    'content': chunk_obj.content,
                    'token_count': len(chunk_obj.content.split()),
                    'char_count': len(chunk_obj.content),
                    'authors': [],
                    'last_updated_at': last_updated,
                    'ingested_at': ingested_at,
                    'workspace_id': None,
                    'folder_path': None,
                    'connector_path': universal_message.subject or 'Untitled',
                    'sender': universal_message.sender,
                    'subject': universal_message.subject,
                    'thread_id': universal_message.thread_id,
                    'timestamp': universal_message.timestamp.isoformat() if universal_message.timestamp else None,
                    'embedding_model': 'text-embedding-3-small',
                    'connector_metadata': message_payload
                }
                
                vectors.append({
                    'chunk_id': str(chunk_obj.id),
                    'embedding': embedding,
                    'document_id': str(universal_message_id),
                    'tenant_id': tenant_id_db,
                    'content': chunk_obj.content,
                    **qdrant_metadata
                })
            
            # PASO 7: Upsert en Qdrant
            logger.debug(f"[INGESTION UNIVERSAL] Paso 7: Guardando {len(vectors)} vectores en Qdrant...")
            try:
                await self.vector_service.upsert_vectors(tenant_id_db, vectors)
                logger.debug(f"[INGESTION UNIVERSAL] ✅ {len(vectors)} vectores guardados en Qdrant")
            except Exception as qdrant_error:
                logger.error(f"[INGESTION UNIVERSAL] ❌ Error guardando en Qdrant: {qdrant_error}", exc_info=True)
                await db_session.rollback()
                raise Exception(f"Error guardando en Qdrant: {str(qdrant_error)}") from qdrant_error
            
            # PASO 8: Actualizar embedding status
            logger.info(f"[INGESTION UNIVERSAL] Paso 8: Actualizando embedding status...")
            for chunk_obj in created_chunks:
                await ChunkRepository.update_embedding_status(
                    db_session,
                    chunk_obj.id,
                    True,
                    'openrouter',
                    'text-embedding-3-small'
                )
            
            # PASO 9: Commit
            await db_session.commit()
            logger.debug(f"[INGESTION UNIVERSAL] ✅ Commit completado (Qdrant y PostgreSQL sincronizados)")
            
            processing_time = time.time() - start_time
            
            return {
                "chunks_created": len(created_chunks),
                "embeddings_generated": len(embeddings),
                "vectors_inserted": len(vectors),
                "status": "completed",
                "processing_time_seconds": processing_time
            }
            
        except Exception as e:
            logger.error(f"[INGESTION UNIVERSAL] ❌ Error en pipeline: {e}", exc_info=True)
            if should_close_session and db_session:
                await db_session.rollback()
            raise
        finally:
            if should_close_session and db_session:
                await db_session.close()
    
    async def ingest_from_universal_document(
        self,
        universal_document_id: str,
        content: str,
        parsed_structure: Optional[Dict[str, Any]] = None,
        mime_type: str = "text/plain",
        metadata: Dict[str, Any] = None,
        db_session = None,
        connector_type: str = "unknown"
    ) -> Dict[str, Any]:
        """
        Pipeline de ingestión para documentos desde tablas universales.
        
        Similar a ingest_from_universal_message pero trabaja directamente con universal_documents.
        No requiere un Document en la tabla documents.
        
        Args:
            universal_document_id: ID del UniversalDocument en PostgreSQL (UUID string)
            content: Contenido del documento (texto)
            parsed_structure: Estructura parseada opcional
            mime_type: MIME type
            metadata: Metadata del documento (debe incluir tenant_id)
            db_session: Sesión de base de datos (opcional)
            connector_type: Tipo de conector ('google_drive', 'notion', etc.)
        
        Returns:
            Dict con estadísticas: {chunks_created, embeddings_generated, status, ...}
        """
        from datetime import datetime, timezone
        from backend.src.database.connection import AsyncSessionLocal
        from backend.src.database.models import UniversalDocument, Chunk
        from backend.src.repositories.chunk_repository import ChunkRepository
        from sqlalchemy import select
        
        start_time = time.time()
        metadata = metadata or {}
        tenant_id = metadata.get('tenant_id') or self.tenant_id
        
        # Usar sesión proporcionada o crear una nueva
        should_close_session = False
        if db_session is None:
            db_session = AsyncSessionLocal()
            should_close_session = True
        
        try:
            # PASO 1: Obtener UniversalDocument
            logger.debug(f"[INGESTION UNIVERSAL] Paso 1: Verificando universal_document {universal_document_id}...")
            doc_uuid = uuid.UUID(universal_document_id) if isinstance(universal_document_id, str) else universal_document_id
            
            doc_result = await db_session.execute(
                select(UniversalDocument).where(UniversalDocument.id == doc_uuid)
            )
            universal_document = doc_result.scalar_one_or_none()
            
            if not universal_document:
                raise ValueError(f"UniversalDocument {universal_document_id} not found in PostgreSQL")
            
            tenant_id_db = str(universal_document.tenant_id)
            logger.info(f"[INGESTION UNIVERSAL] UniversalDocument encontrado: {universal_document.title}, Tenant: {tenant_id_db}")
            
            # PASO 2: Eliminar chunks antiguos + vectores antiguos
            logger.info(f"[INGESTION UNIVERSAL] Paso 2: Eliminando chunks y vectores antiguos...")
            try:
                deleted_chunks = await ChunkRepository.delete_by_document(
                    db_session,
                    universal_document_id=doc_uuid,
                    tenant_id=universal_document.tenant_id,
                    delete_from_qdrant=True
                )
                logger.debug(f"[INGESTION UNIVERSAL] Eliminados {deleted_chunks} chunks antiguos y sus vectores")
            except Exception as delete_error:
                error_msg = str(delete_error)
                # Si el error es porque las columnas no existen, es un problema de migración
                if "universal_document_id does not exist" in error_msg or "universal_message_id does not exist" in error_msg:
                    logger.error(
                        f"[INGESTION UNIVERSAL] ❌ ERROR CRÍTICO: Las columnas universales no existen en PostgreSQL. "
                        f"Debes ejecutar la migración 011. Error: {delete_error}"
                    )
                    raise Exception(
                        "Las columnas universales no existen en PostgreSQL. "
                        "Ejecuta: python backend/scripts/FIX_011_FINAL_DEFINITIVO.py"
                    ) from delete_error
                logger.error(f"[INGESTION UNIVERSAL] Error eliminando chunks antiguos: {delete_error}", exc_info=True)
                # Continuar si es otro tipo de error (puede que no haya chunks previos)
            
            # PASO 3: Chunking (igual que ingest_external_document)
            logger.debug(f"[INGESTION UNIVERSAL] Paso 3: Chunking documento...")
            use_structured_chunking = (
                parsed_structure is not None
                and isinstance(parsed_structure, dict)
                and any(
                    parsed_structure.get(key)
                    for key in ("paragraphs", "headings", "tables", "lists")
                )
            )
            if use_structured_chunking:
                chunks = await self.chunker.chunk(parsed_structure)
            else:
                # Chunking sobre texto plano
                chunk_dicts = self.chunker.chunk_text(content)
                # Convertir dicts a objetos Chunk
                from backend.src.chunking.chunker import Chunk as ChunkObj
                chunks = [
                    ChunkObj(
                        content=chunk_dict.get('content', ''),
                        chunk_index=chunk_dict.get('chunk_index', idx),
                        chunk_type=chunk_dict.get('chunk_type', 'paragraph'),
                        metadata=chunk_dict.get('metadata', {})
                    )
                    for idx, chunk_dict in enumerate(chunk_dicts)
                ]
            
            logger.debug(f"[INGESTION UNIVERSAL] Generados {len(chunks)} chunks")
            
            # PASO 4: Generar embeddings
            logger.info(f"[INGESTION UNIVERSAL] Paso 4: Generando embeddings...")
            await self.embedding_service.initialize()
            texts = [chunk.content for chunk in chunks]
            embeddings = await self.embedding_service.generate(texts)
            
            if len(embeddings) != len(chunks):
                error_msg = f"Mismatch: {len(chunks)} chunks vs {len(embeddings)} embeddings"
                logger.error(f"[INGESTION UNIVERSAL] {error_msg}")
                raise ValueError(error_msg)
            
            logger.debug(f"[INGESTION UNIVERSAL] Generados {len(embeddings)} embeddings")
            
            # PASO 5: Guardar chunks en PostgreSQL
            logger.debug(f"[INGESTION UNIVERSAL] Paso 5: Guardando chunks en PostgreSQL (sin commit)...")
            chunks_list = []
            for idx, chunk_obj in enumerate(chunks):
                chunks_list.append({
                    'content': chunk_obj.content,
                    'chunk_index': chunk_obj.chunk_index,
                    'chunk_type': chunk_obj.chunk_type,
                    'chunk_metadata': chunk_obj.metadata or {},
                    'content_hash': chunk_obj.content_hash
                })
            
            created_chunks = await ChunkRepository.create_batch(
                db_session,
                universal_document.tenant_id,
                universal_document_id=doc_uuid,
                chunks=chunks_list
            )
            await db_session.flush()
            logger.debug(f"[INGESTION UNIVERSAL] Guardados {len(created_chunks)} chunks en PostgreSQL (flush, sin commit)")
            
            # PASO 6: Construir vectores para Qdrant
            logger.debug(f"[INGESTION UNIVERSAL] Paso 6: Construyendo vectores para Qdrant...")
            
            # Obtener metadata del payload
            document_payload = universal_document.payload or {}
            
            vectors = []
            ingested_at = datetime.now(timezone.utc).isoformat()
            last_updated = universal_document.updated_at_source.isoformat() if universal_document.updated_at_source else ingested_at
            
            # Extraer información del payload para metadata rica
            enriched_metadata = metadata.get('enriched', {}) or document_payload
            authors_list = []
            if enriched_metadata.get('created_by'):
                authors_list.append(enriched_metadata['created_by'].get('email') or enriched_metadata['created_by'].get('id', ''))
            if enriched_metadata.get('shared_users'):
                authors_list.extend([u.get('email') or u.get('id', '') for u in enriched_metadata['shared_users'] if u.get('email') or u.get('id')])
            
            workspace_id = enriched_metadata.get('workspace_id') or document_payload.get('workspace_id')
            folder_path = universal_document.location_folder or universal_document.location_path
            connector_path = universal_document.location_path or universal_document.title or 'Untitled'
            
            for idx, (chunk_obj, embedding) in enumerate(zip(created_chunks, embeddings)):
                chunk_metadata = chunk_obj.chunk_metadata or {}
                
                # Determinar page_number si está disponible
                page_number = chunk_metadata.get('page_number') or None
                
                # Metadata para Qdrant
                qdrant_metadata = {
                    'tenant_id': tenant_id_db,
                    'connector': connector_type,
                    'document_id': str(universal_document_id),
                    'source_id': universal_document.external_id,
                    'document_title': universal_document.title or 'Untitled',
                    'doc_type': universal_document.content_type or mime_type or 'file',
                    'chunk_id': str(chunk_obj.id),
                    'chunk_index': chunk_obj.chunk_index,
                    'page_number': page_number,
                    'content': chunk_obj.content,
                    'token_count': len(chunk_obj.content.split()),
                    'char_count': len(chunk_obj.content),
                    'authors': authors_list,
                    'last_updated_at': last_updated,
                    'ingested_at': ingested_at,
                    'workspace_id': workspace_id,
                    'folder_path': folder_path,
                    'connector_path': connector_path,
                    'embedding_model': 'text-embedding-3-small',
                    'connector_metadata': document_payload
                }
                
                vectors.append({
                    'chunk_id': str(chunk_obj.id),
                    'embedding': embedding,
                    'document_id': str(universal_document_id),
                    'tenant_id': tenant_id_db,
                    'content': chunk_obj.content,
                    **qdrant_metadata
                })
            
            # PASO 7: Upsert en Qdrant
            logger.debug(f"[INGESTION UNIVERSAL] Paso 7: Guardando {len(vectors)} vectores en Qdrant...")
            try:
                await self.vector_service.upsert_vectors(tenant_id_db, vectors)
                logger.debug(f"[INGESTION UNIVERSAL] ✅ {len(vectors)} vectores guardados en Qdrant")
            except Exception as qdrant_error:
                logger.error(f"[INGESTION UNIVERSAL] ❌ Error guardando en Qdrant: {qdrant_error}", exc_info=True)
                await db_session.rollback()
                raise Exception(f"Error guardando en Qdrant: {str(qdrant_error)}") from qdrant_error
            
            # PASO 8: Actualizar embedding status
            logger.info(f"[INGESTION UNIVERSAL] Paso 8: Actualizando embedding status...")
            for chunk_obj in created_chunks:
                await ChunkRepository.update_embedding_status(
                    db_session,
                    chunk_obj.id,
                    True,
                    'openrouter',
                    'text-embedding-3-small'
                )
            
            # PASO 9: Commit
            await db_session.commit()
            logger.debug(f"[INGESTION UNIVERSAL] ✅ Commit completado (Qdrant y PostgreSQL sincronizados)")
            
            processing_time = time.time() - start_time
            
            return {
                "chunks_created": len(created_chunks),
                "embeddings_generated": len(embeddings),
                "vectors_inserted": len(vectors),
                "status": "completed",
                "processing_time_seconds": processing_time
            }
            
        except Exception as e:
            logger.error(f"[INGESTION UNIVERSAL] ❌ Error en pipeline: {e}", exc_info=True)
            if should_close_session and db_session:
                await db_session.rollback()
            raise
        finally:
            if should_close_session and db_session:
                await db_session.close()
    
    async def ingest_document(
        self,
        document_id: str,
        file_content: bytes,
        mime_type: str,
        metadata: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Ingest a document through the full pipeline.
        
        Pipeline:
        1. Parse document
        2. Chunk document
        3. Generate embeddings
        4. Index in vector DB
        5. Update database
        """
        start_time = time.time()
        
        # VALIDACIÓN TEMPRANA: Verificar tamaño y tipo antes de procesar
        if len(file_content) > MAX_FILE_SIZE:
            raise ValueError(
                f"File too large: {len(file_content) / 1024 / 1024:.2f} MB. "
                f"Maximum allowed: {MAX_FILE_SIZE / 1024 / 1024:.0f} MB"
            )
        
        if len(file_content) == 0:
            raise ValueError("Empty file")
        
        logger.info(
            f"Processing file: {len(file_content)} bytes ({len(file_content) / 1024 / 1024:.2f} MB)",
            extra={"document_id": document_id, "file_size_mb": len(file_content) / 1024 / 1024}
        )
        
        # Step 1: Parse (con timeout)
        logger.info("=" * 80)
        logger.info("[INGESTION] [STEP 1] ========================================")
        logger.info("[INGESTION] [STEP 1] PARSING")
        logger.info("[INGESTION] [STEP 1] ========================================")
        filename = metadata.get("file_name") or metadata.get("filename")
        logger.info(
            f"[INGESTION] [STEP 1] Parsing document: ID={document_id}, MIME={mime_type}, "
            f"Size={len(file_content) / 1024 / 1024:.2f}MB, Filename={filename}",
            extra={
                "document_id": document_id,
                "mime_type": mime_type,
                "file_size_mb": round(len(file_content) / 1024 / 1024, 2),
                "file_name": filename  # Cambiado de 'filename' a 'file_name' porque 'filename' es reservado en LogRecord
            }
        )
        parse_start = time.time()
        
        # Log antes de llamar a asyncio.wait_for
        logger.info(
            f"[INGESTION] [STEP 1] Calling parser with timeout={PARSING_TIMEOUT}s...",
            extra={
                "document_id": document_id,
                "mime_type": mime_type,
                "timeout_seconds": PARSING_TIMEOUT
            }
        )
        
        try:
            # Pasar filename solo si el parser lo acepta (UniversalParser sí, DoclingParser no)
            if hasattr(self.parser, 'parse') and 'filename' in self.parser.parse.__code__.co_varnames:
                logger.debug(f"[INGESTION] [STEP 1] Parser accepts filename parameter")
                parsed = await asyncio.wait_for(
                    self.parser.parse(file_content, mime_type, filename),
                    timeout=PARSING_TIMEOUT
                )
            else:
                logger.debug(f"[INGESTION] [STEP 1] Parser does not accept filename parameter")
                parsed = await asyncio.wait_for(
                    self.parser.parse(file_content, mime_type),
                    timeout=PARSING_TIMEOUT
                )
            parse_time = time.time() - parse_start
            logger.info(
                f"[INGESTION] [STEP 1] Parsing completed in {parse_time:.2f}s",
                extra={
                    "document_id": document_id,
                    "parse_time_seconds": round(parse_time, 2),
                    "mime_type": mime_type
                }
            )
            
            # Validar resultado del parsing
            if not parsed:
                logger.error("[INGESTION] [STEP 1] CRITICAL: Parsing returned None")
                raise ValueError("Parsing failed: parser returned None")
            
            # Validar estructura
            if not isinstance(parsed, dict):
                logger.error(f"[INGESTION] [STEP 1] CRITICAL: Parsing returned invalid type: {type(parsed)}")
                raise ValueError(f"Parsing failed: invalid result type: {type(parsed)}")
            
            # Validar que hay contenido
            paragraphs = parsed.get('paragraphs', [])
            headings = parsed.get('headings', [])
            tables = parsed.get('tables', [])
            lists = parsed.get('lists', [])
            
            total_elements = len(paragraphs) + len(headings) + len(tables) + len(lists)
            if total_elements == 0:
                logger.warning(
                    "[INGESTION] [STEP 1] WARNING: Parsing returned empty structure",
                    extra={
                        "document_id": document_id,
                        "mime_type": mime_type,
                        "file_size": len(file_content)
                    }
                )
                # No fallar aquí, pero registrar el problema
            
            # ✅ Calcular contenido: usar markdown si está disponible, sino generar texto
            text_content = ''
            markdown_content = parsed.get('markdown', '')
            
            if markdown_content:
                # Usar markdown generado (incluye tablas, imágenes, etc.)
                text_content = markdown_content
                logger.info(f"[INGESTION] [STEP 1] Usando markdown generado ({len(text_content)} caracteres)")
            elif paragraphs:
                # Fallback: unir paragraphs (método antiguo)
                text_content = ' '.join([p.get('text', '') for p in paragraphs if isinstance(p, dict) and p.get('text')])
                logger.info(f"[INGESTION] [STEP 1] Usando texto de paragraphs ({len(text_content)} caracteres)")
            
            # Si hay tablas pero no están en el markdown, añadirlas
            if tables and not markdown_content:
                logger.warning("[INGESTION] [STEP 1] Tablas encontradas pero no en markdown, añadiendo...")
                # Generar markdown básico para tablas
                table_markdowns = []
                for table in tables:
                    if isinstance(table, dict) and table.get("rows"):
                        rows = table.get("rows", [])
                        headers = table.get("headers", [])
                        if headers or rows:
                            if not headers and rows:
                                headers = rows[0]
                                data_rows = rows[1:]
                            else:
                                data_rows = rows
                            
                            # Crear tabla markdown
                            if headers:
                                table_md = "| " + " | ".join([str(h) for h in headers]) + " |\n"
                                table_md += "| " + " | ".join(["---"] * len(headers)) + " |\n"
                                for row in data_rows[:50]:  # Limitar a 50 filas
                                    row_cells = [str(cell) for cell in row[:len(headers)]]
                                    while len(row_cells) < len(headers):
                                        row_cells.append("")
                                    table_md += "| " + " | ".join(row_cells) + " |\n"
                                table_markdowns.append(table_md)
                
                if table_markdowns:
                    text_content += "\n\n" + "\n\n".join(table_markdowns)
            
            logger.info(
                f"[INGESTION] [STEP 1] Parsed content: {len(text_content)} characters, "
                f"{len(paragraphs)} paragraphs, {len(headings)} headings, "
                f"{len(tables)} tables, {len(lists)} lists, "
                f"{len(parsed.get('images', []))} images",
                extra={
                    "document_id": document_id,
                    "text_length": len(text_content),
                    "markdown_length": len(markdown_content) if markdown_content else 0,
                    "paragraphs_count": len(paragraphs),
                    "headings_count": len(headings),
                    "tables_count": len(tables),
                    "lists_count": len(lists),
                    "images_count": len(parsed.get('images', []))
                }
            )
        except asyncio.TimeoutError as timeout_error:
            parse_time = time.time() - parse_start
            logger.error(
                f"[INGESTION] [STEP 1] TIMEOUT in parsing after {parse_time:.2f}s (timeout was {PARSING_TIMEOUT}s)",
                exc_info=True,
                extra={
                    "document_id": document_id,
                    "timeout_seconds": PARSING_TIMEOUT,
                    "actual_time": round(parse_time, 2),
                    "error_type": "TimeoutError"
                }
            )
            raise ValueError(
                f"Parsing timeout: took more than {PARSING_TIMEOUT}s. "
                f"The file may be too large or corrupted."
            )
        except ValueError as ve:
            # Re-raise ValueError (ya tiene mensaje claro)
            logger.error(f"[INGESTION] [STEP 1] Parsing validation error: {ve}")
            raise
        except Exception as e:
            logger.error(
                f"[INGESTION] [STEP 1] ERROR in parsing: {e}",
                exc_info=True,
                extra={
                    "document_id": document_id,
                    "mime_type": mime_type,
                    "error_type": type(e).__name__
                }
            )
            raise ValueError(f"Parsing failed: {str(e)}")
        
        # Step 2: Chunk (con timeout)
        logger.info("=" * 80)
        logger.info("[INGESTION] [STEP 2] ========================================")
        logger.info("[INGESTION] [STEP 2] CHUNKING")
        logger.info("[INGESTION] [STEP 2] ========================================")
        logger.info(
            f"[INGESTION] [STEP 2] Starting chunking: {len(parsed.get('paragraphs', []))} paragraphs, "
            f"{len(parsed.get('headings', []))} headings",
            extra={
                "document_id": document_id,
                "paragraphs_count": len(parsed.get('paragraphs', [])),
                "headings_count": len(parsed.get('headings', []))
            }
        )
        chunk_start = time.time()
        
        try:
            chunks = await asyncio.wait_for(
                self.chunker.chunk(parsed),
                timeout=CHUNKING_TIMEOUT
            )
            chunk_time = time.time() - chunk_start
            logger.info(f"[INGESTION] [STEP 2] Chunking completed in {chunk_time:.2f}s: {len(chunks)} chunks")
            
            # CRÍTICO: Si solo hay 1 chunk, advertir y mostrar detalles
            if len(chunks) == 1:
                chunk_content = chunks[0].content if chunks else ''
                logger.warning(
                    f"[INGESTION] [STEP 2] ⚠️  WARNING: Only 1 chunk generated! "
                    f"Chunk size: {len(chunk_content)} chars. "
                    f"MIN_CHUNK_SIZE={MIN_CHUNK_SIZE}, MAX_CHUNK_SIZE={MAX_CHUNK_SIZE}. "
                    f"This may indicate: "
                    f"1) Document too small, "
                    f"2) Parsing only extracted 1 paragraph, "
                    f"3) Chunking logic issue",
                    extra={
                        "document_id": document_id,
                        "chunks_count": 1,
                        "chunk_size": len(chunk_content),
                        "min_chunk_size": MIN_CHUNK_SIZE,
                        "max_chunk_size": MAX_CHUNK_SIZE,
                        "paragraphs_count": len(parsed.get('paragraphs', []))
                    }
                )
            
            if not chunks:
                logger.warning(
                    "[INGESTION] [STEP 2] WARNING: No chunks generated",
                    extra={
                        "document_id": document_id,
                        "paragraphs_count": len(parsed.get('paragraphs', [])),
                        "headings_count": len(parsed.get('headings', []))
                    }
                )
                raise ValueError("Chunking failed: no chunks generated. Document may be empty or too small.")
            
            # Validar chunks
            valid_chunks = [c for c in chunks if c.content and len(c.content.strip()) > 0]
            if len(valid_chunks) != len(chunks):
                logger.warning(
                    f"[INGESTION] [STEP 2] Some chunks are empty: {len(chunks) - len(valid_chunks)} empty chunks removed",
                    extra={"document_id": document_id}
                )
                chunks = valid_chunks
            
            if not chunks:
                raise ValueError("Chunking failed: all chunks are empty")
            
            total_chars = sum(len(c.content) for c in chunks)
            avg_chunk_size = total_chars / len(chunks) if chunks else 0
            logger.info(
                f"[INGESTION] [STEP 2] Chunking stats: total_chars={total_chars}, "
                f"avg_chunk_size={avg_chunk_size:.0f} chars, chunks={len(chunks)}",
                extra={
                    "document_id": document_id,
                    "total_chars": total_chars,
                    "avg_chunk_size": round(avg_chunk_size, 0),
                    "chunks_count": len(chunks)
                }
            )
        except asyncio.TimeoutError:
            chunk_time = time.time() - chunk_start
            logger.error(
                f"[INGESTION] [STEP 2] TIMEOUT in chunking after {chunk_time:.2f}s",
                extra={
                    "document_id": document_id,
                    "timeout_seconds": CHUNKING_TIMEOUT,
                    "actual_time": round(chunk_time, 2)
                }
            )
            raise ValueError(f"Chunking timeout: took more than {CHUNKING_TIMEOUT}s")
        except ValueError as ve:
            # Re-raise ValueError (ya tiene mensaje claro)
            logger.error(f"[INGESTION] [STEP 2] Chunking validation error: {ve}")
            raise
        except Exception as e:
            logger.error(
                f"[INGESTION] [STEP 2] ERROR in chunking: {e}",
                exc_info=True,
                extra={
                    "document_id": document_id,
                    "error_type": type(e).__name__
                }
            )
            raise ValueError(f"Chunking failed: {str(e)}")
        
        if not chunks:
            logger.error("No chunks created from document - marking as failed")
            return {
                'document_id': document_id,
                'chunks_created': 0,
                'embeddings_generated': 0,
                'status': 'failed',
                'error': 'No chunks created from document - document may be empty or unparseable',
                'warning': 'No chunks created from document'
            }
        
        # Step 3: Generate embeddings (optimizado en batch)
        logger.info("=" * 60)
        logger.info("[INGESTION] [STEP 3] EMBEDDING GENERATION")
        logger.info("=" * 60)
        logger.info(f"[INGESTION] [STEP 3] Processing {len(chunks)} chunks for embeddings")
        embed_start = time.time()
        
        try:
            logger.info("[INGESTION] [STEP 3] Initializing EmbeddingService...")
            await self.embedding_service.initialize()
            logger.info("[INGESTION] [STEP 3] EmbeddingService initialized")
            
            # OPTIMIZACIÓN: Usar caché de embeddings antes de generar
            chunk_texts = [chunk.content for chunk in chunks]
            batch_size = BATCH_SIZE_EMBEDDINGS
            all_embeddings = []
            num_batches = (len(chunk_texts) + batch_size - 1) // batch_size
            
            logger.info(f"[INGESTION] [STEP 3] Processing {num_batches} batches of {batch_size} chunks...")
            logger.info("[INGESTION] [STEP 3] Checking embedding cache...")
            
            # OPTIMIZACIÓN: Procesar batches en paralelo (configurable via MAX_CONCURRENT_EMBEDDINGS)
            semaphore = asyncio.Semaphore(MAX_CONCURRENT_EMBEDDINGS)  # Máximo batches en paralelo (default: 8)
            
            async def process_batch(batch_idx, batch_texts):
                async with semaphore:
                    try:
                        logger.info(
                            f"[INGESTION] [STEP 3] Processing batch {batch_idx + 1}/{num_batches} ({len(batch_texts)} chunks)...",
                            extra={
                                "document_id": document_id,
                                "batch_idx": batch_idx + 1,
                                "batch_size": len(batch_texts)
                            }
                        )
                        # Generar embeddings con timeout
                        batch_embeddings = await asyncio.wait_for(
                            self.embedding_service.generate(batch_texts),
                            timeout=EMBEDDING_TIMEOUT
                        )
                        
                        # Validar embeddings generados
                        if not batch_embeddings:
                            raise ValueError(f"Batch {batch_idx + 1} returned empty embeddings")
                        
                        if len(batch_embeddings) != len(batch_texts):
                            raise ValueError(
                                f"Batch {batch_idx + 1}: expected {len(batch_texts)} embeddings, "
                                f"got {len(batch_embeddings)}"
                            )
                        
                        # Validar dimensiones
                        expected_dims = EMBEDDING_DIMENSIONS
                        for i, emb in enumerate(batch_embeddings):
                            if not emb or len(emb) != expected_dims:
                                raise ValueError(
                                    f"Batch {batch_idx + 1}, embedding {i}: expected {expected_dims} dimensions, "
                                    f"got {len(emb) if emb else 0}"
                                )
                        
                        # Almacenar en caché de memoria para reutilización inmediata
                        self.embedding_cache.store_embeddings_batch(batch_texts, batch_embeddings)
                        logger.info(
                            f"[INGESTION] [STEP 3] Batch {batch_idx + 1}/{num_batches} completed: {len(batch_embeddings)} embeddings",
                            extra={
                                "document_id": document_id,
                                "batch_idx": batch_idx + 1,
                                "embeddings_count": len(batch_embeddings)
                            }
                        )
                        return batch_embeddings
                    except asyncio.TimeoutError:
                        logger.error(
                            f"[INGESTION] [STEP 3] TIMEOUT in batch {batch_idx + 1} after {EMBEDDING_TIMEOUT}s",
                            extra={
                                "document_id": document_id,
                                "batch_idx": batch_idx + 1,
                                "timeout_seconds": EMBEDDING_TIMEOUT
                            }
                        )
                        raise ValueError(f"Embedding generation timeout for batch {batch_idx + 1}")
                    except Exception as batch_error:
                        logger.error(
                            f"[INGESTION] [STEP 3] ERROR in batch {batch_idx + 1}: {batch_error}",
                            exc_info=True,
                            extra={
                                "document_id": document_id,
                                "batch_idx": batch_idx + 1,
                                "error_type": type(batch_error).__name__
                            }
                        )
                        # No retornar embeddings vacíos - dejar que falle el batch
                        raise
            
            # Crear todas las tareas de batches
            batch_tasks = []
            for i in range(0, len(chunk_texts), batch_size):
                batch = chunk_texts[i:i + batch_size]
                batch_num = i // batch_size
                batch_tasks.append(process_batch(batch_num, batch))
            
            # Procesar todos los batches en paralelo
            batch_results = await asyncio.gather(*batch_tasks, return_exceptions=True)
            
            # Combinar resultados y validar
            failed_batches = []
            for batch_idx, result in enumerate(batch_results):
                if isinstance(result, Exception):
                    failed_batches.append((batch_idx + 1, result))
                    logger.error(
                        f"[INGESTION] [STEP 3] CRITICAL: Batch {batch_idx + 1} failed with exception: {result}",
                        exc_info=True,
                        extra={
                            "document_id": document_id,
                            "batch_idx": batch_idx + 1,
                            "error_type": type(result).__name__
                        }
                    )
                else:
                    if not result:
                        failed_batches.append((batch_idx + 1, "Empty result"))
                        logger.error(
                            f"[INGESTION] [STEP 3] CRITICAL: Batch {batch_idx + 1} returned empty result",
                            extra={"document_id": document_id, "batch_idx": batch_idx + 1}
                        )
                    else:
                        all_embeddings.extend(result)
            
            # CRÍTICO: Si algún batch falló, lanzar error
            if failed_batches:
                error_msg = f"CRITICAL: {len(failed_batches)} batches failed: {failed_batches}"
                logger.error(
                    f"[INGESTION] [STEP 3] {error_msg}",
                    extra={
                        "document_id": document_id,
                        "failed_batches": failed_batches,
                        "total_batches": num_batches,
                        "successful_embeddings": len(all_embeddings),
                        "expected_embeddings": len(chunk_texts)
                    }
                )
                raise ValueError(
                    f"Embedding generation failed: {len(failed_batches)}/{num_batches} batches failed. "
                    f"Expected {len(chunk_texts)} embeddings, got {len(all_embeddings)}"
                )
            
            embed_time = time.time() - embed_start
            logger.info(
                f"[INGESTION] [STEP 3] Embeddings generated in {embed_time:.2f}s. "
                f"Batches: {num_batches}/{num_batches} successful, "
                f"Total embeddings: {len(all_embeddings)}",
                extra={
                    "document_id": document_id,
                    "embed_time_seconds": round(embed_time, 2),
                    "batches_count": num_batches,
                    "embeddings_count": len(all_embeddings),
                    "embedding_dimensions": len(all_embeddings[0]) if all_embeddings else 0
                }
            )
            
            # CRÍTICO: Validación estricta de sincronización
            if len(all_embeddings) != len(chunks):
                error_msg = (
                    f"CRITICAL MISMATCH: {len(all_embeddings)} embeddings for {len(chunks)} chunks. "
                    f"Difference: {abs(len(all_embeddings) - len(chunks))}"
                )
                logger.error(
                    f"[INGESTION] [STEP 3] {error_msg}",
                    extra={
                        "document_id": document_id,
                        "chunks_count": len(chunks),
                        "embeddings_count": len(all_embeddings),
                        "difference": abs(len(all_embeddings) - len(chunks))
                    }
                )
                raise ValueError(
                    f"Embedding-chunk mismatch: Expected {len(chunks)} embeddings, got {len(all_embeddings)}. "
                    f"This is a critical error that must be fixed."
                )
            
            if len(all_embeddings) == 0:
                raise ValueError("No embeddings generated. Verify OPENROUTER_API_KEY in .env")
            
            logger.info(
                f"[INGESTION] [STEP 3] ✓ Synchronization verified: {len(chunks)} chunks = {len(all_embeddings)} embeddings",
                extra={
                    "document_id": document_id,
                    "chunks_count": len(chunks),
                    "embeddings_count": len(all_embeddings)
                }
            )
        except Exception as e:
            logger.error(f"CRITICAL ERROR generating embeddings: {e}", exc_info=True)
            logger.error("Possible causes:")
            logger.error("  1. OPENROUTER_API_KEY not configured in .env")
            logger.error("  2. OpenRouter API not available")
            logger.error("  3. Network or timeout issue")
            logger.error("  4. Embedding model not available")
            raise
        
        # Step 4: Obtener información del documento y tenant para metadata rica
        from sqlalchemy import select
        from sqlalchemy.orm import Session
        from backend.src.database.models import Document, Tenant
        from backend.src.database.connection import sync_engine
        
        # Obtener información del documento y tenant
        document_info = None
        tenant_info = None
        try:
            with Session(sync_engine) as db_sync:
                doc_result = db_sync.execute(
                    select(Document, Tenant).join(Tenant, Document.tenant_id == Tenant.id).where(Document.id == uuid.UUID(document_id))
                )
                row = doc_result.first()
                if row:
                    document_info = row[0]
                    tenant_info = row[1]
        except Exception as e:
            logger.warning(f"Could not retrieve document information: {e}", exc_info=True)
        
        # Preparar metadata rica base para todos los chunks
        rich_metadata_base = {
            # Información del documento
            'document_id': str(document_id),
            'document_title': document_info.title if document_info else metadata.get('file_name', ''),
            'document_type': document_info.mime_type if document_info else metadata.get('mime_type', ''),
            'document_source': document_info.source_type if document_info else 'file',
            'document_created_at': str(document_info.created_at) if document_info else None,
            
            # Información de la empresa/tenant
            'tenant_id': str(metadata.get('tenant_id', '')),
            'company_name': tenant_info.name if tenant_info else metadata.get('company_name', ''),
            'company_slug': tenant_info.slug if tenant_info else metadata.get('company_slug', ''),
        }
        
        # Step 5: Guardar chunks en PostgreSQL PRIMERO (para obtener IDs reales)
        logger.info("=" * 60)
        logger.info("[INGESTION] [STEP 5] SAVING CHUNKS TO POSTGRESQL (BULK)")
        logger.info("=" * 60)
        logger.info(f"[INGESTION] [STEP 5] Chunks to save: {len(chunks)}")
        db_start = time.time()
        try:
            from backend.src.database.connection import AsyncSessionLocal
            from backend.src.database.models import Chunk
            from sqlalchemy import select, func
            
            async with AsyncSessionLocal() as db_session:
                # Obtener tenant_id del documento
                from backend.src.database.models import Document
                import uuid as uuid_lib
                # Convertir document_id a UUID si es string
                doc_uuid = uuid_lib.UUID(document_id) if isinstance(document_id, str) else document_id
                
                logger.debug(f"Looking for document {doc_uuid} in DB...")
                doc_result = await db_session.execute(
                    select(Document).where(Document.id == doc_uuid)
                )
                doc = doc_result.scalar_one_or_none()
                
                if not doc:
                    logger.error(f"CRITICAL ERROR: Document {document_id} not found in DB")
                    raise Exception(f"Document {document_id} not found in DB - cannot save chunks")
                
                tenant_id = doc.tenant_id
                logger.info(f"Document found: {doc.title}, Tenant ID: {tenant_id}")
                
                # OPTIMIZACIÓN: Obtener todos los chunks existentes de una vez
                existing_chunks_result = await db_session.execute(
                    select(Chunk).where(Chunk.document_id == doc_uuid)
                )
                existing_chunks = {chunk.chunk_index: chunk for chunk in existing_chunks_result.scalars().all()}
                logger.debug(f"Existing chunks: {len(existing_chunks)}")
                
                # Preparar datos para bulk insert/update
                embedding_provider_name = self.embedding_service.provider.__class__.__name__ if self.embedding_service.provider else None
                embedding_model_name = getattr(self.embedding_service.provider, 'model', None) if self.embedding_service.provider else None
                
                chunks_to_insert = []
                chunks_to_update = []
                
                # CRÍTICO: Validar sincronización antes de guardar en DB
                if len(chunks) != len(all_embeddings):
                    error_msg = (
                        f"CRITICAL: Cannot save chunks to DB - mismatch: "
                        f"{len(chunks)} chunks vs {len(all_embeddings)} embeddings"
                    )
                    logger.error(
                        f"[INGESTION] [STEP 5] {error_msg}",
                        extra={
                            "document_id": document_id,
                            "chunks_count": len(chunks),
                            "embeddings_count": len(all_embeddings)
                        }
                    )
                    raise ValueError(error_msg)
                
                logger.info(
                    f"[INGESTION] [STEP 5] Saving {len(chunks)} chunks with {len(all_embeddings)} embeddings (synchronized)",
                    extra={
                        "document_id": document_id,
                        "chunks_count": len(chunks),
                        "embeddings_count": len(all_embeddings)
                    }
                )
                
                for i, (chunk, embedding) in enumerate(zip(chunks, all_embeddings)):
                    # Calcular hash del contenido
                    content_hash = hashlib.sha256(chunk.content.encode('utf-8')).hexdigest()
                    
                    # Construir metadata rica combinando base + metadata del chunk
                    chunk_metadata = chunk.metadata or {}
                    rich_metadata_to_save = {
                        **rich_metadata_base,  # Metadata base del documento/tenant
                        **chunk_metadata,  # Metadata específica del chunk
                        'chunk_index': chunk.chunk_index,
                        'chunk_type': chunk.chunk_type,
                        # Preservar metadata de páginas (ahora viene del chunking)
                        'page': chunk_metadata.get('page'),  # Página del chunk
                        'page_end': chunk_metadata.get('page_end'),  # Última página si span múltiples
                        'page_number': chunk_metadata.get('page') or chunk_metadata.get('page_number'),  # Compatibilidad
                        'source': chunk_metadata.get('source', 'unknown'),  # pdf-text, pdf-ocr, pdf-hybrid
                        'has_ocr': chunk_metadata.get('has_ocr', False),
                        'has_text': chunk_metadata.get('has_text', False),
                        'section': chunk_metadata.get('section'),
                        'heading': chunk_metadata.get('heading'),
                        'heading_level': chunk_metadata.get('heading_level'),
                    }
                    
                    if chunk.chunk_index in existing_chunks:
                        # Actualizar chunk existente
                        existing_chunk = existing_chunks[chunk.chunk_index]
                        existing_chunk.content = chunk.content
                        existing_chunk.content_hash = content_hash
                        existing_chunk.chunk_type = chunk.chunk_type
                        existing_chunk.chunk_metadata = rich_metadata_to_save
                        existing_chunk.has_embedding = True
                        existing_chunk.embedding_provider = embedding_provider_name
                        existing_chunk.embedding_model = embedding_model_name
                        chunks_to_update.append(existing_chunk)
                    else:
                        # Nuevo chunk para insertar
                        chunks_to_insert.append({
                            'id': uuid.uuid4(),
                            'tenant_id': tenant_id,
                            'document_id': doc_uuid,
                            'chunk_index': chunk.chunk_index,
                            'content': chunk.content,
                            'content_hash': content_hash,
                            'chunk_type': chunk.chunk_type,
                            'chunk_metadata': rich_metadata_to_save,
                            'has_embedding': True,
                            'embedding_provider': embedding_provider_name,
                            'embedding_model': embedding_model_name
                        })
                
                # OPTIMIZACIÓN: Bulk insert para nuevos chunks usando bulk_save_objects
                if chunks_to_insert:
                    logger.info(f"[INGESTION] [STEP 5] Inserting {len(chunks_to_insert)} new chunks (bulk)...")
                    # Crear objetos Chunk para bulk insert
                    new_chunk_objects = [
                        Chunk(
                            id=chunk_data['id'],
                            tenant_id=chunk_data['tenant_id'],
                            document_id=chunk_data['document_id'],
                            chunk_index=chunk_data['chunk_index'],
                            content=chunk_data['content'],
                            content_hash=chunk_data['content_hash'],
                            chunk_type=chunk_data['chunk_type'],
                            chunk_metadata=chunk_data['chunk_metadata'],
                            has_embedding=chunk_data['has_embedding'],
                            embedding_provider=chunk_data['embedding_provider'],
                            embedding_model=chunk_data['embedding_model']
                        )
                        for chunk_data in chunks_to_insert
                    ]
                    db_session.add_all(new_chunk_objects)
                
                # Los updates ya están en la sesión (SQLAlchemy los detecta automáticamente)
                if chunks_to_update:
                    logger.info(f"[INGESTION] [STEP 5] Updating {len(chunks_to_update)} existing chunks...")
                
                # Commit único para todos los cambios
                try:
                    await db_session.commit()
                    db_time = time.time() - db_start
                    logger.info(
                        f"[INGESTION] [STEP 5] Chunks saved in {db_time:.2f}s (BULK). "
                        f"New: {len(chunks_to_insert)}, Updated: {len(chunks_to_update)}, Total: {len(chunks)}"
                    )
                    
                    # CRÍTICO: Obtener los IDs reales de los chunks guardados
                    # Esto es necesario para relacionar correctamente con Qdrant
                    saved_chunks_result = await db_session.execute(
                        select(Chunk).where(Chunk.document_id == doc_uuid)
                    )
                    saved_chunks = saved_chunks_result.scalars().all()
                    
                    # Crear mapa de chunk_index -> chunk_id (ID real de PostgreSQL)
                    chunk_id_map = {chunk.chunk_index: str(chunk.id) for chunk in saved_chunks}
                    logger.info(f"[INGESTION] [STEP 5] Chunk IDs obtained from PostgreSQL: {len(chunk_id_map)} chunks with real IDs")
                    
                    # GUARDAR EN INSTANCIA para usar después en Qdrant
                    self._chunk_id_map = chunk_id_map
                    logger.info("[INGESTION] [STEP 5] chunk_id_map saved in instance for Qdrant")
                    
                    # Verificación rápida
                    verification = await db_session.execute(
                        select(func.count(Chunk.id))
                        .where(Chunk.document_id == doc_uuid)
                    )
                    actual_count = verification.scalar() or 0
                    logger.info(f"[INGESTION] [STEP 5] Verification: {actual_count} chunks in DB for this document")
                    
                    if actual_count == 0 and len(chunks) > 0:
                        logger.error(f"[INGESTION] [STEP 5] CRITICAL: Attempted to save {len(chunks)} chunks but 0 in DB")
                        raise Exception(f"Chunks not saved in DB - commit failed silently")
                except Exception as commit_error:
                    logger.error(f"ERROR IN COMMIT: {commit_error}", exc_info=True)
                    await db_session.rollback()
                    raise
        except Exception as e:
            logger.error(f"ERROR SAVING CHUNKS TO DB: {e}", exc_info=True)
            raise
        
        # Step 6: Indexar en Qdrant - SIEMPRE insertar si hay chunks y embeddings
        logger.info("=" * 80)
        logger.info("[INGESTION] [STEP 6] ========================================")
        logger.info("[INGESTION] [STEP 6] INDEXING IN QDRANT")
        logger.info("[INGESTION] [STEP 6] ========================================")
        logger.info(f"[INGESTION] [STEP 6] Chunks: {len(chunks) if chunks else 0}, Embeddings: {len(all_embeddings) if all_embeddings else 0}")
        logger.info(f"[INGESTION] [STEP 6] Chunks type: {type(chunks)}, is None: {chunks is None}")
        logger.info(f"[INGESTION] [STEP 6] Embeddings type: {type(all_embeddings)}, is None: {all_embeddings is None}")
        logger.info(f"[INGESTION] [STEP 6] Condition: chunks={bool(chunks)}, all_embeddings={bool(all_embeddings)}")
        logger.info(f"[INGESTION] [STEP 6] Metadata keys: {list(metadata.keys()) if metadata else 'None'}")
        logger.info(f"[INGESTION] [STEP 6] uploaded_by in metadata: {'uploaded_by' in metadata if metadata else False}")
        if metadata:
            logger.info(f"[INGESTION] [STEP 6] uploaded_by value: {metadata.get('uploaded_by', 'NOT FOUND')}")
        
        # CRÍTICO: SIEMPRE intentar insertar si hay chunks y embeddings (sin más condiciones)
        if chunks and all_embeddings:
            logger.info("[INGESTION] [STEP 6] ✓✓✓ CONDITION MET - PROCEEDING WITH QDRANT INSERTION ✓✓✓")
            logger.info("[INGESTION] [STEP 6] ✓ Condition met - proceeding with Qdrant insertion")
            logger.info(f"[INGESTION] [STEP 6] Preparing {len(chunks)} vectors for Qdrant...")
            index_start = time.time()
            
            # Obtener chunk_id_map de la instancia o de PostgreSQL
            chunk_id_map = getattr(self, '_chunk_id_map', None)
            if not chunk_id_map:
                logger.info("[INGESTION] [STEP 6] Fetching chunk IDs from PostgreSQL...")
                try:
                    async with AsyncSessionLocal() as db_session:
                        doc_uuid = uuid.UUID(document_id)
                        saved_chunks_result = await db_session.execute(
                            select(Chunk).where(Chunk.document_id == doc_uuid)
                        )
                        saved_chunks = saved_chunks_result.scalars().all()
                        chunk_id_map = {chunk.chunk_index: str(chunk.id) for chunk in saved_chunks}
                        logger.info(f"[INGESTION] [STEP 6] Found {len(chunk_id_map)} chunk IDs in PostgreSQL")
                except Exception as e:
                    logger.warning(f"[INGESTION] [STEP 6] Could not get chunk IDs from DB: {e}")
                    chunk_id_map = {}
            
            # CRÍTICO: Validar sincronización antes de construir vectores
            if len(chunks) != len(all_embeddings):
                error_msg = (
                    f"CRITICAL: Cannot build vectors - mismatch: "
                    f"{len(chunks)} chunks vs {len(all_embeddings)} embeddings"
                )
                logger.error(
                    f"[INGESTION] [STEP 6] {error_msg}",
                    extra={
                        "document_id": document_id,
                        "chunks_count": len(chunks),
                        "embeddings_count": len(all_embeddings)
                    }
                )
                raise ValueError(error_msg)
            
            logger.info(
                f"[INGESTION] [STEP 6] Building {len(chunks)} vectors for Qdrant insertion",
                extra={
                    "document_id": document_id,
                    "vectors_count": len(chunks),
                    "chunk_id_map_size": len(chunk_id_map)
                }
            )
            
            # Construir vectores - CRÍTICO: usar enumerate para tracking
            vectors = []
            skipped_vectors = 0
            for i, (chunk, embedding) in enumerate(zip(chunks, all_embeddings)):
                # Obtener ID del chunk
                chunk_id_real = chunk_id_map.get(chunk.chunk_index) if chunk_id_map else None
                
                # Si no hay ID, generar uno determinístico
                if not chunk_id_real:
                    namespace_uuid = uuid.UUID('6ba7b810-9dad-11d1-80b4-00c04fd430c8')
                    chunk_id_real = str(uuid.uuid5(namespace_uuid, f"{document_id}_{chunk.chunk_index}"))
                    logger.debug(f"[INGESTION] [STEP 6] Generated ID for chunk_index {chunk.chunk_index}: {chunk_id_real}")
                
                # Extraer metadata rica del chunk
                chunk_metadata = chunk.metadata or {}
                
                # Construir metadata completa
                rich_metadata = {
                    **rich_metadata_base,  # Metadata base del documento/tenant
                    **chunk_metadata,  # Metadata específica del chunk
                    
                    # Información del chunk
                    'chunk_index': chunk.chunk_index,
                    'chunk_type': chunk.chunk_type,
                    
                    # Información de posición (preservada del parsing y chunking)
                    'page': chunk_metadata.get('page'),  # Página principal
                    'page_end': chunk_metadata.get('page_end'),  # Última página si span múltiples
                    'page_number': chunk_metadata.get('page') or chunk_metadata.get('page_number'),  # Compatibilidad
                    'source': chunk_metadata.get('source', 'unknown'),  # pdf-text, pdf-ocr, pdf-hybrid, etc.
                    'has_ocr': chunk_metadata.get('has_ocr', False),
                    'has_text': chunk_metadata.get('has_text', False),
                    'section': chunk_metadata.get('section'),
                    'heading': chunk_metadata.get('heading'),
                    'heading_level': chunk_metadata.get('heading_level'),
                }
                
                vectors.append({
                    'chunk_id': chunk_id_real,  # ID REAL de PostgreSQL
                    'document_id': document_id,
                    'embedding': embedding,
                    'content': chunk.content,
                    'chunk_index': chunk.chunk_index,
                    'chunk_type': chunk.chunk_type,
                    'metadata': rich_metadata,  # Metadata rica con toda la información
                    'acl_users': metadata.get('acl', {}).get('users', []),
                    'acl_groups': metadata.get('acl', {}).get('groups', []),
                    'acl_roles': metadata.get('acl', {}).get('roles', [])
                })
                
                # Log cada 10 vectores para tracking
                if (i + 1) % 10 == 0 or (i + 1) == len(chunks):
                    logger.debug(
                        f"[INGESTION] [STEP 6] Built {i + 1}/{len(chunks)} vectors. "
                        f"Last chunk_id: {chunk_id_real}, embedding_dim: {len(embedding) if embedding else 0}"
                    )
            
            # CRÍTICO: Validar que se construyeron todos los vectores
            if len(vectors) != len(chunks):
                error_msg = (
                    f"CRITICAL: Vector construction mismatch: "
                    f"Expected {len(chunks)} vectors, built {len(vectors)}. "
                    f"Skipped: {skipped_vectors}"
                )
                logger.error(
                    f"[INGESTION] [STEP 6] {error_msg}",
                    extra={
                        "document_id": document_id,
                        "chunks_count": len(chunks),
                        "vectors_built": len(vectors),
                        "skipped_vectors": skipped_vectors
                    }
                )
                raise ValueError(error_msg)
            
            logger.info(
                f"[INGESTION] [STEP 6] ✓ Vector construction complete: {len(vectors)} vectors built from {len(chunks)} chunks",
                extra={
                    "document_id": document_id,
                    "vectors_count": len(vectors),
                    "chunks_count": len(chunks)
                }
            )
            
            if vectors:
                try:
                    # Validar que hay embeddings
                    if not vectors[0].get('embedding'):
                        raise Exception("Los vectores no tienen embeddings. Verifica que se generaron correctamente.")
                    
                    dimensions = len(vectors[0]['embedding'])
                    logger.info(f"[INGESTION] [STEP 6] Dimensions: {dimensions}")
                    # ✅ ARQUITECTURA: Usar tenant_id consistentemente (multi-tenant isolation)
                    logger.info(f"[INGESTION] [STEP 6] Tenant ID: {self.tenant_id}")
                    
                    # Asegurar que la colección existe (por tenant)
                    logger.info(f"[INGESTION] [STEP 6] Verifying/creating collection for tenant {self.tenant_id}...")
                    try:
                        await self.vector_service.ensure_collection(self.tenant_id, dimensions)
                        logger.info("[INGESTION] [STEP 6] Collection verified/created successfully")
                    except Exception as coll_error:
                        logger.error(f"[INGESTION] [STEP 6] Error verifying/creating collection: {coll_error}", exc_info=True)
                        raise
                    
                    # CRÍTICO: Validación final antes de upsert
                    logger.info(
                        f"[INGESTION] [STEP 6] ========================================"
                    )
                    logger.info(
                        f"[INGESTION] [STEP 6] FINAL VALIDATION BEFORE QDRANT UPSERT"
                    )
                    logger.info(
                        f"[INGESTION] [STEP 6] Vectors to insert: {len(vectors)}"
                    )
                    logger.info(
                        f"[INGESTION] [STEP 6] Tenant ID: {self.tenant_id}"
                    )
                    logger.info(
                        f"[INGESTION] [STEP 6] Collection: tenant_{self.tenant_id}_chunks"
                    )
                    logger.info(
                        f"[INGESTION] [STEP 6] Sample vector IDs (first 5): {[v.get('chunk_id') for v in vectors[:5]]}"
                    )
                    logger.info(
                        f"[INGESTION] [STEP 6] ========================================"
                    )
                    
                    # Indexar vectores con IDs reales (en colección del tenant)
                    logger.info(f"[INGESTION] [STEP 6] Indexing {len(vectors)} vectors with real PostgreSQL IDs...")
                    try:
                        await self.vector_service.upsert_vectors(self.tenant_id, vectors)
                        logger.info(
                            f"[INGESTION] [STEP 6] ✓✓✓ UPSERT COMPLETED SUCCESSFULLY ✓✓✓",
                            extra={
                                "document_id": document_id,
                                "vectors_inserted": len(vectors),
                                "tenant_id": self.tenant_id
                            }
                        )
                    except Exception as upsert_error:
                        logger.error(
                            f"[INGESTION] [STEP 6] ✗✗✗ CRITICAL ERROR IN UPSERT_VECTORS ✗✗✗",
                            exc_info=True,
                            extra={
                                "document_id": document_id,
                                "vectors_count": len(vectors),
                                "user_id": user_id,
                                "error_type": type(upsert_error).__name__,
                                "error_message": str(upsert_error)
                            }
                        )
                        # CRÍTICO: Re-lanzar la excepción - NO continuar silenciosamente
                        raise
                    
                    index_time = time.time() - index_start
                    logger.info(
                        f"[INGESTION] [STEP 6] Vectors indexed in Qdrant in {index_time:.2f}s. "
                        f"Total: {len(vectors)} vectors indexed. PostgreSQL-Qdrant relationship established."
                    )
                    
                except Exception as e:
                    index_time = time.time() - index_start
                    logger.error("=" * 80)
                    logger.error("[INGESTION] [STEP 6] ========================================")
                    logger.error("[INGESTION] [STEP 6] CRITICAL ERROR INDEXING IN QDRANT")
                    logger.error("[INGESTION] [STEP 6] ========================================")
                    logger.error(f"[INGESTION] [STEP 6] Error after {index_time:.2f}s: {e}")
                    logger.error(f"[INGESTION] [STEP 6] Error type: {type(e).__name__}")
                    logger.error(f"[INGESTION] [STEP 6] Vectors prepared: {len(vectors)}")
                    logger.error(f"[INGESTION] [STEP 6] User ID: {metadata.get('uploaded_by', 'NOT FOUND')}")
                    logger.error(f"[INGESTION] [STEP 6] Tenant ID: {self.tenant_id}")
                    logger.error("[INGESTION] [STEP 6] Full traceback:")
                    import traceback
                    logger.error(traceback.format_exc())
                    logger.error("=" * 80)
                    # CRÍTICO: Re-lanzar la excepción para que el error se propague
                    # NO continuar silenciosamente - esto causa que los chunks no se inserten
                    raise
            else:
                logger.error(f"[INGESTION] [STEP 6] No vectors created! Chunks: {len(chunks)}, Embeddings: {len(all_embeddings)}")
        else:
            logger.error("=" * 60)
            logger.error("[INGESTION] [STEP 6] ✗ CONDITION NOT MET - SKIPPING QDRANT INSERTION")
            logger.error("=" * 60)
            logger.error(f"[INGESTION] [STEP 6] chunks is None or empty: {chunks is None or (isinstance(chunks, list) and len(chunks) == 0)}")
            logger.error(f"[INGESTION] [STEP 6] all_embeddings is None or empty: {all_embeddings is None or (isinstance(all_embeddings, list) and len(all_embeddings) == 0)}")
            logger.error(f"[INGESTION] [STEP 6] chunks value: {chunks}")
            logger.error(f"[INGESTION] [STEP 6] all_embeddings value: {all_embeddings}")
            logger.error("=" * 60)
        
        # Step 7: Extraer señales de los chunks (pipeline paralelo, no bloquea)
        logger.info("=" * 80)
        logger.info("[INGESTION] [STEP 7] ========================================")
        logger.info("[INGESTION] [STEP 7] SIGNAL EXTRACTION")
        logger.info("[INGESTION] [STEP 7] ========================================")
        signal_start = time.time()
        
        try:
            # CRÍTICO: Asegurar que chunk_id_map y rich_metadata_base estén disponibles
            # Obtener chunk_id_map de la instancia o de PostgreSQL
            signal_chunk_id_map = getattr(self, '_chunk_id_map', None)
            if not signal_chunk_id_map:
                logger.info("[INGESTION] [STEP 7] Fetching chunk IDs from PostgreSQL for signal extraction...")
                try:
                    async with AsyncSessionLocal() as db_session:
                        doc_uuid = uuid.UUID(document_id)
                        saved_chunks_result = await db_session.execute(
                            select(Chunk).where(Chunk.document_id == doc_uuid)
                        )
                        saved_chunks = saved_chunks_result.scalars().all()
                        signal_chunk_id_map = {chunk.chunk_index: str(chunk.id) for chunk in saved_chunks}
                        logger.info(f"[INGESTION] [STEP 7] Found {len(signal_chunk_id_map)} chunk IDs in PostgreSQL")
                except Exception as e:
                    logger.warning(f"[INGESTION] [STEP 7] Could not get chunk IDs from DB: {e}")
                    signal_chunk_id_map = {}
            
            # Asegurar que rich_metadata_base esté disponible (debe estar definido en STEP 4)
            # Verificar si está en el scope de la función (locals o globals)
            if 'rich_metadata_base' not in locals() and 'rich_metadata_base' not in globals():
                # Si no está disponible, crear uno básico
                logger.warning("[INGESTION] [STEP 7] rich_metadata_base not available, creating basic metadata")
                try:
                    from sqlalchemy import select
                    from sqlalchemy.orm import Session
                    from backend.src.database.models import Document, Tenant
                    from backend.src.database.connection import sync_engine
                    
                    document_info = None
                    tenant_info = None
                    with Session(sync_engine) as db_sync:
                        doc_result = db_sync.execute(
                            select(Document, Tenant).join(Tenant, Document.tenant_id == Tenant.id).where(Document.id == uuid.UUID(document_id))
                        )
                        row = doc_result.first()
                        if row:
                            document_info = row[0]
                            tenant_info = row[1]
                    
                    rich_metadata_base = {
                        'document_id': str(document_id),
                        'document_title': document_info.title if document_info else metadata.get('file_name', ''),
                        'document_type': document_info.mime_type if document_info else metadata.get('mime_type', ''),
                        'document_source': document_info.source_type if document_info else 'file',
                        'document_created_at': str(document_info.created_at) if document_info else None,
                        'tenant_id': str(metadata.get('tenant_id', '')),
                        'company_name': tenant_info.name if tenant_info else metadata.get('company_name', ''),
                        'company_slug': tenant_info.slug if tenant_info else metadata.get('company_slug', ''),
                    }
                except Exception as e:
                    logger.warning(f"[INGESTION] [STEP 7] Could not retrieve document/tenant info: {e}")
                    rich_metadata_base = {
                        'document_id': str(document_id),
                        'document_type': metadata.get('mime_type', 'unknown'),
                        'document_source': 'file',
                        'tenant_id': str(metadata.get('tenant_id', '')),
                    }
            
            all_signals = []
            
            # Extraer señales de cada chunk (en paralelo para no bloquear)
            async def extract_chunk_signals(chunk_idx, chunk_obj):
                try:
                    chunk_id_real = None
                    if signal_chunk_id_map and chunk_obj.chunk_index in signal_chunk_id_map:
                        chunk_id_real = str(signal_chunk_id_map[chunk_obj.chunk_index])
                    else:
                        # Generar ID determinístico si no está en el mapa
                        namespace_uuid = uuid.UUID('6ba7b810-9dad-11d1-80b4-00c04fd430c8')
                        chunk_id_real = str(uuid.uuid5(namespace_uuid, f"{document_id}_{chunk_obj.chunk_index}"))
                    
                    chunk_metadata_for_signal = {
                        'tenant_id': self.tenant_id,  # ✅ AÑADIDO
                        'document_id': document_id,
                        'chunk_id': chunk_id_real,
                        'chunk_index': chunk_obj.chunk_index,
                        'document_type': rich_metadata_base.get('document_type', 'unknown'),
                        'source': chunk_obj.metadata.get('source', 'chunk') if chunk_obj.metadata else 'chunk'
                    }
                    
                    signals = await self.signal_extractor.extract_signals_from_chunk(
                        chunk_obj.content,
                        chunk_metadata_for_signal,
                        self.tenant_id  # ✅ AÑADIDO: pasar tenant_id explícitamente
                    )
                    
                    return signals
                except Exception as e:
                    logger.warning(
                        f"[INGESTION] [STEP 7] Error extracting signals from chunk {chunk_idx}: {e}",
                        exc_info=True
                    )
                    return []
            
            # Procesar chunks en paralelo (máximo 5 simultáneos para no saturar)
            # NOTA: asyncio ya está importado en la cabecera del archivo
            semaphore = asyncio.Semaphore(5)
            
            async def process_chunk_with_semaphore(chunk_idx, chunk_obj):
                async with semaphore:
                    return await extract_chunk_signals(chunk_idx, chunk_obj)
            
            # Crear tareas para todos los chunks
            signal_tasks = [
                process_chunk_with_semaphore(i, chunk)
                for i, chunk in enumerate(chunks)
            ]
            
            # Ejecutar en paralelo
            signal_results = await asyncio.gather(*signal_tasks, return_exceptions=True)
            
            # Combinar resultados
            for result in signal_results:
                if isinstance(result, Exception):
                    logger.warning(f"[INGESTION] [STEP 7] Signal extraction task failed: {result}")
                    continue
                if isinstance(result, list):
                    all_signals.extend(result)
            
            # Guardar señales en batch
            if all_signals:
                try:
                    signal_ids = await save_signal_batch(all_signals, uuid.UUID(self.tenant_id))  # ✅ AÑADIDO: pasar tenant_id
                    signal_time = time.time() - signal_start
                    logger.info(
                        f"[INGESTION] [STEP 7] ✓ Signal extraction completed in {signal_time:.2f}s. "
                        f"Extracted {len(all_signals)} signals, saved {len(signal_ids)} to database",
                        extra={
                            "document_id": document_id,
                            "signals_count": len(all_signals),
                            "signal_time_seconds": round(signal_time, 2)
                        }
                    )
                except Exception as e:
                    logger.error(
                        f"[INGESTION] [STEP 7] Error saving signals to database: {e}",
                        exc_info=True
                    )
                    # No fallar el pipeline si las señales fallan
            else:
                logger.info(
                    f"[INGESTION] [STEP 7] No signals extracted from {len(chunks)} chunks",
                    extra={"document_id": document_id, "chunks_count": len(chunks)}
                )
                
        except Exception as e:
            logger.error(
                f"[INGESTION] [STEP 7] Error in signal extraction: {e}",
                exc_info=True
            )
            # No fallar el pipeline si la extracción de señales falla
        
        total_time = time.time() - start_time
        logger.info("=" * 60)
        logger.info(f"[INGESTION] Processing completed in {total_time:.2f}s")
        logger.info(f"[INGESTION] Final result: chunks={len(chunks)}, embeddings={len(all_embeddings)}, status=completed")
        logger.info("=" * 60)
        
        return {
            'document_id': document_id,
            'chunks_created': len(chunks),
            'embeddings_generated': len(all_embeddings),
            'status': 'completed',
            'processing_time_seconds': round(total_time, 2)
        }

