"""
FASE 2: Google Calendar Connector v1.

Conector que sincroniza eventos de Google Calendar como documentos.
"""
from typing import Dict, Any, List, Optional, Literal
from uuid import UUID
from datetime import datetime, timezone, timedelta
import hashlib
import uuid
import asyncio

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from backend.src.database.models import Document, Connector, Tenant, ConnectorSyncLog
from backend.src.repositories.document_repository import DocumentRepository
from backend.src.connectors.providers.google.calendar_adapter import GoogleCalendarAdapter
from backend.src.connectors.providers.google.calendar_parser import GoogleCalendarParser
from backend.src.ingestion.service import IngestionService
from backend.src.vector.qdrant_service import QdrantVectorService
from backend.src.utils.validation import validate_document_payload
from backend.src.utils.metadata_schemas import (
    build_document_metadata,
    normalize_document_metadata_from_connector,
)
from backend.src.universal.mappers import build_universal_event_from_google_calendar
from backend.src.universal.repository import upsert_universal_event
from backend.src.utils.logging import get_logger
from backend.src.utils.constants import CALENDAR_MAX_EVENTS, MAX_CONCURRENT_FILES
from backend.src.services.progress_tracker import get_progress_tracker, SyncStep

logger = get_logger(__name__)


class GoogleCalendarConnector:
    """
    Google Calendar Connector v1 usando infraestructura unificada.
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
        self.calendar_adapter = GoogleCalendarAdapter(access_token)
        self.calendar_parser = GoogleCalendarParser()
    
    async def sync(
        self,
        sync_type: str = 'incremental',
        connector: Optional[Connector] = None,
        tenant: Optional[Tenant] = None,
        max_results: Optional[int] = None  # ⚡ Límite configurable desde frontend
    ) -> Dict[str, Any]:
        """
        Sincronizar eventos de Google Calendar.
        
        Args:
            sync_type: 'full' o 'incremental'
            connector: Registro del conector (opcional)
            tenant: Registro del tenant (opcional)
        
        Returns:
            Dict con estadísticas de sincronización
        """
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
        
        mode = sync_type  # Alias para compatibilidad
        start_time = datetime.now(timezone.utc)
        
        # 1. Crear entrada en ConnectorSyncLog
        sync_log = ConnectorSyncLog(
            id=uuid.uuid4(),
            tenant_id=self.tenant_id,
            connector_type='google_calendar',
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
        
        # ⚡ CRITICAL: Inicializar ProgressTracker
        tracker = get_progress_tracker()
        tenant_id_str = str(self.tenant_id)
        connector_id_str = str(self.connector_id)
        
        try:
            # Inicializar ProgressTracker
            existing_progress = await tracker.get_progress(tenant_id_str, connector_id_str)
            if not existing_progress:
                await tracker.start_progress(tenant_id_str, connector_id_str)
            
            await tracker.update_progress(
                tenant_id_str,
                connector_id_str,
                total_documents=0,
                processed_documents=0,
                step=SyncStep.INITIALIZING,
                current_message="🚀 Inicializando sincronización de Google Calendar..."
            )
            
            # Contadores
            events_found = 0
            documents_created = 0
            documents_updated = 0
            documents_skipped = 0
            errors = []
            
            # 2. Determinar rango de fechas para incremental
            time_min = None
            time_max = None
            
            if mode == 'incremental' and connector.last_sync_at:
                # Sincronizar eventos desde última sync hasta 30 días en el futuro
                time_min = connector.last_sync_at.isoformat()
                time_max = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
            else:
                # Full sync: últimos 90 días y próximos 30 días
                time_min = (datetime.now(timezone.utc) - timedelta(days=90)).isoformat()
                time_max = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
            
            logger.info(
                f"[CALENDAR V1] Iniciando sync {mode} para connector {self.connector_id}",
                extra={
                    "connector_id": str(self.connector_id),
                    "tenant_id": str(self.tenant_id),
                    "mode": mode,
                    "time_min": time_min,
                    "time_max": time_max
                }
            )
            
            await tracker.update_progress(
                tenant_id_str,
                connector_id_str,
                total_documents=0,
                processed_documents=0,
                step=SyncStep.FETCHING_DOCUMENTS,
                current_message="📅 Listando eventos de Google Calendar..."
            )
            
            # 3. Listar eventos usando calendar_adapter (con límite configurable)
            # Usar max_results del parámetro si está disponible, sino usar default de constants
            max_events = max_results if max_results is not None else CALENDAR_MAX_EVENTS
            events = await self.calendar_adapter.list_events(
                calendar_id='primary',
                time_min=time_min,
                time_max=time_max,
                max_results=max_events  # ⚡ Límite configurable desde frontend o default
            )
            events_found = len(events)
            
            logger.info(
                f"[CALENDAR V1] Encontrados {events_found} eventos (límite: {max_events})",
                extra={"connector_id": str(self.connector_id), "events_count": events_found, "max_results": max_events}
            )
            
            await tracker.update_progress(
                tenant_id_str,
                connector_id_str,
                total_documents=events_found,
                processed_documents=0,
                step=SyncStep.PROCESSING_DOCUMENTS,
                current_message=f"📅 Procesando {events_found} eventos..."
            )
            
            # 4. Procesar eventos en PARALELO (como Google Drive y Gmail)
            max_concurrent = MAX_CONCURRENT_FILES
            semaphore = asyncio.Semaphore(max_concurrent)
            processed_count_lock = asyncio.Lock()
            processed_count_shared = 0
            
            async def process_single_event(event_data: Dict[str, Any], event_index: int) -> Dict[str, Any]:
                """Procesa un solo evento. Retorna resultado con contadores."""
                async with semaphore:
                    # ✅ VERIFICAR CANCELACIÓN ANTES DE PROCESAR
                    current_progress = await tracker.get_progress(tenant_id_str, connector_id_str)
                    if current_progress and current_progress.cancelled:
                        logger.info(f"[CALENDAR] Sincronización cancelada, deteniendo procesamiento")
                        return {'created': 0, 'updated': 0, 'skipped': 0, 'error': 'cancelled'}
                    
                    result = {
                        'created': 0,
                        'updated': 0,
                        'skipped': 0,
                        'error': None
                    }
                    
                    try:
                        event_id = event_data.get('event_id') or event_data.get('external_id')
                        if not event_id:
                            logger.warning(f"[CALENDAR V1] Evento sin event_id, saltando")
                            result['skipped'] = 1
                            return result
                        
                        # Parsear contenido
                        parsed = self.calendar_parser.parse_event_content(event_data)
                        content = parsed.get('content', '')
                        
                        logger.debug(f"[CALENDAR V1] Evento {event_id} parseado: contenido={len(content)} chars, título={event_data.get('summary', 'Sin título')[:50]}")
                        
                        if not content:
                            logger.warning(f"[CALENDAR V1] Evento {event_id} sin contenido, saltando. Datos del evento: {list(event_data.keys())}")
                            result['skipped'] = 1
                            return result
                        
                        # Calcular content_hash
                        content_hash = hashlib.sha256(content.encode('utf-8')).hexdigest()
                        
                        # Extraer participantes (organizer + attendees)
                        organizer = event_data.get('organizer', {})
                        attendees = event_data.get('attendees', [])
                        participants = set()
                        if organizer.get('email'):
                            participants.add(organizer.get('email'))
                        for attendee in attendees:
                            if attendee.get('email'):
                                participants.add(attendee.get('email'))
                        
                        # Construir raw_metadata rico para el normalizador (similar a Google Drive/Notion)
                        raw_metadata = event_data.get('raw_metadata', {}) or {}
                        raw_metadata = {
                            **raw_metadata,
                            # ACL sintética basada en participantes
                            'acl': {
                                'users': list(participants),
                                'groups': [],
                                'roles': [],
                            },
                            # Timestamps normalizados
                            'timestamps': {
                                'created_at_iso': event_data.get('start_datetime_iso'),
                                'modified_at_iso': event_data.get('end_datetime_iso'),
                            },
                            # Propietarios y último modificador (organizer)
                            'owners': [{
                                'id': organizer.get('email', ''),
                                'email': organizer.get('email', ''),
                                'displayName': organizer.get('name', ''),
                            }],
                            'last_modifying_user': {
                                'email': organizer.get('email', ''),
                                'displayName': organizer.get('name', ''),
                            },
                            # Jerarquía ligera: podríamos usar calendar_id como workspace
                            'hierarchy': {
                                'calendar_id': event_data.get('calendar_id', organizer.get('email', '')),
                                'folder_path': event_data.get('calendar_id', organizer.get('email', '')),
                            },
                            # Metadata específica de evento
                            'summary': event_data.get('summary', ''),
                            'description': event_data.get('description', ''),
                            'location': event_data.get('location', ''),
                            'start_datetime': event_data.get('start_datetime', ''),
                            'end_datetime': event_data.get('end_datetime', ''),
                            'start_datetime_iso': event_data.get('start_datetime_iso', ''),
                            'end_datetime_iso': event_data.get('end_datetime_iso', ''),
                            'all_day': event_data.get('all_day', False),
                            'status': event_data.get('status', ''),
                            'visibility': event_data.get('visibility', ''),
                            'organizer': organizer,
                            'attendees': attendees,
                            'attendees_count': len(attendees),
                            'participants': list(participants),
                            'recurrence': event_data.get('recurrence', []),
                            'recurring_event_id': event_data.get('recurring_event_id', ''),
                        }

                        # Construir metadata normalizada usando el mismo flujo que otros conectores
                        normalized_metadata = normalize_document_metadata_from_connector(
                            connector_type='google_calendar',
                            raw_metadata=raw_metadata,
                            enriched_metadata={
                                'owners': raw_metadata.get('owners', []),
                                'timestamps': raw_metadata.get('timestamps', {}),
                                'hierarchy': raw_metadata.get('hierarchy', {}),
                                'last_modifying_user': raw_metadata.get('last_modifying_user', {}),
                            },
                        )
                        
                        # Construir document_payload
                        document_payload = {
                            'external_id': event_id,
                            'file_type': 'event',
                            'tenant_id': str(self.tenant_id),
                            'content': content,
                            'content_hash': content_hash,
                            'mime_type': 'text/calendar',
                            'metadata': normalized_metadata,
                            'title': event_data.get('summary', 'Untitled Event'),
                            'file_size': len(content),
                            'source_type': 'google_calendar',
                            'connector_type': 'google_calendar',
                            'source': 'google_calendar',
                            'origin_file_extension': None,
                            'created_by': organizer.get('email', ''),
                            'creator_email': organizer.get('email', ''),
                            'last_synced_at': datetime.now(timezone.utc)
                        }
                        
                        # Validar payload
                        validation_errors = validate_document_payload(document_payload)
                        if validation_errors:
                            error_msg = f"Validation errors for event {event_id}: {', '.join(validation_errors)}"
                            logger.error(f"[CALENDAR V1] {error_msg}. Payload: {list(document_payload.keys())}")
                            result['error'] = error_msg
                            return result
                        
                        logger.debug(f"[CALENDAR V1] Payload validado correctamente para evento {event_id}")
                        
                        # Detectar si el documento ya existe (usar nueva sesión para paralelización)
                        from backend.src.database.connection import AsyncSessionLocal
                        async with AsyncSessionLocal() as event_db:
                            try:
                                existing_doc = await self._find_existing_document_in_session(event_db, event_id)
                                logger.debug(f"[CALENDAR V1] Búsqueda de documento existente para {event_id}: {'encontrado' if existing_doc else 'no encontrado'}")
                                
                                if existing_doc:
                                    # Verificar si necesita actualización de METADATA (sin Qdrant)
                                    # Cuidamos el caso de datetimes con/sin zona horaria para evitar TypeError.
                                    needs_update = existing_doc.content_hash != content_hash
                                    
                                    end_iso = event_data.get('end_datetime_iso')
                                    if end_iso and existing_doc.last_synced_at:
                                        try:
                                            end_dt = datetime.fromisoformat(end_iso)
                                            # Normalizar a timezone-aware en UTC si viene sin tz
                                            if end_dt.tzinfo is None:
                                                end_dt = end_dt.replace(tzinfo=timezone.utc)
                                            last_synced = existing_doc.last_synced_at
                                            if last_synced.tzinfo is None:
                                                last_synced = last_synced.replace(tzinfo=timezone.utc)
                                            if end_dt > last_synced:
                                                needs_update = True
                                        except Exception:
                                            # Si el parseo falla, no forzamos actualización por fecha
                                            logger.warning(
                                                "[CALENDAR V1] No se pudo comparar end_datetime_iso con last_synced_at "
                                                f"para evento {event_id}",
                                                exc_info=True
                                            )
                                    
                                    if needs_update:
                                        # Actualizar solo metadata / hashes en Postgres (sin ingestion_service)
                                        await DocumentRepository.update(
                                            event_db,
                                            existing_doc.id,
                                            title=document_payload['title'],
                                            content_hash=content_hash,
                                            metadata=normalized_metadata,
                                            last_synced_at=document_payload['last_synced_at'],
                                            created_by=document_payload.get('created_by'),
                                            creator_email=document_payload.get('creator_email')
                                        )
                                        
                                        # Shadow write: UniversalEvent (sin Qdrant)
                                        try:
                                            universal_event = build_universal_event_from_google_calendar(
                                                tenant_id=self.tenant_id,
                                                event_id=event_id,
                                                event_data=event_data,
                                                text=content or "",
                                            )
                                            await upsert_universal_event(event_db, universal_event)
                                        except Exception as shadow_error:
                                            logger.warning(
                                                f"[CALENDAR V1] Error en escritura universal (EVENT) para {event_id}: {shadow_error}",
                                                exc_info=True,
                                            )
                                        
                                        # ✅ CRITICAL: Hacer commit SIEMPRE después de actualizar
                                        await event_db.commit()
                                        result['updated'] = 1
                                    else:
                                        # No necesita actualización, pero aún así intentar actualizar UniversalEvent
                                        try:
                                            universal_event = build_universal_event_from_google_calendar(
                                                tenant_id=self.tenant_id,
                                                event_id=event_id,
                                                event_data=event_data,
                                                text=content or "",
                                            )
                                            await upsert_universal_event(event_db, universal_event)
                                            await event_db.commit()
                                        except Exception as shadow_error:
                                            logger.warning(
                                                f"[CALENDAR V1] Error en escritura universal (EVENT) para {event_id}: {shadow_error}",
                                                exc_info=True,
                                            )
                                            await event_db.commit()
                                        
                                        result['skipped'] = 1
                                else:
                                    # Crear nuevo documento SOLO en Postgres (sin Qdrant)
                                    logger.info(f"[CALENDAR V1] Creando nuevo documento para evento {event_id}: {document_payload.get('title', 'Sin título')[:50]}")
                                    new_doc = await DocumentRepository.create(
                                        event_db,
                                        tenant_id=self.tenant_id,
                                        connector_id=self.connector_id,
                                        source_id=event_id,
                                        source_type='google_calendar',
                                        title=document_payload['title'],
                                        metadata=normalized_metadata,
                                        content_hash=content_hash,
                                        mime_type='text/calendar',
                                        file_size=len(content),
                                        file_type='event',
                                        connector_type='google_calendar',
                                        external_id=event_id,
                                        source='google_calendar',
                                        created_by=document_payload.get('created_by'),
                                        creator_email=document_payload.get('creator_email'),
                                        last_synced_at=document_payload['last_synced_at']
                                    )
                                    await event_db.flush()
                                    logger.info(f"[CALENDAR V1] Documento creado en sesión (ID: {new_doc.id}), haciendo flush...")
                                    
                                    # Shadow write: UniversalEvent
                                    try:
                                        universal_event = build_universal_event_from_google_calendar(
                                            tenant_id=self.tenant_id,
                                            event_id=event_id,
                                            event_data=event_data,
                                            text=content or "",
                                        )
                                        await upsert_universal_event(event_db, universal_event)
                                        logger.info(f"[CALENDAR V1] UniversalEvent creado para {event_id}")
                                    except Exception as shadow_error:
                                        logger.warning(
                                            f"[CALENDAR V1] Error en escritura universal (EVENT) para nuevo evento {event_id}: {shadow_error}",
                                            exc_info=True,
                                        )
                                    
                                    # ✅ CRITICAL: Hacer commit SIEMPRE después de crear
                                    await event_db.commit()
                                    logger.info(f"[CALENDAR V1] ✅ Commit realizado para evento {event_id} (documento ID: {new_doc.id})")
                                    result['created'] = 1
                                
                            except Exception as db_error:
                                await event_db.rollback()
                                raise db_error
                        
                        # ⚡ ACTUALIZAR PROGRESO EN TIEMPO REAL
                        async with processed_count_lock:
                            nonlocal processed_count_shared
                            if result.get('created') or result.get('updated') or result.get('skipped'):
                                processed_count_shared += 1
                                await tracker.update_progress(
                                    tenant_id_str,
                                    connector_id_str,
                                    total_documents=events_found,
                                    processed_documents=processed_count_shared,
                                    step=SyncStep.PROCESSING_DOCUMENTS,
                                    current_message=f"✅ Procesados {processed_count_shared}/{events_found} eventos"
                                )
                        
                        return result
                        
                    except Exception as event_error:
                        error_msg = f"Error procesando evento {event_data.get('event_id', 'unknown')}: {str(event_error)}"
                        logger.error(f"[CALENDAR V1] {error_msg}", exc_info=True)
                        result['error'] = error_msg
                        return result
            
            # Procesar todos los eventos en paralelo
            tasks = [
                process_single_event(event_data, idx)
                for idx, event_data in enumerate(events, 1)
            ]
            
            logger.info(f"[CALENDAR V1] 🚀 Iniciando procesamiento PARALELO de {events_found} eventos (máx {max_concurrent} simultáneos)")
            
            if events_found == 0:
                logger.warning(f"[CALENDAR V1] ⚠️ No se encontraron eventos para sincronizar. time_min={time_min}, time_max={time_max}")
            
            results = await asyncio.gather(*tasks, return_exceptions=True)
            
            logger.info(f"[CALENDAR V1] ✅ Procesamiento paralelo completado: {len(results)} resultados recibidos")
            
            # ✅ VERIFICAR CANCELACIÓN DESPUÉS DEL GATHER
            current_progress = await tracker.get_progress(tenant_id_str, connector_id_str)
            if current_progress and current_progress.cancelled:
                logger.info(f"[CALENDAR V1] Sincronización cancelada por el usuario")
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
                    'documents_found': events_found,
                    'documents_created': documents_created,
                    'documents_updated': documents_updated,
                    'documents_deleted': 0,
                    'metadata_extracted': 0,
                    'signals_extracted': 0
                }
            
            # Procesar resultados
            for idx, result in enumerate(results, 1):
                if isinstance(result, Exception):
                    error_msg = f"Error procesando evento {idx}: {str(result)}"
                    logger.error(f"[CALENDAR V1] {error_msg}", exc_info=True)
                    errors.append({
                        'error': error_msg,
                        'document_id': events[idx-1].get('event_id', 'unknown') if idx <= len(events) else 'unknown',
                        'timestamp': datetime.now(timezone.utc).isoformat()
                    })
                elif result.get('error') == 'cancelled':
                    # ✅ Ignorar resultados de cancelación (no son errores reales)
                    continue
                elif result.get('error'):
                    errors.append({
                        'error': result['error'],
                        'document_id': events[idx-1].get('event_id', 'unknown') if idx <= len(events) else 'unknown',
                        'timestamp': datetime.now(timezone.utc).isoformat()
                    })
                else:
                    documents_created += result.get('created', 0)
                    documents_updated += result.get('updated', 0)
                    documents_skipped += result.get('skipped', 0)
            
            # 5. Actualizar connector
            connector.last_sync_at = datetime.now(timezone.utc)
            connector.sync_status = 'idle'
            
            # 6. Completar ConnectorSyncLog
            completed_at = datetime.now(timezone.utc)
            status = 'success' if len(errors) == 0 else ('partial' if documents_created + documents_updated > 0 else 'failed')
            
            sync_log.completed_at = completed_at
            sync_log.success_count = documents_created + documents_updated
            sync_log.error_count = len(errors)
            sync_log.errors = errors[:100]
            sync_log.status = status
            sync_log.sync_metadata = {
                'events_found': events_found,
                'documents_created': documents_created,
                'documents_updated': documents_updated,
                'documents_skipped': documents_skipped,
                'mode': mode
            }
            
            await self.db.commit()
            
            logger.info(
                f"[CALENDAR V1] Sync completado: {documents_created} creados, {documents_updated} actualizados, "
                f"{documents_skipped} saltados, {len(errors)} errores",
                extra={"connector_id": str(self.connector_id), "status": status}
            )
            
            # Finalizar progreso exitosamente para que el frontend cierre el stream
            try:
                await tracker.finish_progress(
                    tenant_id_str,
                    connector_id_str,
                    status="completed" if status in ("success", "partial") else "failed",
                )
                await tracker.append_log(
                    tenant_id_str,
                    connector_id_str,
                    f"✅ Sync Google Calendar completado: {documents_created} creados, "
                    f"{documents_updated} actualizados, {documents_skipped} saltados"
                )
            except Exception as tracker_error:
                logger.warning(
                    f"[CALENDAR V1] Error actualizando ProgressTracker al finalizar: {tracker_error}",
                    exc_info=True
                )
            
            return {
                'status': status,
                'events_found': events_found,
                'documents_created': documents_created,
                'documents_updated': documents_updated,
                'documents_skipped': documents_skipped,
                'errors_count': len(errors),
                'sync_log_id': str(sync_log.id)
            }
        
        except Exception as e:
            logger.error(f"[CALENDAR V1] Error crítico en sync: {e}", exc_info=True)
            
            sync_log.status = 'failed'
            sync_log.completed_at = datetime.now(timezone.utc)
            sync_log.error_count = len(errors) + 1
            sync_log.errors.append({
                'error': str(e),
                'document_id': None,
                'timestamp': datetime.now(timezone.utc).isoformat()
            })
            
            connector.sync_status = 'error'
            await self.db.commit()

            # Intentar marcar el progreso como fallido para que el frontend deje de "esperar"
            try:
                await tracker.finish_progress(
                    tenant_id_str,
                    connector_id_str,
                    status="failed",
                )
                await tracker.append_log(
                    tenant_id_str,
                    connector_id_str,
                    f"❌ Error en sincronización de Google Calendar: {str(e)}",
                    level="error",
                )
            except Exception as tracker_error:
                logger.warning(
                    f"[CALENDAR V1] Error actualizando ProgressTracker tras fallo: {tracker_error}",
                    exc_info=True
                )

            raise
    
    async def _find_existing_document(self, external_id: str) -> Optional[Document]:
        """Buscar documento existente por external_id."""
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
