"""
FASE 2: Google Drive Connector v2.

Conector que usa la infraestructura unificada:
- drive_adapter.py para normalización
- drive_extractors.py para extracción
- validation.py para validación
- ingest_external_document() para pipeline unificado
- ConnectorSyncLog para tracking
"""
from typing import Dict, Any, List, Optional, Literal
from uuid import UUID
from datetime import datetime, timezone
import hashlib
import uuid
import asyncio
import os

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from backend.src.database.models import Document, Connector, Tenant, ConnectorSyncLog
from backend.src.repositories.document_repository import DocumentRepository
from backend.src.connectors.providers.google.drive_adapter import GoogleDriveAdapter
from backend.src.connectors.providers.google.drive_extractors import GoogleDriveExtractors
from backend.src.connectors.providers.google.mime_helper import get_file_info_from_mime
from backend.src.extractors.gdrive_metadata_enricher import GoogleDriveMetadataEnricher
from backend.src.ingestion.service import IngestionService
from backend.src.vector.qdrant_service import QdrantVectorService
from backend.src.utils.validation import validate_document_payload, validate_before_ingestion
from backend.src.utils.metadata_schemas import normalize_document_metadata_from_connector
from backend.src.universal.mappers import build_universal_document_from_drive
from backend.src.universal.repository import upsert_universal_document
from backend.src.utils.logging import get_logger
from backend.src.utils.constants import MAX_CONCURRENT_FILES
from backend.src.services.progress_tracker import get_progress_tracker, SyncStep

logger = get_logger(__name__)


