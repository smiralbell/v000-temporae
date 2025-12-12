"""Event Worker - Procesa eventos de documentos de forma asíncrona."""
import asyncio
import logging
from typing import Dict, Any
from datetime import datetime

from backend.src.events.event_emitter import event_emitter
from backend.src.ingestion.service import IngestionService
from backend.src.database.connection import AsyncSessionLocal
from backend.src.database.models import Document, Chunk
from backend.src.connectors.factory import get_connector
from backend.src.storage.service import StorageService
from sqlalchemy import select
import uuid

logger = logging.getLogger(__name__)


async def process_event(event: Dict[str, Any]):
    """
    Procesar un evento de documento.
    
    Args:
        event: Evento con estructura:
            {
                'event_type': 'DOCUMENT_CREATED' | 'DOCUMENT_UPDATED' | 'DOCUMENT_DELETED',
                'timestamp': 'ISO datetime',
                'data': {
                    'tenant_id': '...',
                    'connector_id': '...',
                    'source_id': '...',
                    ...
                }
            }
    """
    event_type = event.get('event_type')
    data = event.get('data', {})
    
    logger.info(f"🔄 Procesando evento: {event_type} (source_id: {data.get('source_id', 'unknown')})")
    
    try:
        if event_type == 'DOCUMENT_CREATED':
            await handle_document_created(data)
        elif event_type == 'DOCUMENT_UPDATED':
            await handle_document_updated(data)
        elif event_type == 'DOCUMENT_DELETED':
            await handle_document_deleted(data)
        else:
            logger.warning(f"⚠️  Tipo de evento desconocido: {event_type}")
    except Exception as e:
        logger.error(f"❌ Error procesando evento {event_type}: {e}", exc_info=True)


async def handle_document_created(data: Dict[str, Any]):
    """
    Manejar creación de nuevo documento.
    
    Flujo:
    1. Obtener conector y descargar documento
    2. Crear registro en BD
    3. Procesar documento (parse, chunk, embed, index)
    """
    tenant_id = data.get('tenant_id')
    connector_id = data.get('connector_id')
    source_id = data.get('source_id')
    
    if not all([tenant_id, connector_id, source_id]):
        logger.error("❌ Datos incompletos en DOCUMENT_CREATED")
        return
    
    async with AsyncSessionLocal() as db:
        try:
            # 1. Verificar si el documento ya existe (evitar duplicados)
            existing = await db.execute(
                select(Document).where(
                    Document.tenant_id == uuid.UUID(tenant_id),
                    Document.connector_id == uuid.UUID(connector_id),
                    Document.source_id == source_id
                )
            )
            existing_doc = existing.scalar_one_or_none()
            
            if existing_doc:
                logger.info(f"📄 Documento ya existe: {source_id}, actualizando...")
                await handle_document_updated(data)
                return
            
            # 2. Obtener conector y descargar documento
            from backend.src.database.models import Connector
            connector_db = await db.get(Connector, uuid.UUID(connector_id))
            if not connector_db:
                logger.error(f"❌ Conector no encontrado: {connector_id}")
                return
            
            connector_instance = get_connector(
                connector_db.type,
                tenant_id,
                connector_id,
                connector_db.config
            )
            
            # Cargar credenciales si existen
            if connector_db.oauth_token:
                from backend.src.auth.token_encryption import decrypt_token
                try:
                    connector_instance.credentials = {
                        'access_token': decrypt_token(connector_db.oauth_token.get('access_token', '')),
                        'refresh_token': decrypt_token(connector_db.oauth_token.get('refresh_token', '')),
                        'expires_at': connector_db.oauth_token.get('expires_at')
                    }
                except Exception as e:
                    logger.warning(f"⚠️  Error cargando credenciales: {e}")
            
            # Descargar documento
            try:
                file_content = await connector_instance.download_document(source_id)
            except Exception as e:
                logger.error(f"❌ Error descargando documento {source_id}: {e}")
                return
            
            # Calcular hash
            content_hash = connector_instance.calculate_content_hash(file_content)
            
            # 3. Obtener metadata y permisos
            metadata = data.get('metadata', {})
            acl = data.get('acl', {})
            
            # 4. Guardar archivo usando StorageService
            storage_service = StorageService()
            file_extension = metadata.get('extension', '')
            if not file_extension and metadata.get('mime_type'):
                # Inferir extensión del mime_type
                mime_to_ext = {
                    'application/pdf': '.pdf',
                    'application/vnd.google-apps.document': '.docx',
                    'application/vnd.openxmlformats-officedocument.wordprocessingml.document': '.docx',
                }
                file_extension = mime_to_ext.get(metadata.get('mime_type'), '')
            
            stored_path = await storage_service.save_document(
                tenant_id=tenant_id,
                document_id=source_id,
                content=file_content,
                extension=file_extension
            )
            
            file_url = storage_service.get_document_url(
                tenant_id=tenant_id,
                document_id=source_id,
                extension=file_extension
            )
            
            # 5. Crear registro en BD
            document = Document(
                id=uuid.uuid4(),
                tenant_id=uuid.UUID(tenant_id),
                connector_id=uuid.UUID(connector_id),
                source_id=source_id,
                source_type=connector_db.type,
                title=metadata.get('name') or metadata.get('title') or 'Untitled',
                file_path=stored_path,
                file_url=file_url,
                mime_type=metadata.get('mime_type') or 'application/octet-stream',
                file_size=metadata.get('size') or len(file_content),
                content_hash=content_hash,
                processing_status='pending',
                document_metadata={
                    **metadata,
                    'acl': acl,
                    'created_from_event': True
                }
            )
            db.add(document)
            await db.commit()
            await db.refresh(document)
            
            logger.info(f"✅ Documento creado en BD: {document.id}")
            
            # 6. Procesar documento (parse, chunk, embed, index)
            ingestion_service = IngestionService(tenant_id)
            try:
                result = await ingestion_service.ingest_document(
                    document_id=str(document.id),
                    file_content=file_content,
                    mime_type=metadata.get('mime_type') or 'application/octet-stream',
                    metadata={
                        **metadata,
                        'acl': acl,
                        'filename': metadata.get('name') or metadata.get('title')
                    }
                )
                logger.info(f"✅ Documento procesado: {result.get('chunks_created', 0)} chunks, {result.get('embeddings_generated', 0)} embeddings")
            except Exception as e:
                logger.error(f"❌ Error procesando documento {document.id}: {e}", exc_info=True)
                # Marcar como fallido pero no lanzar excepción
                document.processing_status = 'failed'
                await db.commit()
                
        except Exception as e:
            logger.error(f"❌ Error en handle_document_created: {e}", exc_info=True)
            await db.rollback()


