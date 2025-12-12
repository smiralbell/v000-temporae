"""Notion connector provider for real sync operations."""
from typing import Dict, Any, List, Optional
from uuid import UUID
from datetime import datetime, timezone
import httpx
import asyncio
import tiktoken

from backend.src.extractors.content_extractor import extract_notion_content
from backend.src.extractors.notion_advanced import NotionAdvancedExtractor
from backend.src.extractors.metadata_extractor import extract_basic_metadata, normalize_document_metadata, calculate_content_hash
from backend.src.extractors.notion_metadata_enricher import NotionMetadataEnricher
from backend.src.connectors.providers.notion_sync_manager import NotionSyncManager
from backend.src.connectors.providers.notion_embedding_enricher import NotionEmbeddingEnricher
from backend.src.chunking.chunker import ChunkerService
from backend.src.embeddings.service import EmbeddingService
from backend.src.vector.qdrant_service import QdrantVectorService
from backend.src.ingestion.service import IngestionService
from backend.src.repositories.document_repository import DocumentRepository
from backend.src.repositories.chunk_repository import ChunkRepository
from backend.src.auth.token_encryption import decrypt_token
from backend.src.utils.logging import get_logger
from backend.src.services.progress_tracker import get_progress_tracker, SyncStep
from backend.src.universal.mappers import build_universal_document_from_notion
from backend.src.universal.repository import upsert_universal_document

logger = get_logger(__name__)