class GoogleDriveConnectorV2:
    """
    Google Drive Connector v2 usando infraestructura unificada.
    """
    
    def __init__(
        self,
        db_session: AsyncSession,
        qdrant_service: QdrantVectorService,
        ingestion_service: IngestionService,
        access_token: str,
        tenant_id: UUID,
        connector_id: UUID
    ):
        """
        Inicializar conector.
        
        Args:
            db_session: Sesión de base de datos
            qdrant_service: Servicio Qdrant
            ingestion_service: Servicio de ingestion
            access_token: Token de acceso de Google OAuth
            tenant_id: ID del tenant
            connector_id: ID del conector
        """
        self.db = db_session
        self.qdrant_service = qdrant_service
        self.ingestion_service = ingestion_service
        self.access_token = access_token
        self.tenant_id = tenant_id
        self.connector_id = connector_id
        
        # Inicializar adaptadores
        self.drive_adapter = GoogleDriveAdapter(access_token)
        self.drive_extractors = GoogleDriveExtractors(access_token)
        self.metadata_enricher = GoogleDriveMetadataEnricher(access_token)
    
    async def sync(
        self,
        sync_type: str = 'incremental',
        connector: Optional[Connector] = None,
        tenant: Optional[Tenant] = None,
        max_results: Optional[int] = None  # ⚡ Parámetro opcional (no usado en Drive, pero necesario para compatibilidad)
    ) -> Dict[str, Any]:
        """
        Sincronizar documentos de Google Drive.
        
        Args:
            sync_type: 'full' o 'incremental'
            connector: Registro del conector (opcional, se obtiene si no se proporciona)
            tenant: Registro del tenant (opcional, se obtiene si no se proporciona)
        
        Returns:
            Dict con estadísticas de sincronización
        """
        # ⚡ CRITICAL: Inicializar ProgressTracker ANTES de cualquier query
        tracker = get_progress_tracker()
        tenant_id_str = str(self.tenant_id)
        # ⚡ CRITICAL: El endpoint crea el ProgressTracker con connector_id del Path (string completo)
        # El endpoint usa: connection_id=connector_id (donde connector_id es el string del Path, ej: "5313ea47-815b-4feb-bfb6-2fc306e153b9")
        # El conector debe usar EXACTAMENTE el mismo formato: str(self.connector_id) debería dar el mismo UUID
        connector_id_str = str(self.connector_id)
        
        logger.info("=" * 80)
        logger.info(f"[SYNC START] Entrando en sync() - connector_id={connector_id_str}, tenant_id={tenant_id_str}")
        logger.info("=" * 80)
        
        try:
            # ⚡ CRITICAL: Actualizar ProgressTracker INMEDIATAMENTE, antes de cualquier query
            # El endpoint ya creó el ProgressTracker con connection_id=connector_id (string del Path)
            # Buscamos con el mismo formato
            
            logger.info(f"[SYNC] Buscando ProgressTracker: tenant={tenant_id_str}, connection={connector_id_str}")
            existing_progress = await tracker.get_progress(tenant_id_str, connector_id_str)
            
            if not existing_progress:
                logger.warning(f"[SYNC] ProgressTracker no encontrado, creándolo ahora (connector_id={connector_id_str})")
                await tracker.start_progress(tenant_id_str, connector_id_str)
                # Verificar que se creó
                existing_progress = await tracker.get_progress(tenant_id_str, connector_id_str)
                if not existing_progress:
                    logger.error(f"[SYNC] ERROR CRÍTICO: No se pudo crear ProgressTracker después de start_progress")
                else:
                    logger.info(f"[SYNC] ProgressTracker creado exitosamente")
            else:
                logger.info(f"[SYNC] ProgressTracker encontrado, actualizándolo")
            
            # ⚡ ACTUALIZAR INMEDIATAMENTE - Esto es lo que la UI está esperando
            logger.info(f"[SYNC] Actualizando ProgressTracker con step=INITIALIZING...")
            update_result = await tracker.update_progress(
                tenant_id_str,
                connector_id_str,
                total_documents=0,
                processed_documents=0,
                step=SyncStep.INITIALIZING,
                current_message="🚀 Inicializando sincronización de Google Drive..."
            )
            
            if update_result:
                logger.info(f"[SYNC] ✅ ProgressTracker actualizado: step={update_result.step.value}, status={update_result.status}")
            else:
                logger.error(f"[SYNC] ❌ ERROR: update_progress retornó None")
            
            await tracker.append_log(
                tenant_id_str,
                connector_id_str,
                f"🚀 Iniciando sincronización de Google Drive (tipo: {sync_type})"
            )
            
            logger.info("[SYNC] ✅ Después de inicializar ProgressTracker - Primer update enviado a UI")
            
            # Obtener connector y tenant si no se proporcionan
            if not connector:
                from sqlalchemy import select
                connector_result = await self.db.execute(
                    select(Connector).where(Connector.id == self.connector_id)
                )
                connector = connector_result.scalar_one_or_none()
                if not connector:
                    raise ValueError(f"Connector {self.connector_id} not found")
            
            if not tenant:
                from sqlalchemy import select
                tenant_result = await self.db.execute(
                    select(Tenant).where(Tenant.id == self.tenant_id)
                )
                tenant = tenant_result.scalar_one_or_none()
                if not tenant:
                    raise ValueError(f"Tenant {self.tenant_id} not found")
            
            logger.info("[SYNC] Después de validar token y obtener connector/tenant")
            
            mode = sync_type  # Alias para compatibilidad
            start_time = datetime.now(timezone.utc)
            
            # 1. Crear entrada en ConnectorSyncLog (con manejo de error si la tabla no existe)
            sync_log = None
            try:
                sync_log = ConnectorSyncLog(
                    id=uuid.uuid4(),
                    tenant_id=self.tenant_id,
                    connector_type='google_drive',
                    connector_id=self.connector_id,
                    started_at=start_time,
                    status='running',
                    success_count=0,
                    error_count=0,
                    errors=[],
                    sync_metadata={}
                )
                self.db.add(sync_log)
                await self.db.flush()
                logger.info(f"[SYNC] ConnectorSyncLog creado: {sync_log.id}")
            except Exception as sync_log_error:
                logger.error(f"[SYNC] Error creando ConnectorSyncLog (tabla puede no existir): {sync_log_error}")
                # Continuar sin sync_log - no es crítico para el sync
                sync_log = None
            
            logger.info("[SYNC] Antes de listar archivos de Drive")
            
            # Contadores
            documents_found = 0
            documents_created = 0
            documents_updated = 0
            documents_skipped = 0
            documents_deleted = 0
            errors = []
            
            # 2. Determinar last_sync_at
            last_sync_at = connector.last_sync_at
            if mode == 'incremental' and last_sync_at:
                # Formatear para query de Google Drive
                last_sync_str = last_sync_at.strftime('%Y-%m-%dT%H:%M:%S')
                query = f"modifiedTime > '{last_sync_str}' and trashed = false"
            else:
                query = "trashed = false"
            
            logger.info(
                f"[GDRIVE V2] Iniciando sync {mode} para connector {self.connector_id}",
                extra={
                    "connector_id": str(self.connector_id),
                    "tenant_id": str(self.tenant_id),
                    "mode": mode,
                    "last_sync_at": last_sync_at.isoformat() if last_sync_at else None
                }
            )
            
            await tracker.update_progress(
                tenant_id_str,
                connector_id_str,
                total_documents=0,
                processed_documents=0,
                step=SyncStep.FETCHING_DOCUMENTS,
                current_message="📋 Listando archivos de Google Drive..."
            )
            await tracker.append_log(
                tenant_id_str,
                connector_id_str,
                f"📋 Listando archivos de Google Drive..."
            )
            
            # 3. Listar archivos usando drive_adapter
            files = await self.drive_adapter.list_files(
                query=query if mode == 'incremental' else None,
                include_trashed=False
            )
            documents_found = len(files)
            
            logger.info(
                f"[GDRIVE V2] Encontrados {documents_found} archivos",
                extra={"connector_id": str(self.connector_id), "files_count": documents_found}
            )
            
            await tracker.update_progress(
                tenant_id_str,
                connector_id_str,
                total_documents=documents_found,
                processed_documents=0,
                step=SyncStep.PROCESSING_DOCUMENTS,
                current_message=f"📄 Encontrados {documents_found} archivos para procesar"
            )
            await tracker.append_log(
                tenant_id_str,
                connector_id_str,
                f"📄 Encontrados {documents_found} archivos para procesar"
            )
            
            # 4. Procesar archivos en PARALELO (optimizado para velocidad)
            # OPTIMIZACIÓN: Procesar múltiples archivos en paralelo reduce tiempo total significativamente
            # - Priorizar archivos pequeños primero para feedback rápido
            # - Procesar hasta MAX_CONCURRENT_FILES archivos simultáneamente
            # - De 3 minutos (secuencial) → ~30-40 segundos (paralelo) para 16 documentos
            
            # Priorizar archivos pequeños primero (mejor UX - feedback rápido)
            files_sorted = sorted(files, key=lambda f: f.get('file_size', 0) or 0)
            
            max_concurrent = MAX_CONCURRENT_FILES
            semaphore = asyncio.Semaphore(max_concurrent)
            
            logger.info(f"[GDRIVE V2] 🚀 Iniciando procesamiento PARALELO de {documents_found} archivos (máx {max_concurrent} simultáneos, priorizando archivos pequeños)")
            
            # Contador compartido para progreso en tiempo real
            processed_count_lock = asyncio.Lock()
            processed_count_shared = 0
            
            async def process_single_file(file_data: Dict[str, Any], file_index: int) -> Dict[str, Any]:
                """
                Procesa un solo archivo. Retorna resultado con contadores.
                Actualiza el progreso en tiempo real después de procesar cada archivo.
                """
                async with semaphore:  # Limitar concurrencia
                    # ✅ VERIFICAR CANCELACIÓN ANTES DE PROCESAR
                    current_progress = await tracker.get_progress(tenant_id_str, connector_id_str)
                    if current_progress and current_progress.cancelled:
                        logger.info(f"[GDRIVE V2] Sincronización cancelada, deteniendo procesamiento")
                        return {'created': 0, 'updated': 0, 'skipped': 0, 'deleted': 0, 'error': 'cancelled'}
                    
                    result = {
                        'created': 0,
                        'updated': 0,
                        'skipped': 0,
                        'deleted': 0,
                        'error': None
                    }
                    
                    try:
                        file_id = file_data.get('file_id') or file_data.get('external_id')
                        if not file_id:
                            logger.warning(f"[GDRIVE V2] Archivo sin file_id, saltando")
                            return result
                        
                        # Actualizar progreso (solo mostrar que estamos procesando este archivo)
                        await tracker.append_log(
                            tenant_id_str,
                            connector_id_str,
                            f"📄 Procesando documento {file_index}/{documents_found}: {file_data.get('title', 'Sin título')[:50]}"
                        )
                        
                        # Verificar si está en papelera
                        if file_data.get('trashed', False):
                            # Usar nueva sesión para manejar archivo eliminado
                            from backend.src.database.connection import AsyncSessionLocal
                            async with AsyncSessionLocal() as delete_db:
                                existing_doc = await self._find_existing_document_in_session(delete_db, file_id)
                                if existing_doc:
                                    await DocumentRepository.update(
                                        delete_db,
                                        existing_doc.id,
                                        processing_status='deleted'
                                    )
                                    try:
                                        await self.qdrant_service.delete_vectors_by_document(
                                            str(self.tenant_id),
                                            str(existing_doc.id)
                                        )
                                    except Exception as e:
                                        logger.warning(f"[GDRIVE V2] Error eliminando vectores de Qdrant: {e}")
                                    await delete_db.commit()
                            result['deleted'] = 1
                            return result
                        
                        # ⚡ OPTIMIZACIÓN CRÍTICA: Verificar si el archivo cambió ANTES de descargar contenido
                        # Esto ahorra MUCHO tiempo y ancho de banda en archivos que no han cambiado
                        from backend.src.database.connection import AsyncSessionLocal
                        async with AsyncSessionLocal() as check_db:
                            existing_doc = await self._find_existing_document_in_session(check_db, file_id)
                            
                            if existing_doc:
                                # Verificar tiempo modificado PRIMERO (más rápido, no requiere descarga)
                                time_changed = (
                                    file_data.get('modified_time_iso') and 
                                    existing_doc.last_synced_at and
                                    datetime.fromisoformat(file_data.get('modified_time_iso')) > existing_doc.last_synced_at
                                )
                                
                                # ⚡ Si el tiempo NO cambió, saltar directamente (ahorro masivo)
                                if not time_changed:
                                    result['skipped'] = 1
                                    logger.debug(
                                        f"[GDRIVE V2] ⏭️  Documento sin cambios (tiempo igual) - SALTADO: {file_data.get('title', 'Sin título')[:50]}"
                                    )
                                    return result
                        
                        # ⚡ Solo descargar contenido si el archivo cambió o es nuevo
                        mime_type = file_data.get('mime_type', '')
                        try:
                            extraction_result = await self.drive_extractors.extract_content(file_id, mime_type)
                        except Exception as extract_error:
                            logger.error(f"[GDRIVE V2] Error extrayendo contenido de {file_id}: {extract_error}", exc_info=True)
                            result['error'] = f"Error extrayendo contenido: {str(extract_error)}"
                            return result
                        
                        raw_content = extraction_result.get('content', '')
                        parsed_structure = extraction_result.get('parsed_structure')
                        raw_binary = extraction_result.get('raw_binary')
                        extraction_format = extraction_result.get('format', '')
                        
                        # ⚡ Limpiar y convertir a Markdown si no viene ya en Markdown
                        from backend.src.utils.text_cleaner import clean_and_convert_to_markdown
                        
                        if extraction_format == 'markdown':
                            # Ya viene en Markdown, usar directamente
                            content = raw_content
                            logger.debug(f"[GDRIVE V2] Contenido ya en Markdown para {file_id}")
                        else:
                            # Limpiar y convertir a Markdown
                            content = clean_and_convert_to_markdown(raw_content)
                            logger.debug(f"[GDRIVE V2] Contenido convertido a Markdown para {file_id} ({len(raw_content)} -> {len(content)} chars)")
                        
                        # Calcular content_hash usando el contenido final (Markdown)
                        if content:
                            content_hash = hashlib.sha256(content.encode('utf-8')).hexdigest()
                        elif raw_binary:
                            content_hash = hashlib.sha256(raw_binary).hexdigest()
                        else:
                            modified_time = file_data.get('modified_time_iso', '')
                            content_hash = hashlib.sha256(f"{file_id}:{modified_time}".encode('utf-8')).hexdigest()
                        
                        # Obtener información del archivo
                        file_info = get_file_info_from_mime(mime_type)
                        
                        # ⚡ Obtener permisos y usuarios compartidos (OPCIONAL - solo si es necesario, para acelerar)
                        # ⚡ OPTIMIZACIÓN: Hacer permisos opcionales y en paralelo solo si realmente se necesitan
                        shared_users = []
                        # ⚡ OPTIMIZACIÓN: Saltar permisos por defecto para acelerar (se puede activar si se necesita)
                        get_permissions = os.getenv("GDRIVE_FETCH_PERMISSIONS", "false").lower() == "true"
                        if get_permissions:
                            try:
                                permissions = await self.metadata_enricher.get_file_permissions(file_id)
                                # Extraer usuarios compartidos (excluyendo owners)
                                owner_emails = {owner.get('email', owner.get('emailAddress', '')) for owner in file_data.get('owners', [])}
                                for perm in permissions:
                                    if perm.get('type') == 'user' and perm.get('role') != 'owner':
                                        user_email = perm.get('emailAddress', '')
                                        if user_email and user_email not in owner_emails:
                                            shared_users.append({
                                                'id': perm.get('id', ''),
                                                'email': user_email,
                                                'name': perm.get('displayName', ''),
                                                'role': perm.get('role', 'reader')  # 'reader', 'writer', 'commenter'
                                            })
                            except Exception as perm_error:
                                logger.debug(f"[GDRIVE V2] Error obteniendo permisos de {file_id}: {perm_error} (no crítico)")
                                # Continuar sin permisos - no es crítico
                        
                        # ⚡ Obtener folder_path completo usando el enricher si no está disponible
                        folder_path = file_data.get('folder_path', '')
                        if not folder_path and file_data.get('parents'):
                            try:
                                # Intentar obtener folder_path del enricher (puede ser costoso, pero solo si no está disponible)
                                enriched_metadata = await self.metadata_enricher.enrich_file_metadata(
                                    file_id, 
                                    file_data.get('raw_metadata', {})
                                )
                                folder_path = enriched_metadata.get('hierarchy', {}).get('folder_path', '')
                            except Exception as enrich_error:
                                logger.debug(f"[GDRIVE V2] Error obteniendo folder_path completo para {file_id}: {enrich_error} (continuando sin ruta completa)")
                                # Continuar sin folder_path completo - no es crítico
                        
                        # Construir metadata normalizada (con usuarios compartidos)
                        normalized_metadata = normalize_document_metadata_from_connector(
                            connector_type='google_drive',
                            raw_metadata=file_data.get('raw_metadata', {}),
                            enriched_metadata={
                                'owners': file_data.get('owners', []),
                                'shared_users': shared_users,  # ⚡ Añadir usuarios compartidos
                                'timestamps': {
                                    'created_at_iso': file_data.get('created_time_iso'),
                                    'modified_at_iso': file_data.get('modified_time_iso')
                                },
                                'hierarchy': {
                                    'folder_path': folder_path,  # ⚡ Usar folder_path obtenido del enricher si está disponible
                                    'parents': file_data.get('parents', [])
                                },
                                'last_modifying_user': file_data.get('last_modifying_user', {})
                            }
                        )
                        
                        # Convertir file_size a int
                        file_size_raw = file_data.get('file_size', 0)
                        if isinstance(file_size_raw, str):
                            try:
                                file_size = int(file_size_raw)
                            except (ValueError, TypeError):
                                file_size = 0
                        elif file_size_raw is None:
                            file_size = 0
                        else:
                            file_size = int(file_size_raw)
                        
                        # Extraer información del creador/propietario (mejorado)
                        owners = file_data.get('owners', [])
                        owner_email = file_data.get('owner_email', '')
                        owner_name = file_data.get('owner_name', '')
                        
                        # Si no hay owner_email en file_data, intentar obtenerlo de owners normalizados
                        if not owner_email and owners:
                            first_owner = owners[0] if isinstance(owners, list) and len(owners) > 0 else None
                            if first_owner:
                                # Los owners normalizados tienen 'email' y 'name'
                                if isinstance(first_owner, dict):
                                    owner_email = first_owner.get('email', first_owner.get('emailAddress', ''))
                                    owner_name = first_owner.get('name', first_owner.get('displayName', ''))
                        
                        # Log para debugging
                        if owner_email:
                            logger.debug(f"[GDRIVE V2] Creador detectado: {owner_email} ({owner_name})")
                        else:
                            logger.warning(f"[GDRIVE V2] No se pudo obtener email del creador para archivo {file_id}")
                        
                        document_payload = {
                            'external_id': file_id,
                            'file_type': file_info['file_type'],
                            'tenant_id': str(self.tenant_id),
                            'content': content,
                            'content_hash': content_hash,
                            'mime_type': mime_type,
                            'metadata': normalized_metadata,
                            'title': file_data.get('title', 'Untitled'),
                            'file_size': file_size,
                            'file_url': file_data.get('web_view_link', ''),
                            'source_type': 'google_drive',
                            'connector_type': 'google_drive',
                            'source': 'google_drive',
                            'origin_file_extension': file_info['extension'],
                            'created_by': owner_email or owner_name or '',  # Email o nombre del creador
                            'creator_email': owner_email,  # Email del creador (si está disponible)
                            'last_synced_at': datetime.now(timezone.utc)
                        }
                        
                        # Validar payload
                        validation_errors = validate_document_payload(document_payload)
                        if validation_errors:
                            if content_hash and not content:
                                # Archivo binario válido
                                pass
                            else:
                                result['error'] = f"Validation errors: {', '.join(validation_errors)}"
                                return result
                        
                        # Procesar documento (crear o actualizar) - ya verificamos tiempo arriba antes de descargar
                        from sqlalchemy.ext.asyncio import AsyncSession
                        from backend.src.database.connection import AsyncSessionLocal
                        
                        async with AsyncSessionLocal() as file_db:
                            try:
                                existing_doc = await self._find_existing_document_in_session(file_db, file_id)
                                
                                if existing_doc:
                                    # Verificar si necesita re-ingesta (ya verificamos tiempo arriba, ahora verificamos hash)
                                    hash_changed = existing_doc.content_hash != content_hash
                                    # time_changed ya lo verificamos arriba antes de descargar
                                    needs_reingest = hash_changed  # Si llegamos aquí, time_changed ya era True
                                    
                                    if needs_reingest:
                                        logger.info(
                                            f"[GDRIVE V2] 📝 Documento modificado detectado: {file_data.get('title', 'Sin título')[:50]} "
                                            f"(hash_changed={hash_changed}, time_changed={time_changed}) - Re-ingiriendo..."
                                        )
                                        # Actualizar documento (incluyendo metadatos del creador)
                                        await DocumentRepository.update(
                                            file_db,
                                            existing_doc.id,
                                            title=document_payload['title'],
                                            content_hash=content_hash,
                                            metadata=normalized_metadata,
                                            file_type=document_payload['file_type'],
                                            connector_type=document_payload['connector_type'],
                                            origin_file_extension=document_payload['origin_file_extension'],
                                            last_synced_at=document_payload['last_synced_at'],
                                            mime_type=mime_type,
                                            file_size=document_payload['file_size'],
                                            created_by=document_payload.get('created_by'),
                                            creator_email=document_payload.get('creator_email')
                                        )
                                        # PRIMERO: Crear/actualizar UniversalDocument
                                        try:
                                            universal_doc = build_universal_document_from_drive(
                                                tenant_id=self.tenant_id,
                                                file_id=file_id,
                                                file_data=file_data,
                                                normalized_metadata=normalized_metadata,
                                                text=content or "",
                                                parsed_structure=parsed_structure,
                                            )
                                            universal_doc_db = await upsert_universal_document(file_db, universal_doc)
                                            await file_db.flush()  # Flush para obtener el ID
                                        except Exception as universal_error:
                                            logger.error(
                                                f"[GDRIVE V2] Error creando UniversalDocument para {file_id}: {universal_error}",
                                                exc_info=True,
                                            )
                                            raise
                                        
                                        # SEGUNDO: Ingerir usando sistema universal
                                        if content and len(content.strip()) > 0:
                                            await self.ingestion_service.ingest_from_universal_document(
                                                universal_document_id=str(universal_doc_db.id),
                                                content=content,
                                                parsed_structure=parsed_structure,
                                                mime_type=mime_type,
                                                metadata={
                                                    **normalized_metadata,
                                                    'tenant_id': str(self.tenant_id),
                                                    'connector_id': str(self.connector_id),
                                                    'enriched': file_data
                                                },
                                                db_session=file_db,
                                                connector_type='google_drive'
                                            )
                                        
                                        await file_db.commit()
                                        result['updated'] = 1
                                        logger.info(
                                            f"[GDRIVE V2] ✅ Documento actualizado y re-ingerido: {file_data.get('title', 'Sin título')[:50]}"
                                        )
                                    else:
                                        result['skipped'] = 1
                                        logger.debug(
                                            f"[GDRIVE V2] ⏭️  Documento sin cambios (hash igual) - SALTADO: {file_data.get('title', 'Sin título')[:50]}"
                                        )
                                else:
                                    # Crear nuevo documento
                                    new_doc = await DocumentRepository.create(
                                        file_db,
                                        tenant_id=self.tenant_id,
                                        connector_id=self.connector_id,
                                        source_id=file_id,
                                        source_type='google_drive',
                                        title=document_payload['title'],
                                        metadata=normalized_metadata,
                                        content_hash=content_hash,
                                        mime_type=mime_type,
                                        file_size=document_payload['file_size'],
                                        file_url=document_payload.get('file_url'),
                                        file_type=document_payload['file_type'],
                                        connector_type=document_payload['connector_type'],
                                        origin_file_extension=document_payload['origin_file_extension'],
                                        external_id=file_id,
                                        source=document_payload['source'],
                                        created_by=document_payload.get('created_by'),
                                        creator_email=document_payload.get('creator_email'),
                                        last_synced_at=document_payload['last_synced_at']
                                    )
                                    await file_db.flush()
                                    
                                    # PRIMERO: Crear UniversalDocument
                                    try:
                                        universal_doc = build_universal_document_from_drive(
                                            tenant_id=self.tenant_id,
                                            file_id=file_id,
                                            file_data=file_data,
                                            normalized_metadata=normalized_metadata,
                                            text=content or "",
                                            parsed_structure=parsed_structure,
                                        )
                                        universal_doc_db = await upsert_universal_document(file_db, universal_doc)
                                        await file_db.flush()  # Flush para obtener el ID
                                    except Exception as universal_error:
                                        logger.error(
                                            f"[GDRIVE V2] Error creando UniversalDocument para nuevo archivo {file_id}: {universal_error}",
                                            exc_info=True,
                                        )
                                        raise
                                    
                                    # SEGUNDO: Ingerir usando sistema universal
                                    if content and len(content.strip()) > 0:
                                        await self.ingestion_service.ingest_from_universal_document(
                                            universal_document_id=str(universal_doc_db.id),
                                            content=content,
                                            parsed_structure=parsed_structure,
                                            mime_type=mime_type,
                                            metadata={
                                                **normalized_metadata,
                                                'tenant_id': str(self.tenant_id),
                                                'connector_id': str(self.connector_id),
                                                'enriched': file_data
                                            },
                                            db_session=file_db,
                                            connector_type='google_drive'
                                        )
                                    
                                    await file_db.commit()
                                    result['created'] = 1
                                    
                            except Exception as db_error:
                                await file_db.rollback()
                                raise db_error
                        
                        # ⚡ ACTUALIZAR PROGRESO EN TIEMPO REAL después de procesar este archivo
                        async with processed_count_lock:
                            nonlocal processed_count_shared
                            if result.get('created') or result.get('updated') or result.get('skipped') or result.get('deleted'):
                                processed_count_shared += 1
                                
                                # Actualizar progreso inmediatamente
                                await tracker.update_progress(
                                    tenant_id_str,
                                    connector_id_str,
                                    total_documents=documents_found,
                                    processed_documents=processed_count_shared,
                                    step=SyncStep.PROCESSING_DOCUMENTS,
                                    current_message=f"✅ Procesados {processed_count_shared}/{documents_found} archivos"
                                )
                        
                        return result
                        
                    except Exception as file_error:
                        error_msg = f"Error procesando archivo {file_data.get('file_id', 'unknown')}: {str(file_error)}"
                        logger.error(f"[GDRIVE V2] {error_msg}", exc_info=True)
                        result['error'] = error_msg
                        return result
            
            # Procesar todos los archivos en paralelo (usando lista ordenada por tamaño)
            tasks = [
                process_single_file(file_data, idx)
                for idx, file_data in enumerate(files_sorted, 1)
            ]
            
            logger.info(f"[GDRIVE V2] 📦 Creando {len(tasks)} tareas de procesamiento en paralelo...")
            
            # Ejecutar todas las tareas en paralelo (limitado por semáforo)
            # ⚡ NOTA: El progreso se actualiza DENTRO de process_single_file en tiempo real
            results = await asyncio.gather(*tasks, return_exceptions=True)
            
            logger.info(f"[GDRIVE V2] ✅ Procesamiento paralelo completado: {len(results)} resultados recibidos")
            
            # ✅ VERIFICAR CANCELACIÓN DESPUÉS DEL GATHER
            current_progress = await tracker.get_progress(tenant_id_str, connector_id_str)
            if current_progress and current_progress.cancelled:
                logger.info(f"[GDRIVE V2] Sincronización cancelada por el usuario")
                await tracker.append_log(
                    tenant_id_str,
                    connector_id_str,
                    "🛑 Sincronización cancelada por el usuario",
                    level="warning"
                )
                await tracker.finish_progress(
                    tenant_id_str,
                    connector_id_str,
                    status="cancelled"
                )
                # Actualizar conector a idle
                connector.sync_status = 'idle'
                sync_log.status = 'failed'
                sync_log.completed_at = datetime.now(timezone.utc)
                await self.db.commit()
                return {
                    'status': 'cancelled',
                    'documents_found': documents_found,
                    'documents_created': documents_created,
                    'documents_updated': documents_updated,
                    'documents_deleted': documents_deleted,
                    'metadata_extracted': 0,
                    'signals_extracted': 0
                }
            
            # Procesar resultados y actualizar contadores finales
            for idx, result in enumerate(results, 1):
                if isinstance(result, Exception):
                    # Error en la tarea
                    error_msg = f"Error procesando archivo {idx}: {str(result)}"
                    logger.error(f"[GDRIVE V2] {error_msg}", exc_info=True)
                    errors.append({
                        'error': error_msg,
                        'document_id': files_sorted[idx-1].get('file_id', 'unknown'),
                        'timestamp': datetime.now(timezone.utc).isoformat()
                    })
                elif result.get('error') == 'cancelled':
                    # ✅ Ignorar resultados de cancelación (no son errores reales)
                    continue
                elif result.get('error'):
                    # Error dentro del procesamiento
                    errors.append({
                        'error': result['error'],
                        'document_id': files_sorted[idx-1].get('file_id', 'unknown'),
                        'timestamp': datetime.now(timezone.utc).isoformat()
                    })
                else:
                    # Actualizar contadores finales (para estadísticas)
                    documents_created += result.get('created', 0)
                    documents_updated += result.get('updated', 0)
                    documents_skipped += result.get('skipped', 0)
                    documents_deleted += result.get('deleted', 0)
            
            # Actualizar progreso final (ya se actualizó en tiempo real, pero esto asegura el estado final)
            final_processed = documents_created + documents_updated + documents_skipped
            await tracker.update_progress(
                tenant_id_str,
                connector_id_str,
                total_documents=documents_found,
                processed_documents=final_processed,
                step=SyncStep.PROCESSING_DOCUMENTS,
                current_message=f"✅ Procesamiento completado: {final_processed}/{documents_found} archivos"
            )
            
            
            # 6. Actualizar connector (IMPORTANTE: actualizar sync_status a 'idle')
            connector.last_sync_at = datetime.now(timezone.utc)
            connector.sync_status = 'idle'
            await self.db.flush()  # Asegurar que se guarde el cambio de estado
            logger.info(f"[GDRIVE V2] ✅ Estado del conector actualizado a 'idle'")
            
            # 7. Completar ConnectorSyncLog (solo si existe)
            if sync_log:
                try:
                    completed_at = datetime.now(timezone.utc)
                    status = 'success' if len(errors) == 0 else ('partial' if documents_created + documents_updated > 0 else 'failed')
                    
                    sync_log.completed_at = completed_at
                    sync_log.success_count = documents_created + documents_updated
                    sync_log.error_count = len(errors)
                    sync_log.errors = errors[:100]  # Limitar a 100 errores
                    sync_log.status = status
                    sync_log.sync_metadata = {
                        'documents_found': documents_found,
                        'documents_created': documents_created,
                        'documents_updated': documents_updated,
                        'documents_skipped': documents_skipped,
                        'documents_deleted': documents_deleted,
                        'mode': mode
                    }
                except Exception as sync_log_update_error:
                    logger.error(f"[SYNC] Error actualizando sync_log: {sync_log_update_error}")
            
            # CRÍTICO: Commit final para asegurar que el estado se guarde
            await self.db.commit()
            logger.info(f"[GDRIVE V2] ✅ Commit final completado, estado 'idle' guardado correctamente")
            
            logger.info(
                f"[GDRIVE V2] Sync completado: {documents_created} creados, {documents_updated} actualizados, "
                f"{documents_skipped} saltados, {documents_deleted} eliminados, {len(errors)} errores",
                extra={
                    "connector_id": str(self.connector_id),
                    "status": status
                }
            )
            
            # Finalizar progreso exitosamente
            await tracker.finish_progress(
                tenant_id_str,
                connector_id_str,
                status="completed"
            )
            await tracker.append_log(
                tenant_id_str,
                connector_id_str,
                f"✅ Sincronización completada: {documents_created} creados, {documents_updated} actualizados, {documents_skipped} saltados, {documents_deleted} eliminados"
            )
            
            return {
                'status': status,
                'documents_found': documents_found,
                'documents_created': documents_created,
                'documents_updated': documents_updated,
                'documents_skipped': documents_skipped,
                'documents_deleted': documents_deleted,
                'errors_count': len(errors),
                'sync_log_id': str(sync_log.id) if sync_log else None
            }
        
        except Exception as e:
            logger.error(f"[GDRIVE V2] Error crítico en sync: {e}", exc_info=True)
            
            # Actualizar ProgressTracker con error
            try:
                await tracker.finish_progress(
                    tenant_id_str,
                    connector_id_str,
                    status="failed"
                )
                await tracker.append_log(
                    tenant_id_str,
                    connector_id_str,
                    f"❌ Error en sincronización: {str(e)}",
                    level="error"
                )
            except Exception as tracker_error:
                logger.error(f"[GDRIVE V2] Error actualizando ProgressTracker: {tracker_error}", exc_info=True)
            
            # Actualizar sync_log con error (solo si existe)
            try:
                if sync_log:
                    sync_log.status = 'failed'
                    sync_log.completed_at = datetime.now(timezone.utc)
                    sync_log.error_count = len(errors) + 1 if 'errors' in locals() else 1
                    if 'errors' in locals():
                        sync_log.errors.append({
                            'error': str(e),
                            'document_id': None,
                            'timestamp': datetime.now(timezone.utc).isoformat()
                        })
                    else:
                        sync_log.errors = [{
                            'error': str(e),
                            'document_id': None,
                            'timestamp': datetime.now(timezone.utc).isoformat()
                        }]
                
                # CRÍTICO: Actualizar estado del conector a 'error' ANTES del rollback
                if 'connector' in locals() and connector:
                    connector.sync_status = 'error'
                    connector.last_sync_at = datetime.now(timezone.utc)  # Actualizar timestamp
                    try:
                        await self.db.flush()  # Guardar el cambio de estado antes del rollback
                        logger.info(f"[GDRIVE V2] ✅ Estado del conector actualizado a 'error' (antes de rollback)")
                    except Exception as flush_error:
                        logger.error(f"[GDRIVE V2] Error en flush antes de rollback: {flush_error}")
                
                await self.db.rollback()  # Rollback primero
                
                # CRÍTICO: Después del rollback, actualizar el estado en una nueva transacción
                try:
                    if 'connector' in locals() and connector:
                        # Refrescar el objeto connector después del rollback
                        await self.db.refresh(connector)
                        connector.sync_status = 'error'
                        connector.last_sync_at = datetime.now(timezone.utc)
                        await self.db.commit()
                        logger.info(f"[GDRIVE V2] ✅ Estado del conector actualizado a 'error' (después de rollback)")
                except Exception as commit_error:
                    logger.error(f"[GDRIVE V2] Error actualizando estado después de rollback: {commit_error}")
                    try:
                        await self.db.rollback()
                    except:
                        pass
            except Exception as db_error:
                logger.error(f"[GDRIVE V2] Error actualizando sync_log: {db_error}", exc_info=True)
                try:
                    await self.db.rollback()
                except:
                    pass
            
            raise
    
    async def _find_existing_document(self, external_id: str) -> Optional[Document]:
        """Buscar documento existente por external_id (usa self.db)."""
        result = await self.db.execute(
            select(Document).where(
                Document.tenant_id == self.tenant_id,
                Document.connector_id == self.connector_id,
                Document.external_id == external_id
            )
        )
        return result.scalar_one_or_none()
    
    async def _find_existing_document_in_session(self, db_session: AsyncSession, external_id: str) -> Optional[Document]:
        """Buscar documento existente por external_id usando una sesión específica (para procesamiento paralelo)."""
        result = await db_session.execute(
            select(Document).where(
                Document.tenant_id == self.tenant_id,
                Document.connector_id == self.connector_id,
                Document.external_id == external_id
            )
        )
        return result.scalar_one_or_none()
    
    async def _handle_deleted_file(self, file_id: str):
        """Manejar archivo eliminado."""
        existing_doc = await self._find_existing_document(file_id)
        if existing_doc:
            # Marcar como eliminado
            await DocumentRepository.update(
                self.db,
                existing_doc.id,
                processing_status='deleted'
            )
            
            # Eliminar vectores de Qdrant
            try:
                await self.qdrant_service.delete_vectors_by_document(
                    str(self.tenant_id),
                    str(existing_doc.id)
                )
            except Exception as e:
                logger.warning(f"[GDRIVE V2] Error eliminando vectores de Qdrant: {e}")
            
            logger.info(f"[GDRIVE V2] Documento marcado como eliminado: {file_id}")