async def handle_document_updated(data: Dict[str, Any]):
    """
    Manejar actualización de documento existente.
    
    Flujo:
    1. Encontrar documento en BD
    2. Descargar nueva versión
    3. Comparar hash, si cambió, reprocesar
    """
    tenant_id = data.get('tenant_id')
    connector_id = data.get('connector_id')
    source_id = data.get('source_id')
    document_id = data.get('document_id')  # Opcional, si viene del evento
    
    async with AsyncSessionLocal() as db:
        try:
            # 1. Encontrar documento
            if document_id:
                document = await db.get(Document, uuid.UUID(document_id))
            else:
                result = await db.execute(
                    select(Document).where(
                        Document.tenant_id == uuid.UUID(tenant_id),
                        Document.connector_id == uuid.UUID(connector_id),
                        Document.source_id == source_id
                    )
                )
                document = result.scalar_one_or_none()
            
            if not document:
                logger.warning(f"⚠️  Documento no encontrado para actualizar: {source_id}, creando nuevo...")
                await handle_document_created(data)
                return
            
            # 2. Obtener conector y descargar nueva versión
            from backend.src.database.models import Connector
            connector_db = await db.get(Connector, uuid.UUID(connector_id))
            if not connector_db:
                logger.error(f"❌ Conector no encontrado: {connector_id}")
                return
            
            connector_instance = get_connector(
                connector_db.type,
                tenant_id,
                connector_id,
                connector_db.config
            )
            
            # Cargar credenciales
            if connector_db.oauth_token:
                from backend.src.auth.token_encryption import decrypt_token
                try:
                    connector_instance.credentials = {
                        'access_token': decrypt_token(connector_db.oauth_token.get('access_token', '')),
                        'refresh_token': decrypt_token(connector_db.oauth_token.get('refresh_token', '')),
                        'expires_at': connector_db.oauth_token.get('expires_at')
                    }
                except Exception as e:
                    logger.warning(f"⚠️  Error cargando credenciales: {e}")
            
            # Descargar nueva versión
            try:
                file_content = await connector_instance.download_document(source_id)
            except Exception as e:
                logger.error(f"❌ Error descargando documento actualizado {source_id}: {e}")
                return
            
            # 3. Comparar hash
            new_hash = connector_instance.calculate_content_hash(file_content)
            if document.content_hash == new_hash:
                logger.info(f"📄 Documento {source_id} no cambió (hash igual)")
                return
            
            # 4. Actualizar archivo en storage
            storage_service = StorageService()
            file_extension = data.get('metadata', {}).get('extension', '')
            stored_path = await storage_service.save_document(
                tenant_id=tenant_id,
                document_id=source_id,
                content=file_content,
                extension=file_extension
            )
            
            # 5. Actualizar registro en BD
            metadata = data.get('metadata', {})
            document.file_path = stored_path
            document.content_hash = new_hash
            document.file_size = metadata.get('size') or len(file_content)
            document.processing_status = 'pending'
            document.document_metadata = {
                **document.document_metadata,
                **metadata,
                'updated_from_event': True
            }
            await db.commit()
            
            # 6. Eliminar chunks antiguos
            await db.execute(
                select(Chunk).where(Chunk.document_id == document.id).delete()
            )
            await db.commit()
            
            logger.info(f"✅ Documento actualizado en BD: {document.id}")
            
            # 7. Reprocesar documento
            ingestion_service = IngestionService(tenant_id)
            try:
                result = await ingestion_service.ingest_document(
                    document_id=str(document.id),
                    file_content=file_content,
                    mime_type=metadata.get('mime_type') or document.mime_type,
                    metadata={
                        **metadata,
                        'acl': data.get('acl', {}),
                        'filename': metadata.get('name') or document.title
                    }
                )
                logger.info(f"✅ Documento reprocesado: {result.get('chunks_created', 0)} chunks, {result.get('embeddings_generated', 0)} embeddings")
            except Exception as e:
                logger.error(f"❌ Error reprocesando documento {document.id}: {e}", exc_info=True)
                document.processing_status = 'failed'
                await db.commit()
                
        except Exception as e:
            logger.error(f"❌ Error en handle_document_updated: {e}", exc_info=True)
            await db.rollback()