class NotionConnector:
    """Notion connector for syncing documents."""
    
    def __init__(self, connector_db, decrypted_token: Dict[str, Any], db_session):
        """
        Initialize Notion connector.
        
        Args:
            connector_db: Connector database record
            decrypted_token: Decrypted OAuth token dict
            db_session: Database session
        """
        self.connector_db = connector_db
        self.access_token = decrypted_token.get('access_token')
        self.db = db_session
        self.tenant_id = connector_db.tenant_id
        self.connector_id = connector_db.id
        self.api_base = 'https://api.notion.com/v1'
        
        # Initialize services
        self.chunker = ChunkerService(str(self.tenant_id))
        self.embedding_service = EmbeddingService(str(self.tenant_id))
        self.vector_service = QdrantVectorService()
        self.ingestion_service = IngestionService(str(self.tenant_id))
        
        # Initialize advanced Notion extractor
        self.notion_extractor = NotionAdvancedExtractor(self.access_token)
        
        # Initialize metadata enricher
        self.metadata_enricher = NotionMetadataEnricher(self.access_token)
        
        # Initialize sync manager
        self.sync_manager = NotionSyncManager(self.db, self.tenant_id, self.connector_id)
    
    async def sync(self, sync_type: str = "full", max_results: Optional[int] = None) -> Dict[str, Any]:
        """
        Sync Notion pages with real-time progress tracking.
        
        Args:
            sync_type: 'full' or 'incremental'
        
        Returns:
            Dict with sync statistics
        """
        start_time = datetime.utcnow()
        
        # Log sync configuration prominently
        logger.info("=" * 80)
        logger.info(f"[NOTION SYNC] 🚀 INICIANDO SINCRONIZACIÓN")
        logger.info(f"[NOTION SYNC] Tipo: {sync_type.upper()}")
        logger.info(f"[NOTION SYNC] Tenant ID: {self.tenant_id}")
        logger.info(f"[NOTION SYNC] Connector ID: {self.connector_id}")
        if sync_type == "full":
            logger.info(f"[NOTION SYNC] ⚠️  MODO FULL - Todos los documentos serán re-procesados")
            logger.info(f"[NOTION SYNC] ⚠️  Se generarán chunks, embeddings y se subirán a Qdrant")
        else:
            logger.info(f"[NOTION SYNC] MODO INCREMENTAL - Solo documentos nuevos/modificados")
        logger.info("=" * 80)
        
        logger.info(
            f"Starting Notion sync for connector {self.connector_id}",
            extra={
                "connector_id": str(self.connector_id),
                "sync_type": sync_type
            }
        )
        
        # Initialize progress tracker (ya debería existir, creado por el endpoint)
        tracker = get_progress_tracker()
        
        # NO llamar a start_progress aquí - ya fue creado por el endpoint
        # Solo actualizar con el primer log
        await tracker.append_log(
            str(self.tenant_id),
            str(self.connector_id),
            "🔍 Iniciando búsqueda de contenido en Notion..."
        )
        
        stats = {
            "documents_found": 0,
            "documents_created": 0,
            "documents_updated": 0,
            "documents_deleted": 0,
            "documents_skipped": 0,
            "metadata_extracted": 0,
            "signals_extracted": 0,
            "chunks_generated": 0,
            "embeddings_generated": 0,
            "qdrant_vectors_upserted": 0,
            "pages_processed": 0,
            "pages_skipped": 0
        }
        
        try:
            # CRITICAL: Ensure Qdrant collection exists BEFORE any processing
            print(f"[NOTION SYNC] 🔧 Asegurando colección Qdrant para tenant {self.tenant_id}...", flush=True)
            await self.vector_service.ensure_collection(
                tenant_id=str(self.tenant_id),
                dimensions=1536
            )
            print(f"[NOTION SYNC] ✅ Colección Qdrant lista", flush=True)
            
            # Step 1: Search for pages using ADVANCED extractor
            await tracker.update_progress(
                str(self.tenant_id),
                str(self.connector_id),
                step=SyncStep.COUNTING_DOCUMENTS
            )
            await tracker.append_log(
                str(self.tenant_id),
                str(self.connector_id),
                "🔍 Buscando TODO el contenido accesible (páginas, databases, jerarquía)..."
            )
            
            # Use advanced extractor to get ALL content
            logger.info(f"[NOTION SYNC] 🚀 Usando extractor AVANZADO para obtener contenido completo")
            await tracker.append_log(
                str(self.tenant_id),
                str(self.connector_id),
                "🚀 Activando scraper avanzado de Notion..."
            )
            
            content_result = await self.notion_extractor.search_all_content()
            pages = content_result['pages']
            databases = content_result['databases']
            
            stats["documents_found"] = len(pages)
            stats["databases_found"] = len(databases)
            
            await tracker.update_progress(
                str(self.tenant_id),
                str(self.connector_id),
                total_documents=len(pages),
                step=SyncStep.PROCESSING_DOCUMENTS
            )
            await tracker.append_log(
                str(self.tenant_id),
                str(self.connector_id),
                f"✅ Encontradas {len(pages)} páginas y {len(databases)} databases en Notion"
            )
            
            logger.info(
                f"[NOTION SYNC] Tenant {self.tenant_id} - {len(pages)} páginas encontradas",
                extra={
                    "connector_id": str(self.connector_id),
                    "tenant_id": str(self.tenant_id),
                    "pages_found": len(pages)
                }
            )
            
            # Step 2: Process each page
            total_pages = len(pages)
            async with httpx.AsyncClient() as client:
                for idx, page in enumerate(pages, 1):
                    # ✅ VERIFICAR CANCELACIÓN EN CADA ITERACIÓN
                    current_progress = await tracker.get_progress(
                        str(self.tenant_id),
                        str(self.connector_id)
                    )
                    if current_progress and current_progress.cancelled:
                        logger.info(f"[NOTION SYNC] Sincronización cancelada por el usuario")
                        await tracker.append_log(
                            str(self.tenant_id),
                            str(self.connector_id),
                            "🛑 Sincronización cancelada por el usuario",
                            level="warning"
                        )
                        await tracker.finish_progress(
                            str(self.tenant_id),
                            str(self.connector_id),
                            status="cancelled"
                        )
                        break
                    
                    try:
                        page_id = page.get('id')
                        if not page_id:
                            continue
                        
                        # Get page title for logging using advanced extractor
                        page_title = self.notion_extractor._extract_title_from_properties(
                            page.get('properties', {})
                        ) or 'Untitled'
                        
                        # Update progress
                        await tracker.append_log(
                            str(self.tenant_id),
                            str(self.connector_id),
                            f"Procesando página {idx}/{total_pages}: {page_title[:50]}"
                        )
                        
                        # Always log page processing (critical for debugging)
                        print(f"[NOTION SYNC] Procesando página {idx}/{total_pages} - page_id={page_id}, title=\"{page_title[:50]}\"", flush=True)
                        logger.info(
                            f"[NOTION SYNC] Procesando página {idx}/{total_pages} - page_id={page_id}, title=\"{page_title[:50]}\"",
                            extra={
                                "connector_id": str(self.connector_id),
                                "page_id": page_id,
                                "page_index": idx,
                                "total_pages": total_pages
                            }
                        )
                        
                        # Check if document exists
                        existing_doc = await DocumentRepository.get_by_source_id(
                            self.db,
                            self.tenant_id,
                            self.connector_id,
                            page_id
                        )
                        
                        # Extract content - Get full metadata first using advanced extractor
                        try:
                            # Get enhanced metadata (includes hierarchy, parent info, etc.)
                            await tracker.append_log(
                                str(self.tenant_id),
                                str(self.connector_id),
                                f"📄 Extrayendo metadata completa y jerarquía para: {page_title[:40]}..."
                            )
                            
                            page_metadata = await self.notion_extractor.get_page_full_metadata(page_id)
                            
                            # ⚡ Obtener jerarquía completa para location_path
                            try:
                                hierarchy = await self.notion_extractor.get_page_hierarchy(page_id)
                                # Añadir jerarquía completa a page_metadata
                                if hierarchy:
                                    page_metadata['hierarchy'] = hierarchy
                                    page_metadata['hierarchy']['path'] = hierarchy.get('path', '')
                                    page_metadata['hierarchy']['parents'] = hierarchy.get('parents', [])
                            except Exception as hierarchy_error:
                                logger.warning(f"[NOTION SYNC] Error obteniendo jerarquía para page_id={page_id}: {hierarchy_error}")
                            
                            # Now extract actual content (blocks)
                            raw_content = await extract_notion_content(client, page_id, self.access_token)
                            
                            # Enrich raw_content with advanced metadata
                            raw_content['enhanced_metadata'] = page_metadata
                            raw_content['parent_type'] = page_metadata.get('parent_type')
                            raw_content['parent_id'] = page_metadata.get('parent_id')
                            raw_content['created_by'] = page_metadata.get('created_by', {})
                            raw_content['last_edited_by'] = page_metadata.get('last_edited_by', {})
                            
                            content = raw_content.get('content', '')
                            content_length = len(content)
                            
                            # Always print content length (critical for debugging)
                            print(f"[NOTION SYNC] Contenido extraído para page_id={page_id} - longitud={content_length} caracteres", flush=True)
                            logger.info(
                                f"[NOTION SYNC] Contenido extraído para page_id={page_id} - longitud={content_length} caracteres",
                                extra={
                                    "connector_id": str(self.connector_id),
                                    "page_id": page_id,
                                    "content_length": content_length
                                }
                            )
                        except Exception as e:
                            logger.error(
                                f"[NOTION SYNC] Error extrayendo contenido para page_id={page_id}: {e}",
                                exc_info=True,
                                extra={"connector_id": str(self.connector_id), "page_id": page_id}
                            )
                            continue
                        
                        # Calculate content hash BEFORE checking existing document
                        content_hash = calculate_content_hash(content)
                        
                        logger.info(
                            f"[NOTION SYNC] Hash calculado para page_id={page_id} - hash={content_hash[:16]}..., content_length={content_length}",
                            extra={
                                "connector_id": str(self.connector_id),
                                "page_id": page_id,
                                "content_length": content_length,
                                "content_hash": content_hash
                            }
                        )
                        
                        # Extract metadata
                        metadata = extract_basic_metadata(raw_content, 'notion')
                        normalized_metadata = normalize_document_metadata(raw_content)
                        stats["metadata_extracted"] += 1
                        
                        logger.info(
                            f"[NOTION SYNC] Metadata calculada para page_id={page_id}",
                            extra={
                                "connector_id": str(self.connector_id),
                                "page_id": page_id,
                                "has_metadata": bool(normalized_metadata)
                            }
                        )
                        
                        # Check if document needs update
                        if existing_doc:
                            existing_hash = existing_doc.content_hash or ''
                            
                            # En sync_type='full', forzar re-procesamiento
                            if sync_type == "incremental" and existing_hash == content_hash:
                                print(f"[NOTION SYNC] ⏭️  Documento sin cambios - SALTADO (modo incremental) - page_id={page_id[:8]}...", flush=True)
                                logger.info(
                                    f"[NOTION SYNC] Documento sin cambios (hash unchanged) - page_id={page_id}, document_id={existing_doc.id} - SKIP",
                                    extra={
                                        "connector_id": str(self.connector_id),
                                        "page_id": page_id,
                                        "document_id": str(existing_doc.id),
                                        "action": "skipped",
                                        "reason": "hash_unchanged",
                                        "existing_hash": existing_hash[:16] if existing_hash else "none",
                                        "new_hash": content_hash[:16]
                                    }
                                )
                                stats["documents_skipped"] = stats.get("documents_skipped", 0) + 1
                                continue
                            
                            # Si sync_type='full' o hash cambió, procesar
                            if sync_type == "full":
                                print(f"[NOTION SYNC] 🔄 Modo FULL - RE-PROCESANDO documento page_id={page_id[:8]}... (generando chunks/embeddings/Qdrant)", flush=True)
                                logger.info(
                                    f"[NOTION SYNC] Modo FULL - Re-procesando documento page_id={page_id} (hash: {existing_hash[:16] if existing_hash else 'none'} → {content_hash[:16]})",
                                    extra={
                                        "connector_id": str(self.connector_id),
                                        "page_id": page_id,
                                        "document_id": str(existing_doc.id),
                                        "action": "reprocessing",
                                        "reason": "full_sync"
                                    }
                                )
                            else:
                                print(f"[NOTION SYNC] 📝 Hash cambió - Actualizando documento page_id={page_id[:8]}...", flush=True)
                            
                            # Update existing document
                            await DocumentRepository.update(
                                self.db,
                                existing_doc.id,
                                title=raw_content.get('title', 'Untitled'),
                                content_hash=content_hash,
                                metadata=normalized_metadata
                            )
                            stats["documents_updated"] += 1
                            document_id = existing_doc.id
                            
                            logger.info(
                                f"[NOTION SYNC] Documento actualizado en DB - document_id={document_id}, status=updated",
                                extra={
                                    "connector_id": str(self.connector_id),
                                    "page_id": page_id,
                                    "document_id": str(document_id),
                                    "action": "updated"
                                }
                            )
                        else:
                            # Create new document
                            new_doc = await DocumentRepository.create(
                                self.db,
                                self.tenant_id,
                                self.connector_id,
                                page_id,
                                'notion',
                                raw_content.get('title', 'Untitled'),
                                content_hash=content_hash,
                                metadata=normalized_metadata,
                                file_url=raw_content.get('url', '')
                            )
                            stats["documents_created"] += 1
                            document_id = new_doc.id
                            
                            logger.info(
                                f"[NOTION SYNC] Documento creado en DB - document_id={document_id}, status=created",
                                extra={
                                    "connector_id": str(self.connector_id),
                                    "page_id": page_id,
                                    "document_id": str(document_id),
                                    "action": "created"
                                }
                            )
                        
                        # PRIMERO: Crear/actualizar UniversalDocument
                        try:
                            universal_doc = build_universal_document_from_notion(
                                tenant_id=self.tenant_id,
                                page_id=page_id,
                                raw_content=raw_content,
                                normalized_metadata=normalized_metadata,
                                text=content or "",
                            )
                            universal_doc_db = await upsert_universal_document(self.db, universal_doc)
                            await self.db.flush()  # Flush para obtener el ID
                        except Exception as universal_error:
                            logger.error(
                                f"[NOTION SYNC] Error creando UniversalDocument para page_id={page_id}: {universal_error}",
                                exc_info=True,
                            )
                            raise
                        
                        # SEGUNDO: Validar contenido mínimo
                        content_length = len(content) if content else 0
                        if content_length < 50:
                            print(f"[NOTION SYNC] ⚠️  PÁGINA SALTADA - page_id={page_id[:8]}... - Título=\"{raw_content.get('title', 'Sin título')[:50]}\" - MOTIVO: Contenido demasiado corto ({content_length} chars < 50 mínimo)", flush=True)
                            logger.warning(
                                f"[NOTION SYNC] ⚠️  PÁGINA SALTADA - page_id={page_id} - "
                                f"Título=\"{raw_content.get('title', 'Sin título')}\" - "
                                f"MOTIVO: Contenido demasiado corto (content_length={content_length} chars, mínimo 50)",
                                extra={
                                    "connector_id": str(self.connector_id),
                                    "page_id": page_id,
                                    "title": raw_content.get('title', 'Sin título'),
                                    "content_length": content_length,
                                    "reason": "content_too_short"
                                }
                            )
                            stats["pages_skipped"] += 1
                            continue
                        
                        # TERCERO: Ingerir usando sistema universal
                        if content and len(content.strip()) > 0:
                            try:
                                await tracker.update_progress(
                                    str(self.tenant_id),
                                    str(self.connector_id),
                                    step=SyncStep.CHUNKING
                                )
                                
                                # Extraer parsed_structure si está disponible
                                parsed_structure = None
                                if raw_content.get('blocks'):
                                    # Intentar construir estructura parseada desde blocks
                                    parsed_structure = {
                                        'paragraphs': [b.get('content', '') for b in raw_content.get('blocks', []) if b.get('type') == 'paragraph'],
                                        'headings': [b.get('content', '') for b in raw_content.get('blocks', []) if b.get('type') in ['heading_1', 'heading_2', 'heading_3']]
                                    }
                                
                                result = await self.ingestion_service.ingest_from_universal_document(
                                    universal_document_id=str(universal_doc_db.id),
                                    content=content,
                                    parsed_structure=parsed_structure,
                                    mime_type='text/plain',
                                    metadata={
                                        **normalized_metadata,
                                        'tenant_id': str(self.tenant_id),
                                        'connector_id': str(self.connector_id),
                                        'enriched': raw_content
                                    },
                                    db_session=self.db,
                                    connector_type='notion'
                                )
                                
                                stats["chunks_generated"] += result.get("chunks_created", 0)
                                stats["embeddings_generated"] += result.get("embeddings_generated", 0)
                                stats["qdrant_vectors_upserted"] += result.get("vectors_inserted", 0)
                                stats["pages_processed"] += 1
                                
                                print(f"[NOTION SYNC] ✅ {result.get('chunks_created', 0)} chunks, {result.get('vectors_inserted', 0)} vectores guardados exitosamente", flush=True)
                                
                                await tracker.update_progress(
                                    str(self.tenant_id),
                                    str(self.connector_id),
                                    chunks_created=result.get("chunks_created", 0),
                                    embeddings_generated=result.get("embeddings_generated", 0),
                                    vectors_inserted=result.get("vectors_inserted", 0),
                                    processed_documents=idx,
                                    step=SyncStep.PROCESSING_DOCUMENTS
                                )
                                
                            except Exception as ingestion_error:
                                print(f"[NOTION SYNC] ⚠️  PÁGINA SALTADA - page_id={page_id[:8]}... - Título=\"{raw_content.get('title', 'Sin título')[:50]}\" - MOTIVO: Error en ingestion - {type(ingestion_error).__name__}: {str(ingestion_error)[:100]}", flush=True)
                                logger.error(
                                    f"[NOTION SYNC] ⚠️  PÁGINA SALTADA - page_id={page_id} - "
                                    f"Título=\"{raw_content.get('title', 'Sin título')}\" - "
                                    f"MOTIVO: Error en ingestion - {type(ingestion_error).__name__}: {ingestion_error}",
                                    exc_info=True,
                                    extra={
                                        "connector_id": str(self.connector_id),
                                        "page_id": page_id,
                                        "title": raw_content.get('title', 'Sin título'),
                                        "content_length": content_length,
                                        "error_type": type(ingestion_error).__name__,
                                        "error_message": str(ingestion_error),
                                        "reason": "ingestion_error"
                                    }
                                )
                                stats["pages_skipped"] += 1
                                continue
                        
                    except Exception as e:
                        page_title = page.get('properties', {}).get('title', {}).get('title', [{}])[0].get('plain_text', 'Título desconocido')
                        print(f"[NOTION SYNC] ⚠️  PÁGINA SALTADA - page_id={page.get('id', 'unknown')[:8]}... - Título=\"{page_title[:50]}\" - MOTIVO: Error general procesando página - {type(e).__name__}: {str(e)[:100]}", flush=True)
                        logger.error(
                            f"[NOTION SYNC] ⚠️  PÁGINA SALTADA - page_id={page.get('id')}, idx={idx}/{total_pages} - "
                            f"Título=\"{page_title}\" - "
                            f"MOTIVO: Error general procesando página - {type(e).__name__}: {e}",
                            exc_info=True,
                            extra={
                                "connector_id": str(self.connector_id),
                                "page_id": page.get('id'),
                                "title": page_title,
                                "page_index": idx,
                                "total_pages": total_pages,
                                "error_type": type(e).__name__,
                                "error_message": str(e),
                                "reason": "general_error"
                            }
                        )
                        stats["pages_skipped"] += 1
                        continue
            
            # ═════════════════════════════════════════════════════════════════
            # FASE 5: DETECT DELETED DOCUMENTS (Incremental Sync)
            # ═════════════════════════════════════════════════════════════════
            try:
                logger.info("[NOTION SYNC] Detectando documentos eliminados remotamente...")
                
                # Get list of remote page IDs
                remote_page_ids = {page.get('id') for page in pages if page.get('id')}
                
                # Get existing documents for this connector
                from sqlalchemy import select
                from backend.src.database.models import Document
                
                existing_docs_result = await self.db.execute(
                    select(Document).where(
                        Document.connector_id == self.connector_id,
                        Document.tenant_id == self.tenant_id
                    )
                )
                existing_docs = existing_docs_result.scalars().all()
                
                # Find documents that exist in DB but not in remote list
                deleted_count = 0
                for doc in existing_docs:
                    if doc.source_id not in remote_page_ids:
                        # Mark processing_status as deleted for incremental detection
                        doc.processing_status = "deleted_remote"
                        deleted_count += 1
                        logger.info(
                            f"[NOTION SYNC] Documento eliminado remotamente: source_id={doc.source_id}, title={doc.title}",
                            extra={"document_id": str(doc.id), "source_id": doc.source_id}
                        )
                
                if deleted_count > 0:
                    stats["deleted_remote"] = deleted_count
                    logger.info(f"[NOTION SYNC] ✓ {deleted_count} documentos marcados como eliminados remotamente")
                else:
                    logger.info("[NOTION SYNC] ✓ No hay documentos eliminados remotamente")
                
            except Exception as deleted_error:
                logger.warning(f"[NOTION SYNC] Error detectando documentos eliminados: {deleted_error}")
                # Non-critical, continue
            
            # Commit all changes
            logger.info(
                f"[NOTION SYNC] Preparando commit de todos los cambios para connector {self.connector_id}",
                extra={
                    "connector_id": str(self.connector_id),
                    "tenant_id": str(self.tenant_id),
                    "documents_created": stats["documents_created"],
                    "documents_updated": stats["documents_updated"]
                }
            )
            
            await self.db.commit()
            
            print(f"[NOTION SYNC] ✓✓✓ COMMIT EXITOSO - Todos los cambios guardados en PostgreSQL ✓✓✓", flush=True)
            logger.info(
                f"[NOTION SYNC] ✓✓✓ COMMIT EXITOSO - Todos los cambios guardados en PostgreSQL ✓✓✓",
                extra={
                    "connector_id": str(self.connector_id),
                    "tenant_id": str(self.tenant_id),
                    "documents_created": stats["documents_created"],
                    "documents_updated": stats["documents_updated"],
                    "metadata_extracted": stats["metadata_extracted"]
                }
            )
            
            # Verify chunks were saved by counting them
            from sqlalchemy import select, func
            from backend.src.database.models import Chunk, Document
            
            chunks_count = await self.db.execute(
                select(func.count(Chunk.id))
                .join(Document)
                .where(
                    Document.connector_id == self.connector_id,
                    Document.tenant_id == self.tenant_id
                )
            )
            total_chunks = chunks_count.scalar() or 0
            
            # Count documents
            docs_count = await self.db.execute(
                select(func.count(Document.id))
                .where(
                    Document.connector_id == self.connector_id,
                    Document.tenant_id == self.tenant_id
                )
            )
            total_docs = docs_count.scalar() or 0
            
            print(f"  Total documents in DB: {total_docs}", flush=True)
            print(f"  Total chunks in DB: {total_chunks}", flush=True)
            
            logger.info(
                f"[NOTION SYNC] Verificación post-commit: {total_docs} documentos, {total_chunks} chunks en DB",
                extra={
                    "connector_id": str(self.connector_id),
                    "tenant_id": str(self.tenant_id),
                    "total_documents_in_db": total_docs,
                    "total_chunks_in_db": total_chunks
                }
            )
            
            # Check Qdrant collection size
            try:
                if self.vector_service.available:
                    collection_name = f"tenant_{self.tenant_id}_chunks"
                    try:
                        # Try to get collection info
                        collection_info = self.vector_service.client.get_collection(collection_name)
                        points_count = collection_info.points_count if hasattr(collection_info, 'points_count') else 'unknown'
                        print(f"  Qdrant collection '{collection_name}': {points_count} points", flush=True)
                        logger.info(
                            f"[NOTION SYNC] Qdrant collection '{collection_name}': {points_count} puntos",
                            extra={
                                "connector_id": str(self.connector_id),
                                "tenant_id": str(self.tenant_id),
                                "collection_name": collection_name,
                                "qdrant_points_count": points_count
                            }
                        )
                    except Exception as qdrant_check_error:
                        logger.warning(
                            f"[NOTION SYNC] No se pudo verificar tamaño de colección Qdrant: {qdrant_check_error}",
                            extra={
                                "connector_id": str(self.connector_id),
                                "collection_name": collection_name
                            }
                        )
            except Exception as e:
                logger.debug(f"[NOTION SYNC] Error verificando Qdrant: {e}")
            
        except Exception as e:
            logger.error(
                f"[NOTION SYNC] ERROR en sync - haciendo rollback: {e}",
                exc_info=True,
                extra={
                    "connector_id": str(self.connector_id),
                    "tenant_id": str(self.tenant_id)
                }
            )
            await self.db.rollback()
            
            # Mark as failed
            await tracker.finish_progress(
                str(self.tenant_id),
                str(self.connector_id),
                status="failed"
            )
            await tracker.append_log(
                str(self.tenant_id),
                str(self.connector_id),
                f"Sincronización fallida: {str(e)}",
                level="error"
            )
            
            raise
        
        # Calculate duration
        end_time = datetime.utcnow()
        duration_ms = int((end_time - start_time).total_seconds() * 1000)
        stats["duration_ms"] = duration_ms
        
        # Final diagnostic summary
        logger.info(
            f"[NOTION SYNC] ========================================",
            extra={"connector_id": str(self.connector_id)}
        )
        logger.info(
            f"[NOTION SYNC] SYNC COMPLETED - Summary",
            extra={
                "connector_id": str(self.connector_id),
                "tenant_id": str(self.tenant_id),
                "duration_ms": duration_ms
            }
        )
        skipped = stats['documents_found'] - stats['documents_created'] - stats['documents_updated']
        
        print(f"  Pages found: {stats['documents_found']}", flush=True)
        print(f"  Pages processed: {stats['pages_processed']}", flush=True)
        print(f"  Pages skipped: {stats['pages_skipped']}", flush=True)
        print(f"  Documents created: {stats['documents_created']}", flush=True)
        print(f"  Documents updated: {stats['documents_updated']}", flush=True)
        print(f"  Documents skipped: {skipped}", flush=True)
        print(f"  Chunks generated: {stats['chunks_generated']}", flush=True)
        print(f"  Embeddings generated: {stats['embeddings_generated']}", flush=True)
        print(f"  Qdrant vectors upserted: {stats['qdrant_vectors_upserted']}", flush=True)
        print(f"  Metadata extracted: {stats['metadata_extracted']}", flush=True)
        print(f"  Signals extracted: {stats['signals_extracted']}", flush=True)
        print(f"  Duration: {duration_ms}ms ({duration_ms/1000:.1f}s)", flush=True)
        
        logger.info(
            f"[NOTION SYNC] Pages found: {stats['documents_found']}",
            extra={"pages_found": stats['documents_found']}
        )
        logger.info(
            f"[NOTION SYNC] Documents created: {stats['documents_created']}",
            extra={"documents_created": stats['documents_created']}
        )
        logger.info(
            f"[NOTION SYNC] Documents updated: {stats['documents_updated']}",
            extra={"documents_updated": stats['documents_updated']}
        )
        logger.info(
            f"[NOTION SYNC] Documents skipped: {skipped}",
            extra={"documents_skipped": skipped}
        )
        logger.info(
            f"[NOTION SYNC] Metadata extracted: {stats['metadata_extracted']}",
            extra={"metadata_extracted": stats['metadata_extracted']}
        )
        logger.info(
            f"[NOTION SYNC] Signals extracted: {stats['signals_extracted']}",
            extra={"signals_extracted": stats['signals_extracted']}
        )
        logger.info(
            f"[NOTION SYNC] Pages processed: {stats['pages_processed']}",
            extra={"pages_processed": stats['pages_processed']}
        )
        logger.info(
            f"[NOTION SYNC] Pages skipped: {stats['pages_skipped']}",
            extra={"pages_skipped": stats['pages_skipped']}
        )
        logger.info(
            f"[NOTION SYNC] Chunks generated: {stats['chunks_generated']}",
            extra={"chunks_generated": stats['chunks_generated']}
        )
        logger.info(
            f"[NOTION SYNC] Embeddings generated: {stats['embeddings_generated']}",
            extra={"embeddings_generated": stats['embeddings_generated']}
        )
        logger.info(
            f"[NOTION SYNC] Qdrant vectors upserted: {stats['qdrant_vectors_upserted']}",
            extra={"qdrant_vectors_upserted": stats['qdrant_vectors_upserted']}
        )
        logger.info(
            f"[NOTION SYNC] Duration: {duration_ms}ms ({duration_ms/1000:.1f}s)",
            extra={"duration_ms": duration_ms}
        )
        
        # Count final chunks and documents
        from sqlalchemy import select, func
        from backend.src.database.models import Chunk, Document
        
        chunks_count = await self.db.execute(
            select(func.count(Chunk.id))
            .join(Document)
            .where(
                Document.connector_id == self.connector_id,
                Document.tenant_id == self.tenant_id
            )
        )
        total_chunks = chunks_count.scalar() or 0
        
        docs_count = await self.db.execute(
            select(func.count(Document.id))
            .where(
                Document.connector_id == self.connector_id,
                Document.tenant_id == self.tenant_id
            )
        )
        total_docs = docs_count.scalar() or 0
        
        print(f"  Total documents in DB: {total_docs}", flush=True)
        print(f"  Total chunks in DB: {total_chunks}", flush=True)
        
        logger.info(
            f"[NOTION SYNC] Total documents in DB: {total_docs}",
            extra={"total_documents": total_docs}
        )
        logger.info(
            f"[NOTION SYNC] Total chunks in DB: {total_chunks}",
            extra={"total_chunks": total_chunks}
        )
        
        # Check Qdrant collection size
        try:
            if self.vector_service.available:
                collection_name = f"tenant_{self.tenant_id}_chunks"
                try:
                    collection_info = self.vector_service.client.get_collection(collection_name)
                    points_count = collection_info.points_count if hasattr(collection_info, 'points_count') else 'unknown'
                    print(f"  Qdrant collection '{collection_name}': {points_count} points", flush=True)
                    logger.info(
                        f"[NOTION SYNC] Qdrant collection '{collection_name}': {points_count} points",
                        extra={
                            "collection_name": collection_name,
                            "qdrant_points_count": points_count
                        }
                    )
                except Exception as e:
                    logger.warning(f"[NOTION SYNC] Could not get Qdrant collection size: {e}")
        except Exception as e:
            logger.debug(f"[NOTION SYNC] Qdrant check error: {e}")
        
        logger.info(
            f"[NOTION SYNC] ========================================",
            extra={"connector_id": str(self.connector_id)}
        )
        
        # Mark as completed
        await tracker.finish_progress(
            str(self.tenant_id),
            str(self.connector_id),
            status="completed"
        )
        
        return stats
    
    async def _search_pages(self) -> List[Dict[str, Any]]:
        """Search for all accessible Notion pages."""
        print(f"[NOTION SYNC] 🔍 Buscando páginas en Notion...", flush=True)
        logger.info(f"[NOTION SYNC] Buscando páginas en Notion con token: {self.access_token[:20]}...")
        
        pages = []
        start_cursor = None
        iteration = 0
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            while True:
                iteration += 1
                params = {
                    'filter': {
                        'value': 'page',
                        'property': 'object'
                    },
                    'page_size': 100
                }
                if start_cursor:
                    params['start_cursor'] = start_cursor
                
                try:
                    print(f"[NOTION SYNC] Llamando a Notion API (iteración {iteration})...", flush=True)
                    response = await client.post(
                        f'{self.api_base}/search',
                        headers={
                            'Authorization': f'Bearer {self.access_token}',
                            'Notion-Version': '2022-06-28',
                            'Content-Type': 'application/json'
                        },
                        json=params
                    )
                    
                    print(f"[NOTION SYNC] Respuesta de Notion: status={response.status_code}", flush=True)
                    logger.info(f"[NOTION SYNC] Notion API response: status={response.status_code}")
                    
                    response.raise_for_status()
                    data = response.json()
                    
                    results = data.get('results', [])
                    print(f"[NOTION SYNC] Obtenidos {len(results)} resultados en iteración {iteration}", flush=True)
                    logger.info(f"[NOTION SYNC] Iteración {iteration}: {len(results)} resultados")
                    
                    pages.extend(results)
                    
                    if not data.get('has_more'):
                        break
                    
                    start_cursor = data.get('next_cursor')
                    
                except httpx.HTTPStatusError as e:
                    logger.error(f"[NOTION SYNC] HTTP Error {e.response.status_code}: {e.response.text}")
                    print(f"[NOTION SYNC] ❌ Error HTTP {e.response.status_code}", flush=True)
                    break
                except Exception as e:
                    logger.error(f"[NOTION SYNC] Error buscando páginas: {e}", exc_info=True)
                    print(f"[NOTION SYNC] ❌ Error: {e}", flush=True)
                    break
        
        print(f"[NOTION SYNC] ✅ Total páginas encontradas: {len(pages)}", flush=True)
        logger.info(f"[NOTION SYNC] Total páginas encontradas: {len(pages)}")
        return pages

