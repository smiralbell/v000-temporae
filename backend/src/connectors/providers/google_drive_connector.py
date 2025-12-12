"""Google Drive connector provider for real sync operations."""
from typing import Dict, Any, List, Optional
from uuid import UUID
from datetime import datetime
import httpx
import logging

from backend.src.extractors.content_extractor import extract_gdrive_content
from backend.src.extractors.metadata_extractor import extract_basic_metadata, normalize_document_metadata, calculate_content_hash
from backend.src.extractors.gdrive_advanced import GoogleDriveAdvancedExtractor
from backend.src.extractors.gdrive_metadata_enricher import GoogleDriveMetadataEnricher
from backend.src.connectors.providers.notion_sync_manager import NotionSyncManager  # Reutilizar sync manager
from backend.src.connectors.providers.gdrive_embedding_enricher import GoogleDriveEmbeddingEnricher
from backend.src.chunking.chunker import ChunkerService
from backend.src.embeddings.service import EmbeddingService
from backend.src.vector.qdrant_service import QdrantVectorService
from backend.src.repositories.document_repository import DocumentRepository
from backend.src.repositories.chunk_repository import ChunkRepository
from backend.src.services.progress_tracker import get_progress_tracker, SyncStep

logger = logging.getLogger(__name__)


class GoogleDriveConnector:
    """Google Drive connector for syncing documents."""
    
    def __init__(self, connector_db, decrypted_token: Dict[str, Any], db_session):
        """
        Initialize Google Drive connector.
        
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
        self.api_base = 'https://www.googleapis.com/drive/v3'
        
        # Initialize services
        self.chunker = ChunkerService(str(self.tenant_id))
        self.embedding_service = EmbeddingService(str(self.tenant_id))
        self.vector_service = QdrantVectorService()
        
        # Initialize advanced Google Drive extractor
        self.gdrive_extractor = GoogleDriveAdvancedExtractor(self.access_token)
        
        # Initialize metadata enricher
        self.metadata_enricher = GoogleDriveMetadataEnricher(self.access_token)
        
        # Initialize sync manager (reutilizar el de Notion, funciona igual)
        self.sync_manager = NotionSyncManager(self.db, self.tenant_id, self.connector_id)
    
    async def sync(self, sync_type: str = "full", max_results: Optional[int] = None) -> Dict[str, Any]:
        """
        Sync Google Drive files with real-time progress tracking.
        
        Args:
            sync_type: 'full' or 'incremental'
        
        Returns:
            Dict with sync statistics
        """
        start_time = datetime.utcnow()
        
        logger.info(
            f"Starting Google Drive sync for connector {self.connector_id}",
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
            "🔍 Iniciando búsqueda de archivos en Google Drive..."
        )
        
        stats = {
            "documents_found": 0,
            "documents_created": 0,
            "documents_updated": 0,
            "documents_deleted": 0,
            "metadata_extracted": 0,
            "signals_extracted": 0
        }
        
        try:
            # Step 1: List files using advanced extractor
            await tracker.update_progress(
                str(self.tenant_id),
                str(self.connector_id),
                step=SyncStep.COUNTING_DOCUMENTS
            )
            await tracker.append_log(
                str(self.tenant_id),
                str(self.connector_id),
                "🔍 Buscando TODOS los archivos accesibles en Google Drive..."
            )
            
            # Usar extractor avanzado para obtener metadata completa
            logger.info("[GDRIVE SYNC] 🔍 Iniciando búsqueda de archivos con extractor avanzado...")
            files = await self.gdrive_extractor.list_all_files(include_trashed=False)
            stats["documents_found"] = len(files)
            
            logger.info(
                f"[GDRIVE SYNC] ✅ Búsqueda completada: {len(files)} archivos encontrados",
                extra={
                    "connector_id": str(self.connector_id),
                    "files_count": len(files)
                }
            )
            
            if len(files) == 0:
                logger.warning("[GDRIVE SYNC] ⚠️ No se encontraron archivos en Google Drive")
                await tracker.append_log(
                    str(self.tenant_id),
                    str(self.connector_id),
                    "⚠️ No se encontraron archivos en Google Drive. Verifica permisos y que haya archivos accesibles.",
                    level="warning"
                )
            
            await tracker.update_progress(
                str(self.tenant_id),
                str(self.connector_id),
                total_documents=len(files),
                step=SyncStep.PROCESSING_DOCUMENTS
            )
            await tracker.append_log(
                str(self.tenant_id),
                str(self.connector_id),
                f"✅ Encontrados {len(files)} archivos en Google Drive"
            )
            
            logger.info(f"Found {len(files)} Google Drive files")
            
            # Step 2: Process each file
            async with httpx.AsyncClient() as client:
                processed_count = 0
                
                for idx, file in enumerate(files, 1):
                    # Verificar si la sincronización fue cancelada
                    current_progress = await tracker.get_progress(
                        str(self.tenant_id),
                        str(self.connector_id)
                    )
                    if current_progress and current_progress.cancelled:
                        logger.info(f"[GDRIVE SYNC] Sincronización cancelada por el usuario")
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
                        file_id = file.get('id')
                        file_name = file.get('name', 'Unnamed')
                        mime_type = file.get('mimeType', '')
                        
                        if not file_id:
                            logger.warning(f"[GDRIVE SYNC] Archivo sin ID, saltando: {file_name}")
                            continue
                        
                        # Skip folders - they don't have content
                        if mime_type == 'application/vnd.google-apps.folder':
                            logger.info(f"[GDRIVE SYNC] ⏭️ Carpeta detectada, saltando: {file_name}")
                            stats["documents_skipped"] = stats.get("documents_skipped", 0) + 1
                            continue
                        
                        # Update progress
                        await tracker.append_log(
                            str(self.tenant_id),
                            str(self.connector_id),
                            f"Procesando documento {idx}/{len(files)}: {file_name}"
                        )
                        
                        # Check if document exists
                        existing_doc = await DocumentRepository.get_by_source_id(
                            self.db,
                            self.tenant_id,
                            self.connector_id,
                            file_id
                        )
                        
                        # Get full metadata using advanced extractor
                        try:
                            await tracker.append_log(
                                str(self.tenant_id),
                                str(self.connector_id),
                                f"📄 Extrayendo metadata completa para: {file_name[:40]}..."
                            )
                            
                            # Obtener metadata completa del archivo
                            file_full_metadata = await self.gdrive_extractor.get_file_full_metadata(file_id)
                            
                            # Enriquecer metadata
                            enriched_metadata = await self.metadata_enricher.enrich_file_metadata(
                                file_id,
                                file_full_metadata
                            )
                            
                            # Extraer contenido
                            raw_content = await extract_gdrive_content(
                                client,
                                file_id,
                                self.access_token,
                                mime_type
                            )
                            
                            # Agregar metadata enriquecida al raw_content
                            raw_content['enhanced_metadata'] = enriched_metadata
                            raw_content['owners'] = enriched_metadata.get('owners', [])
                            raw_content['last_modifying_user'] = enriched_metadata.get('last_modifying_user')
                            raw_content['document_type'] = enriched_metadata.get('document_type')
                            
                        except Exception as e:
                            logger.error(f"Error extracting content/metadata for file {file_id}: {e}", exc_info=True)
                            await tracker.append_log(
                                str(self.tenant_id),
                                str(self.connector_id),
                                f"❌ Error extrayendo {file_name}: {str(e)[:100]}",
                                level="error"
                            )
                            continue
                        
                        # Extract basic metadata (para compatibilidad)
                        metadata = extract_basic_metadata(raw_content, 'google_drive')
                        normalized_metadata = normalize_document_metadata(raw_content)
                        
                        # Agregar metadata enriquecida
                        if enriched_metadata:
                            normalized_metadata['enriched'] = enriched_metadata
                        
                        stats["metadata_extracted"] += 1
                        
                        # Calculate content hash
                        content = raw_content.get('content', '')
                        content_hash = calculate_content_hash(content)
                        
                        # Get last modified time from enriched metadata
                        last_modified_time = enriched_metadata.get('timestamps', {}).get('modified_at')
                        
                        # Use sync manager to decide if document should be processed
                        should_process = await self.sync_manager.should_process_document(
                            file_id,
                            content_hash,
                            last_modified_time or '',
                            sync_type,
                            existing_doc
                        )
                        
                        if not should_process['should_process']:
                            logger.info(
                                f"Document {file_name} skipped: {should_process['reason']}",
                                extra={
                                    "file_id": file_id,
                                    "reason": should_process['reason']
                                }
                            )
                            stats["documents_skipped"] = stats.get("documents_skipped", 0) + 1
                            continue
                        
                        # Document should be processed - create or update
                        if existing_doc:
                            # En sync_type='full', siempre re-procesar
                            if sync_type == "full":
                                logger.info(f"Full sync mode - reprocessing: {file_name}")
                            
                            # Update existing document
                            await DocumentRepository.update(
                                self.db,
                                existing_doc.id,
                                title=raw_content.get('title', 'Untitled'),
                                content_hash=content_hash,
                                metadata=normalized_metadata,
                                file_url=raw_content.get('url', ''),
                                mime_type=mime_type,
                                file_size=raw_content.get('size', 0)
                            )
                            stats["documents_updated"] += 1
                            document_id = existing_doc.id
                        else:
                            # Create new document
                            new_doc = await DocumentRepository.create(
                                self.db,
                                self.tenant_id,
                                self.connector_id,
                                file_id,
                                'google_drive',
                                raw_content.get('title', 'Untitled'),
                                content_hash=content_hash,
                                metadata=normalized_metadata,
                                file_url=raw_content.get('url', ''),
                                mime_type=mime_type,
                                file_size=raw_content.get('size', 0)
                            )
                            stats["documents_created"] += 1
                            document_id = new_doc.id
                        
                        # Log content extraction result
                        content_length = len(content) if content else 0
                        logger.info(
                            f"[GDRIVE SYNC] Contenido extraído para {file_name}: {content_length} caracteres",
                            extra={
                                "file_id": file_id,
                                "file_name": file_name,
                                "mime_type": mime_type,
                                "content_length": content_length
                            }
                        )
                        
                        # Si el archivo no tiene contenido útil, guardar solo metadata y continuar
                        if not content or content_length < 50:
                            logger.info(
                                f"[GDRIVE SYNC] ⚠️ Archivo sin contenido útil ({content_length} chars < 50), guardando solo metadata: {file_name}",
                                extra={
                                    "file_id": file_id,
                                    "file_name": file_name,
                                    "mime_type": mime_type,
                                    "content_length": content_length,
                                    "reason": "content_too_short_or_empty"
                                }
                            )
                            await tracker.append_log(
                                str(self.tenant_id),
                                str(self.connector_id),
                                f"⚠️ {file_name}: Sin contenido útil ({content_length} chars), solo metadata guardada"
                            )
                            # Continuar al siguiente archivo (ya se guardó el documento con metadata)
                            processed_count += 1
                            await tracker.update_progress(
                                str(self.tenant_id),
                                str(self.connector_id),
                                processed_documents=processed_count,
                                step=SyncStep.PROCESSING_DOCUMENTS
                            )
                            continue
                        
                        # FASE 1: Usar pipeline unificado de IngestionService
                        await tracker.append_log(
                            str(self.tenant_id),
                            str(self.connector_id),
                            f"🔄 Procesando documento con pipeline unificado: {file_name[:40]}..."
                        )
                        
                        await tracker.update_progress(
                            str(self.tenant_id),
                            str(self.connector_id),
                            step=SyncStep.CHUNKING
                        )
                        
                        try:
                            # Usar IngestionService.ingest_external_document() - PIPELINE UNIFICADO
                            from backend.src.ingestion.service import IngestionService
                            ingestion_service = IngestionService(str(self.tenant_id))
                            
                            # Preparar contenido y estructura parseada
                            parsed_structure = raw_content.get('parsed_structure')
                            
                            # Procesar con pipeline unificado
                            result = await ingestion_service.ingest_external_document(
                                document_id=str(document_id),
                                content=content,
                                parsed_structure=parsed_structure,
                                mime_type=mime_type,
                                metadata={
                                    **normalized_metadata,
                                    'tenant_id': str(self.tenant_id),
                                    'connector_id': str(self.connector_id),
                                    'enriched': enriched_metadata
                                },
                                db_session=self.db,
                                connector_type='google_drive'
                            )
                            
                            logger.info(
                                f"[GDRIVE SYNC] ✅ Pipeline unificado completado para {file_name}: "
                                f"{result.get('chunks_created', 0)} chunks, "
                                f"{result.get('embeddings_generated', 0)} embeddings, "
                                f"{result.get('vectors_inserted', 0)} vectores",
                                extra={
                                    "file_id": file_id,
                                    "file_name": file_name,
                                    "document_id": str(document_id),
                                    **result
                                }
                            )
                            
                            await tracker.append_log(
                                str(self.tenant_id),
                                str(self.connector_id),
                                f"✅ Procesado: {result.get('chunks_created', 0)} chunks, "
                                f"{result.get('vectors_inserted', 0)} vectores para: {file_name[:40]}..."
                            )
                            
                            await tracker.update_progress(
                                str(self.tenant_id),
                                str(self.connector_id),
                                chunks_created=result.get('chunks_created', 0),
                                embeddings_generated=result.get('embeddings_generated', 0),
                                vectors_inserted=result.get('vectors_inserted', 0)
                            )
                            
                        except Exception as ingestion_error:
                            logger.error(
                                f"[GDRIVE SYNC] ❌ Error en pipeline unificado para {file_name}: {ingestion_error}",
                                exc_info=True
                            )
                            await tracker.append_log(
                                str(self.tenant_id),
                                str(self.connector_id),
                                f"❌ Error procesando: {str(ingestion_error)[:100]}",
                                level="error"
                            )
                            # Continuar con siguiente archivo
                            continue
                        
                        # Update processed count
                        processed_count += 1
                        await tracker.update_progress(
                            str(self.tenant_id),
                            str(self.connector_id),
                            processed_documents=processed_count,
                            step=SyncStep.PROCESSING_DOCUMENTS
                        )
                        
                    except Exception as e:
                        logger.error(f"Error processing Google Drive file {file.get('id')}: {e}", exc_info=True)
                        await tracker.append_log(
                            str(self.tenant_id),
                            str(self.connector_id),
                            f"Error procesando archivo: {str(e)}",
                            level="error"
                        )
                        continue
            
            # Commit all changes
            await self.db.commit()
            
            # Mark as completed
            await tracker.finish_progress(
                str(self.tenant_id),
                str(self.connector_id),
                status="completed"
            )
            
        except Exception as e:
            logger.error(f"Error in Google Drive sync: {e}", exc_info=True)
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
        
        logger.info(
            f"Google Drive sync completed: {stats['documents_created']} created, "
            f"{stats['documents_updated']} updated",
            extra=stats
        )
        
        return stats
    
    async def _list_files(self) -> List[Dict[str, Any]]:
        """List all accessible Google Drive files."""
        files = []
        page_token = None
        
        async with httpx.AsyncClient() as client:
            while True:
                params = {
                    'fields': 'nextPageToken,files(id,name,mimeType,size,createdTime,modifiedTime,webViewLink)',
                    'pageSize': 100
                }
                if page_token:
                    params['pageToken'] = page_token
                
                try:
                    response = await client.get(
                        f'{self.api_base}/files',
                        headers={'Authorization': f'Bearer {self.access_token}'},
                        params=params
                    )
                    response.raise_for_status()
                    data = response.json()
                    
                    files.extend(data.get('files', []))
                    
                    page_token = data.get('nextPageToken')
                    if not page_token:
                        break
                    
                except Exception as e:
                    logger.error(f"Error listing Google Drive files: {e}")
                    break
        
        return files