async def handle_document_deleted(data: Dict[str, Any]):
    """
    Manejar eliminación de documento.
    
    Flujo:
    1. Encontrar documento en BD
    2. Eliminar chunks asociados
    3. Eliminar documento de BD
    4. Eliminar archivo de storage
    5. Eliminar de Qdrant (opcional, se puede hacer con job)
    """
    tenant_id = data.get('tenant_id')
    connector_id = data.get('connector_id')
    source_id = data.get('source_id')
    document_id = data.get('document_id')  # Opcional
    
    async with AsyncSessionLocal() as db:
        try:
            # 1. Encontrar documento
            if document_id:
                document = await db.get(Document, uuid.UUID(document_id))
            else:
                result = await db.execute(
                    select(Document).where(
                        Document.tenant_id == uuid.UUID(tenant_id),
                        Document.connector_id == uuid.UUID(connector_id),
                        Document.source_id == source_id
                    )
                )
                document = result.scalar_one_or_none()
            
            if not document:
                logger.warning(f"⚠️  Documento no encontrado para eliminar: {source_id}")
                return
            
            # 2. Eliminar chunks
            chunks_result = await db.execute(
                select(Chunk).where(Chunk.document_id == document.id)
            )
            chunks = chunks_result.scalars().all()
            for chunk in chunks:
                await db.delete(chunk)
            
            # 3. Eliminar archivo de storage
            if document.file_path:
                storage_service = StorageService()
                import os
                file_extension = os.path.splitext(document.file_path)[1]
                await storage_service.delete_document(
                    tenant_id=str(document.tenant_id),
                    document_id=document.source_id,
                    extension=file_extension,
                    db_path=document.file_path
                )
            
            # 4. Eliminar de Qdrant (opcional, se puede hacer con job asíncrono)
            # TODO: Eliminar vectores de Qdrant
            
            # 5. Eliminar documento de BD
            await db.delete(document)
            await db.commit()
            
            logger.info(f"✅ Documento eliminado: {document.id} (source: {source_id})")
            
        except Exception as e:
            logger.error(f"❌ Error en handle_document_deleted: {e}", exc_info=True)
            await db.rollback()


async def main():
    """Loop principal del worker de eventos."""
    logger.info("🚀 Iniciando Event Worker...")
    
    # Inicializar EventEmitter
    await event_emitter.initialize()
    
    if not event_emitter._initialized:
        logger.error("❌ No se pudo inicializar EventEmitter. Saliendo...")
        return
    
    logger.info("✅ Event Worker iniciado. Esperando eventos...")
    
    # Consumir eventos indefinidamente
    await event_emitter.consume(process_event, timeout=1)


if __name__ == "__main__":
    import sys
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("🛑 Event Worker detenido por usuario")
        sys.exit(0)

