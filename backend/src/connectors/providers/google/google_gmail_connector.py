"""
FASE 2: Gmail Connector v1.

Conector que sincroniza emails de Gmail como documentos.
"""
from typing import Dict, Any, List, Optional, Literal
from uuid import UUID
from datetime import datetime, timezone
import hashlib
import uuid
import asyncio

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from backend.src.database.models import Document, Connector, Tenant, ConnectorSyncLog
from backend.src.repositories.document_repository import DocumentRepository
from backend.src.connectors.providers.google.gmail_adapter import GmailAdapter
from backend.src.connectors.providers.google.gmail_parser import GmailParser
from backend.src.ingestion.service import IngestionService
from backend.src.vector.qdrant_service import QdrantVectorService
from backend.src.utils.validation import validate_document_payload
from backend.src.utils.metadata_schemas import (
    build_document_metadata,
    normalize_document_metadata_from_connector,
)
from backend.src.universal.mappers import build_universal_message_from_gmail
from backend.src.universal.repository import upsert_universal_message
from backend.src.utils.logging import get_logger
from backend.src.utils.constants import GMAIL_MAX_MESSAGES, MAX_CONCURRENT_FILES
from backend.src.services.progress_tracker import get_progress_tracker, SyncStep

logger = get_logger(__name__)


class GoogleGmailConnector:
    """
    Gmail Connector v1 usando infraestructura unificada.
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
        self.gmail_adapter = GmailAdapter(access_token)
        self.gmail_parser = GmailParser()
    
    async def sync(
        self,
        sync_type: str = 'incremental',
        connector: Optional[Connector] = None,
        tenant: Optional[Tenant] = None,
        max_results: Optional[int] = None  # ⚡ Límite configurable desde frontend
    ) -> Dict[str, Any]:
        """
        Sincronizar emails de Gmail.
        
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
            connector_type='gmail',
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
                current_message="🚀 Inicializando sincronización de Gmail..."
            )
            
            # Contadores
            messages_found = 0
            documents_created = 0
            documents_updated = 0
            documents_skipped = 0
            errors = []
            
            # 2. Determinar query para incremental
            query = None
            if mode == 'incremental' and connector.last_sync_at:
                # Gmail query: after:YYYY/MM/DD
                date_str = connector.last_sync_at.strftime('%Y/%m/%d')
                query = f"after:{date_str}"
            
            logger.info(
                f"[GMAIL V1] Iniciando sync {mode} para connector {self.connector_id}",
                extra={
                    "connector_id": str(self.connector_id),
                    "tenant_id": str(self.tenant_id),
                    "mode": mode
                }
            )
            
            await tracker.update_progress(
                tenant_id_str,
                connector_id_str,
                total_documents=0,
                processed_documents=0,
                step=SyncStep.FETCHING_DOCUMENTS,
                current_message="📋 Listando emails de Gmail..."
            )
            
            # 3. Listar mensajes usando gmail_adapter (con límite configurable)
            # Usar max_results del parámetro si está disponible, sino usar default de constants
            max_messages = max_results if max_results is not None else GMAIL_MAX_MESSAGES
            # Proteger límites: entre 1 y 5000 como máximo absoluto
            if max_messages <= 0:
                max_messages = 1
            if max_messages > 5000:
                max_messages = 5000

            # ⚡ Comportamiento especial en sync "full": reparto INBOX / SENT
            if mode == 'full':
                # Distribución automática N/2 INBOX, N/2 SENT (respetando el total N)
                inbox_limit = max_messages // 2
                sent_limit = max_messages - inbox_limit

                # Asegurar al menos 1 en cada lado si N >= 2
                if max_messages >= 2:
                    if inbox_limit == 0:
                        inbox_limit = 1
                        sent_limit = max_messages - 1
                    if sent_limit == 0:
                        sent_limit = 1
                        inbox_limit = max_messages - 1

                logger.info(
                    f"[GMAIL V1] Full sync: repartiendo {max_messages} mensajes en "
                    f"{inbox_limit} INBOX y {sent_limit} SENT",
                    extra={
                        "connector_id": str(self.connector_id),
                        "max_messages": max_messages,
                        "inbox_limit": inbox_limit,
                        "sent_limit": sent_limit,
                    },
                )

                # INBOX (recibidos) sin SPAM/TRASH
                inbox_ids = await self.gmail_adapter.list_messages(
                    query=None,  # primera carga, sin filtro por fecha
                    max_results=inbox_limit,
                    label_ids=["INBOX"],
                    exclude_spam_trash=True,
                )

                # SENT (enviados) sin SPAM/TRASH
                sent_ids = await self.gmail_adapter.list_messages(
                    query=None,
                    max_results=sent_limit,
                    label_ids=["SENT"],
                    exclude_spam_trash=True,
                )

                # Unir y deduplicar manteniendo prioridad INBOX luego SENT
                seen = set()
                message_ids: List[str] = []
                for mid in inbox_ids + sent_ids:
                    if mid not in seen:
                        seen.add(mid)
                        message_ids.append(mid)

                # Respetar límite global N
                if len(message_ids) > max_messages:
                    message_ids = message_ids[:max_messages]
            else:
                # Incremental: también dividir entre INBOX y SENT para mantener balance
                # Distribución automática N/2 INBOX, N/2 SENT (respetando el total N)
                inbox_limit = max_messages // 2
                sent_limit = max_messages - inbox_limit

                # Asegurar al menos 1 en cada lado si N >= 2
                if max_messages >= 2:
                    if inbox_limit == 0:
                        inbox_limit = 1
                        sent_limit = max_messages - 1
                    if sent_limit == 0:
                        sent_limit = 1
                        inbox_limit = max_messages - 1

                logger.info(
                    f"[GMAIL V1] Incremental sync: repartiendo {max_messages} mensajes en "
                    f"{inbox_limit} INBOX y {sent_limit} SENT",
                    extra={
                        "connector_id": str(self.connector_id),
                        "max_messages": max_messages,
                        "inbox_limit": inbox_limit,
                        "sent_limit": sent_limit,
                    },
                )

                # INBOX (recibidos) con query de fecha si está disponible
                inbox_ids = await self.gmail_adapter.list_messages(
                    query=query,
                    max_results=inbox_limit,
                    label_ids=["INBOX"],
                    exclude_spam_trash=True,
                )

                # SENT (enviados) con query de fecha si está disponible
                sent_ids = await self.gmail_adapter.list_messages(
                    query=query,
                    max_results=sent_limit,
                    label_ids=["SENT"],
                    exclude_spam_trash=True,
                )

                # Unir y deduplicar manteniendo prioridad INBOX luego SENT
                seen = set()
                message_ids: List[str] = []
                for mid in inbox_ids + sent_ids:
                    if mid not in seen:
                        seen.add(mid)
                        message_ids.append(mid)

                # Respetar límite global N
                if len(message_ids) > max_messages:
                    message_ids = message_ids[:max_messages]

            messages_found = len(message_ids)
            
            logger.info(
                f"[GMAIL V1] Encontrados {messages_found} mensajes (límite: {max_messages})",
                extra={"connector_id": str(self.connector_id), "messages_count": messages_found, "max_results": max_messages}
            )
            
            await tracker.update_progress(
                tenant_id_str,
                connector_id_str,
                total_documents=messages_found,
                processed_documents=0,
                step=SyncStep.PROCESSING_DOCUMENTS,
                current_message=f"📧 Procesando {messages_found} emails..."
            )
            
            # 4. Procesar mensajes en PARALELO (como Google Drive)
            max_concurrent = MAX_CONCURRENT_FILES
            semaphore = asyncio.Semaphore(max_concurrent)
            processed_count_lock = asyncio.Lock()
            processed_count_shared = 0
            
            async def process_single_message(message_id: str, msg_index: int) -> Dict[str, Any]:
                """Procesa un solo mensaje. Retorna resultado con contadores."""
                async with semaphore:
                    # ✅ VERIFICAR CANCELACIÓN ANTES DE PROCESAR
                    current_progress = await tracker.get_progress(tenant_id_str, connector_id_str)
                    if current_progress and current_progress.cancelled:
                        logger.info(f"[GMAIL] Sincronización cancelada, deteniendo procesamiento")
                        return {'created': 0, 'updated': 0, 'skipped': 0, 'error': 'cancelled'}
                    
                    result = {
                        'created': 0,
                        'updated': 0,
                        'skipped': 0,
                        'error': None
                    }
                    
                    try:
                        # Obtener mensaje completo
                        email_data = await self.gmail_adapter.get_message(message_id)
                        
                        # Parsear contenido
                        parsed = self.gmail_parser.parse_email_content(email_data)
                        content = parsed.get('content', '')
                        
                        if not content:
                            logger.warning(f"[GMAIL V1] Mensaje {message_id} sin contenido, saltando")
                            result['skipped'] = 1
                            return result
                        
                        # Calcular content_hash
                        content_hash = hashlib.sha256(content.encode('utf-8')).hexdigest()
                        
                        # Extraer participantes (from, to, cc, bcc, reply-to)
                        participants = set()
                        if email_data.get('from'):
                            participants.add(email_data.get('from'))
                        if email_data.get('to'):
                            participants.update([e.strip() for e in email_data.get('to', '').split(',') if e.strip()])
                        if email_data.get('cc'):
                            participants.update([e.strip() for e in email_data.get('cc', '').split(',') if e.strip()])
                        if email_data.get('bcc'):
                            participants.update([e.strip() for e in email_data.get('bcc', '').split(',') if e.strip()])
                        if email_data.get('reply_to'):
                            participants.add(email_data.get('reply_to'))
                        
                        # Determinar origen de la sincronización
                        origin = 'initial_sync' if mode == 'full' else 'recurring_sync'

                        # Construir raw_metadata rico para el normalizador (similar a Google Drive/Notion)
                        raw_metadata = email_data.get('raw_metadata', {}) or {}
                        raw_metadata = {
                            **raw_metadata,
                            # ACL sintética basada en participantes
                            'acl': {
                                'users': list(participants),
                                'groups': [],
                                'roles': []
                            },
                            # Timestamps normalizados
                            'timestamps': {
                                'created_at_iso': email_data.get('date_iso'),
                                'modified_at_iso': email_data.get('date_iso'),
                            },
                            # Propietarios y último modificador
                            'owners': [{
                                'id': email_data.get('from', ''),
                                'email': email_data.get('from', ''),
                                'displayName': email_data.get('from', ''),
                            }],
                            'last_modifying_user': {
                                'email': email_data.get('from', ''),
                                'displayName': email_data.get('from', ''),
                            },
                            # Jerarquía ligera basada en labels/categorías
                            'hierarchy': {
                                'folder_path': ', '.join(email_data.get('labels', [])) if email_data.get('labels') else '',
                                'labels': email_data.get('labels', []),
                            },
                            # Metadata específica de correo
                            'thread_id': email_data.get('thread_id', ''),
                            'labels': email_data.get('labels', []),
                            'snippet': email_data.get('snippet', ''),
                            'from': email_data.get('from', ''),
                            'to': email_data.get('to', ''),
                            'cc': email_data.get('cc', ''),
                            'bcc': email_data.get('bcc', ''),
                            'reply_to': email_data.get('reply_to', ''),
                            'subject': email_data.get('subject', ''),
                            'attachments': email_data.get('attachments', []),
                            'participants': list(participants),
                            'in_reply_to': email_data.get('in_reply_to'),
                            'references': email_data.get('references'),
                            'date_iso': email_data.get('date_iso'),
                            # Origen de este registro (inicial vs recurrente)
                            'origin': origin,
                        }

                        # Construir metadata normalizada usando el mismo flujo que otros conectores
                        normalized_metadata = normalize_document_metadata_from_connector(
                            connector_type='gmail',
                            raw_metadata=raw_metadata,
                            enriched_metadata={
                                'owners': raw_metadata.get('owners', []),
                                'timestamps': raw_metadata.get('timestamps', {}),
                                'hierarchy': raw_metadata.get('hierarchy', {}),
                                'last_modifying_user': raw_metadata.get('last_modifying_user', {}),
                            },
                        )

                        # ⚡ Añadir campos derivados planos útiles para filtros/consultas (tanto en Postgres como en Qdrant)
                        try:
                            normalized_metadata = {
                                **normalized_metadata,
                                # Identificadores y origen
                                'thread_id': raw_metadata.get('thread_id', ''),
                                'gmail_message_id': email_data.get('message_id', ''),
                                'gmail_internal_date': raw_metadata.get('internal_date') or email_data.get('internal_date', ''),
                                'origin': origin,
                                # Participantes y remitente
                                'from_email': email_data.get('from', ''),
                                'to_emails': [e.strip() for e in (email_data.get('to') or '').split(',') if e.strip()],
                                'cc_emails': [e.strip() for e in (email_data.get('cc') or '').split(',') if e.strip()],
                                'bcc_emails': [e.strip() for e in (email_data.get('bcc') or '').split(',') if e.strip()],
                                'participants_emails': list(participants),
                                # Etiquetas
                                'gmail_labels': email_data.get('labels', []),
                                # Timestamps útiles
                                'sent_at_iso': email_data.get('date_iso'),
                            }
                        except Exception:
                            # En caso de cualquier problema al enriquecer, no romper la sync
                            logger.warning("[GMAIL V1] No se pudieron añadir todos los campos derivados a normalized_metadata", exc_info=True)
                        
                        # Construir document_payload
                        document_payload = {
                            'external_id': message_id,
                            'file_type': 'email',
                            'tenant_id': str(self.tenant_id),
                            'content': content,
                            'content_hash': content_hash,
                            'mime_type': 'message/rfc822',
                            'metadata': normalized_metadata,
                            'title': email_data.get('subject', '(Sin asunto)'),
                            'file_size': len(content),
                            'source_type': 'gmail',
                            'connector_type': 'gmail',
                            'source': 'gmail',
                            'origin_file_extension': None,
                            'created_by': email_data.get('from', ''),
                            'creator_email': email_data.get('from', ''),
                            'last_synced_at': datetime.now(timezone.utc)
                        }
                        
                        # Validar payload
                        validation_errors = validate_document_payload(document_payload)
                        if validation_errors:
                            error_msg = f"Validation errors for message {message_id}: {', '.join(validation_errors)}"
                            logger.error(f"[GMAIL V1] {error_msg}")
                            result['error'] = error_msg
                            return result
                        
                        # Detectar si el documento ya existe (usar nueva sesión para paralelización)
                        from backend.src.database.connection import AsyncSessionLocal
                        async with AsyncSessionLocal() as msg_db:
                            try:
                                # NUEVO SISTEMA: Trabajar directamente con universal_messages
                                # Buscar si ya existe en universal_messages
                                from backend.src.database.models import UniversalMessage
                                from sqlalchemy import select
                                
                                existing_universal_result = await msg_db.execute(
                                    select(UniversalMessage).where(
                                        UniversalMessage.tenant_id == self.tenant_id,
                                        UniversalMessage.external_id == message_id,
                                        UniversalMessage.source == 'gmail'
                                    )
                                )
                                existing_universal = existing_universal_result.scalar_one_or_none()
                                
                                # ⚡ PROCESAR ADJUNTOS PRIMERO: Descargar, extraer contenido y actualizar email_data
                                # Esto permite que el contenido markdown se incluya en el payload del mensaje
                                attachments = email_data.get('attachments', [])
                                attachments_processed = []
                                
                                if attachments:
                                    logger.info(f"[GMAIL] Procesando {len(attachments)} adjuntos del mensaje {message_id}")
                                    from backend.src.universal.mappers import build_universal_document_from_drive
                                    from backend.src.universal.repository import upsert_universal_document
                                    from backend.src.parsers.universal_parser import UniversalParser
                                    from backend.src.connectors.providers.google.mime_helper import get_file_info_from_mime
                                    from backend.src.utils.text_cleaner import clean_and_convert_to_markdown
                                    from pathlib import Path
                                    
                                    parser = UniversalParser()
                                    
                                    for att_idx, attachment in enumerate(attachments):
                                        if not isinstance(attachment, dict):
                                            continue
                                        
                                        attachment_id = attachment.get('attachment_id')
                                        filename = attachment.get('filename') or f'attachment_{att_idx}'
                                        mime_type = attachment.get('mime_type') or 'application/octet-stream'
                                        size = attachment.get('size', 0)
                                        
                                        if not attachment_id:
                                            logger.warning(f"[GMAIL] Adjunto {filename} sin attachment_id, saltando")
                                            # Aún así agregar al attachment sin contenido
                                            attachments_processed.append(attachment)
                                            continue
                                        
                                        try:
                                            # Descargar adjunto
                                            logger.debug(f"[GMAIL] Descargando adjunto {filename} (ID: {attachment_id})")
                                            attachment_content = await self.gmail_adapter.download_attachment(
                                                message_id,
                                                attachment_id
                                            )
                                            
                                            # Obtener información del archivo
                                            file_info = get_file_info_from_mime(mime_type)
                                            
                                            # Parsear contenido del adjunto
                                            parsed_attachment = await parser.parse_bytes(
                                                attachment_content,
                                                mime_type=mime_type
                                            )
                                            
                                            # Extraer texto
                                            paragraphs = parsed_attachment.get('paragraphs', [])
                                            attachment_text = '\n\n'.join([
                                                p.get('text', '') for p in paragraphs if p.get('text')
                                            ])
                                            
                                            # ⚡ Convertir contenido a markdown
                                            attachment_markdown = ""
                                            if attachment_text:
                                                attachment_markdown = clean_and_convert_to_markdown(attachment_text)
                                            elif parsed_attachment.get('markdown'):
                                                # Si el parser ya generó markdown, usarlo
                                                attachment_markdown = parsed_attachment.get('markdown', '')
                                            
                                            # Actualizar el attachment con el contenido markdown
                                            attachment['content_markdown'] = attachment_markdown
                                            attachments_processed.append(attachment)
                                            
                                            # Calcular hash
                                            attachment_hash = hashlib.sha256(attachment_content).hexdigest()
                                            
                                            # Obtener extensión del archivo
                                            file_extension = file_info.get('extension', '')
                                            if not file_extension and filename:
                                                # Intentar obtener extensión del nombre del archivo
                                                path = Path(filename)
                                                if path.suffix:
                                                    file_extension = path.suffix.lstrip('.')
                                            
                                            # Construir metadata para el adjunto
                                            attachment_metadata = {
                                                'source': 'gmail_attachment',
                                                'parent_message_id': message_id,
                                                'parent_message_subject': email_data.get('subject', ''),
                                                'attachment_filename': filename,
                                                'attachment_mime_type': mime_type,
                                                'attachment_size': size,
                                                'attachment_id': attachment_id,
                                                'tenant_id': str(self.tenant_id),
                                                'connector_id': str(self.connector_id),
                                            }
                                            
                                            # Construir file_data para el mapper
                                            attachment_file_data = {
                                                'title': filename,
                                                'file_type': file_info.get('file_type', 'file'),
                                                'origin_file_extension': file_extension,
                                                'mime_type': mime_type,
                                                'file_size': size,
                                                'created_time_iso': email_data.get('date_iso'),  # Usar fecha del email
                                                'modified_time_iso': email_data.get('date_iso'),
                                                'owners': [{
                                                    'email': email_data.get('from', ''),
                                                    'name': email_data.get('from', '')
                                                }],
                                            }
                                            
                                            # Construir normalized_metadata
                                            attachment_normalized_metadata = {
                                                'owners': attachment_file_data.get('owners', []),
                                                'timestamps': {
                                                    'created_at_iso': email_data.get('date_iso'),
                                                    'modified_at_iso': email_data.get('date_iso'),
                                                },
                                                'hierarchy': {
                                                    'folder_path': f"Gmail/{email_data.get('subject', 'Sin asunto')}",
                                                    'parents': []
                                                },
                                            }
                                            
                                            # Crear external_id único para el adjunto
                                            attachment_external_id = f"{message_id}_{attachment_id}"
                                            
                                            # Construir UniversalDocument para el adjunto
                                            attachment_universal_doc = build_universal_document_from_drive(
                                                tenant_id=self.tenant_id,
                                                file_id=attachment_external_id,
                                                file_data=attachment_file_data,
                                                normalized_metadata=attachment_normalized_metadata,
                                                text=attachment_text or "",
                                                parsed_structure=parsed_attachment,
                                            )
                                            # Ajustar source a 'gmail' en lugar de 'drive'
                                            attachment_universal_doc.source = "gmail"
                                            
                                            # Upsert en universal_documents
                                            attachment_doc_db = await upsert_universal_document(
                                                msg_db,
                                                attachment_universal_doc
                                            )
                                            await msg_db.flush()
                                            
                                            # Ingestar contenido del adjunto
                                            if attachment_text and len(attachment_text.strip()) > 0:
                                                await self.ingestion_service.ingest_from_universal_document(
                                                    universal_document_id=str(attachment_doc_db.id),
                                                    content=attachment_text,
                                                    parsed_structure=parsed_attachment,
                                                    mime_type=mime_type,
                                                    metadata={
                                                        **attachment_metadata,
                                                        'tenant_id': str(self.tenant_id),
                                                        'connector_id': str(self.connector_id),
                                                    },
                                                    db_session=msg_db,
                                                    connector_type='gmail'
                                                )
                                            
                                            logger.info(f"[GMAIL] ✅ Adjunto procesado: {filename} (ID: {attachment_doc_db.id})")
                                            
                                        except Exception as att_error:
                                            logger.error(
                                                f"[GMAIL] Error procesando adjunto {filename}: {att_error}",
                                                exc_info=True
                                            )
                                            # Aún así agregar el attachment sin contenido markdown
                                            attachments_processed.append(attachment)
                                            # Continuar con el siguiente adjunto
                                            continue
                                    
                                    # Actualizar email_data con los attachments procesados (que incluyen content_markdown)
                                    email_data['attachments'] = attachments_processed
                                
                                # Construir UniversalMessage (ahora con attachments que incluyen content_markdown)
                                universal_msg = build_universal_message_from_gmail(
                                    tenant_id=self.tenant_id,
                                    message_id=message_id,
                                    email_data=email_data,
                                    text=content or "",
                                    content_hash=content_hash,
                                )
                                
                                # Upsert en universal_messages
                                universal_msg_db = await upsert_universal_message(msg_db, universal_msg)
                                await msg_db.flush()  # Flush para obtener el ID
                                
                                # Verificar si necesita re-ingesta (comparar content_hash del payload)
                                needs_reingest = True
                                if existing_universal:
                                    existing_payload = existing_universal.payload or {}
                                    existing_hash = existing_payload.get('extra', {}).get('content_hash')
                                    if existing_hash == content_hash:
                                        needs_reingest = False
                                
                                # Ingestar contenido para embeddings (solo si hay contenido y necesita re-ingesta)
                                if content and len(content.strip()) > 0 and needs_reingest:
                                    await self.ingestion_service.ingest_from_universal_message(
                                        universal_message_id=str(universal_msg_db.id),
                                        content=content,
                                        parsed_structure=parsed.get('parsed_structure'),
                                        mime_type='message/rfc822',
                                        metadata={
                                            **normalized_metadata,
                                            'tenant_id': str(self.tenant_id),
                                            'connector_id': str(self.connector_id),
                                            'enriched': email_data
                                        },
                                        db_session=msg_db,
                                        connector_type='gmail'
                                    )
                                if attachments:
                                    logger.info(f"[GMAIL] Procesando {len(attachments)} adjuntos del mensaje {message_id}")
                                    from backend.src.universal.mappers import build_universal_document_from_drive
                                    from backend.src.universal.repository import upsert_universal_document
                                    from backend.src.parsers.universal_parser import UniversalParser
                                    from backend.src.connectors.providers.google.mime_helper import get_file_info_from_mime
                                    from pathlib import Path
                                    
                                    parser = UniversalParser()
                                    
                                    for att_idx, attachment in enumerate(attachments):
                                        if not isinstance(attachment, dict):
                                            continue
                                        
                                        attachment_id = attachment.get('attachment_id')
                                        filename = attachment.get('filename') or f'attachment_{att_idx}'
                                        mime_type = attachment.get('mime_type') or 'application/octet-stream'
                                        size = attachment.get('size', 0)
                                        
                                        if not attachment_id:
                                            logger.warning(f"[GMAIL] Adjunto {filename} sin attachment_id, saltando")
                                            continue
                                        
                                        try:
                                            # Descargar adjunto
                                            logger.debug(f"[GMAIL] Descargando adjunto {filename} (ID: {attachment_id})")
                                            attachment_content = await self.gmail_adapter.download_attachment(
                                                message_id,
                                                attachment_id
                                            )
                                            
                                            # Obtener información del archivo
                                            file_info = get_file_info_from_mime(mime_type)
                                            
                                            # Parsear contenido del adjunto
                                            parsed_attachment = await parser.parse_bytes(
                                                attachment_content,
                                                mime_type=mime_type
                                            )
                                            
                                            # Extraer texto
                                            paragraphs = parsed_attachment.get('paragraphs', [])
                                            attachment_text = '\n\n'.join([
                                                p.get('text', '') for p in paragraphs if p.get('text')
                                            ])
                                            
                                            # ⚡ Convertir contenido a markdown
                                            from backend.src.utils.text_cleaner import clean_and_convert_to_markdown
                                            attachment_markdown = ""
                                            if attachment_text:
                                                attachment_markdown = clean_and_convert_to_markdown(attachment_text)
                                            elif parsed_attachment.get('markdown'):
                                                # Si el parser ya generó markdown, usarlo
                                                attachment_markdown = parsed_attachment.get('markdown', '')
                                            
                                            # Actualizar el attachment en email_data con el contenido markdown
                                            # Esto permitirá que se incluya en el payload del mensaje
                                            attachment['content_markdown'] = attachment_markdown
                                            
                                            # Calcular hash
                                            attachment_hash = hashlib.sha256(attachment_content).hexdigest()
                                            
                                            # Obtener extensión del archivo
                                            file_extension = file_info.get('extension', '')
                                            if not file_extension and filename:
                                                # Intentar obtener extensión del nombre del archivo
                                                path = Path(filename)
                                                if path.suffix:
                                                    file_extension = path.suffix.lstrip('.')
                                            
                                            # Construir metadata para el adjunto
                                            attachment_metadata = {
                                                'source': 'gmail_attachment',
                                                'parent_message_id': message_id,
                                                'parent_message_subject': email_data.get('subject', ''),
                                                'attachment_filename': filename,
                                                'attachment_mime_type': mime_type,
                                                'attachment_size': size,
                                                'attachment_id': attachment_id,
                                                'tenant_id': str(self.tenant_id),
                                                'connector_id': str(self.connector_id),
                                            }
                                            
                                            # Construir file_data para el mapper
                                            attachment_file_data = {
                                                'title': filename,
                                                'file_type': file_info.get('file_type', 'file'),
                                                'origin_file_extension': file_extension,
                                                'mime_type': mime_type,
                                                'file_size': size,
                                                'created_time_iso': email_data.get('date_iso'),  # Usar fecha del email
                                                'modified_time_iso': email_data.get('date_iso'),
                                                'owners': [{
                                                    'email': email_data.get('from', ''),
                                                    'name': email_data.get('from', '')
                                                }],
                                            }
                                            
                                            # Construir normalized_metadata
                                            attachment_normalized_metadata = {
                                                'owners': attachment_file_data.get('owners', []),
                                                'timestamps': {
                                                    'created_at_iso': email_data.get('date_iso'),
                                                    'modified_at_iso': email_data.get('date_iso'),
                                                },
                                                'hierarchy': {
                                                    'folder_path': f"Gmail/{email_data.get('subject', 'Sin asunto')}",
                                                    'parents': []
                                                },
                                            }
                                            
                                            # Crear external_id único para el adjunto
                                            attachment_external_id = f"{message_id}_{attachment_id}"
                                            
                                            # Construir UniversalDocument para el adjunto
                                            # Usar build_universal_document_from_drive pero ajustar el source después
                                            attachment_universal_doc = build_universal_document_from_drive(
                                                tenant_id=self.tenant_id,
                                                file_id=attachment_external_id,
                                                file_data=attachment_file_data,
                                                normalized_metadata=attachment_normalized_metadata,
                                                text=attachment_text or "",
                                                parsed_structure=parsed_attachment,
                                            )
                                            # Ajustar source a 'gmail' en lugar de 'drive'
                                            attachment_universal_doc.source = "gmail"
                                            
                                            # Upsert en universal_documents
                                            attachment_doc_db = await upsert_universal_document(
                                                msg_db,
                                                attachment_universal_doc
                                            )
                                            await msg_db.flush()
                                            
                                            # Ingestar contenido del adjunto
                                            if attachment_text and len(attachment_text.strip()) > 0:
                                                await self.ingestion_service.ingest_from_universal_document(
                                                    universal_document_id=str(attachment_doc_db.id),
                                                    content=attachment_text,
                                                    parsed_structure=parsed_attachment,
                                                    mime_type=mime_type,
                                                    metadata={
                                                        **attachment_metadata,
                                                        'tenant_id': str(self.tenant_id),
                                                        'connector_id': str(self.connector_id),
                                                    },
                                                    db_session=msg_db,
                                                    connector_type='gmail'
                                                )
                                            
                                            logger.info(f"[GMAIL] ✅ Adjunto procesado: {filename} (ID: {attachment_doc_db.id})")
                                            
                                        except Exception as att_error:
                                            logger.error(
                                                f"[GMAIL] Error procesando adjunto {filename}: {att_error}",
                                                exc_info=True
                                            )
                                            # Continuar con el siguiente adjunto
                                            continue
                                
                                await msg_db.commit()
                                
                                if existing_universal:
                                    if needs_reingest:
                                        result['updated'] = 1
                                    else:
                                        result['skipped'] = 1
                                else:
                                    result['created'] = 1
                                
                            except Exception as db_error:
                                await msg_db.rollback()
                                raise db_error
                        
                        # ⚡ ACTUALIZAR PROGRESO EN TIEMPO REAL
                        async with processed_count_lock:
                            nonlocal processed_count_shared
                            if result.get('created') or result.get('updated') or result.get('skipped'):
                                processed_count_shared += 1
                                await tracker.update_progress(
                                    tenant_id_str,
                                    connector_id_str,
                                    total_documents=messages_found,
                                    processed_documents=processed_count_shared,
                                    step=SyncStep.PROCESSING_DOCUMENTS,
                                    current_message=f"✅ Procesados {processed_count_shared}/{messages_found} emails"
                                )
                        
                        return result
                        
                    except Exception as msg_error:
                        error_msg = f"Error procesando mensaje {message_id}: {str(msg_error)}"
                        logger.error(f"[GMAIL V1] {error_msg}", exc_info=True)
                        result['error'] = error_msg
                        return result
            
            # Procesar todos los mensajes en paralelo
            tasks = [
                process_single_message(message_id, idx)
                for idx, message_id in enumerate(message_ids, 1)
            ]
            
            logger.info(f"[GMAIL V1] 🚀 Iniciando procesamiento PARALELO de {messages_found} emails (máx {max_concurrent} simultáneos)")
            
            results = await asyncio.gather(*tasks, return_exceptions=True)
            
            # ✅ VERIFICAR CANCELACIÓN DESPUÉS DEL GATHER
            current_progress = await tracker.get_progress(tenant_id_str, connector_id_str)
            if current_progress and current_progress.cancelled:
                logger.info(f"[GMAIL V1] Sincronización cancelada por el usuario")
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
                    'documents_found': messages_found,
                    'documents_created': documents_created,
                    'documents_updated': documents_updated,
                    'documents_deleted': 0,
                    'metadata_extracted': 0,
                    'signals_extracted': 0
                }
            
            # Procesar resultados
            for idx, result in enumerate(results, 1):
                if isinstance(result, Exception):
                    error_msg = f"Error procesando mensaje {idx}: {str(result)}"
                    logger.error(f"[GMAIL V1] {error_msg}", exc_info=True)
                    errors.append({
                        'error': error_msg,
                        'document_id': message_ids[idx-1] if idx <= len(message_ids) else 'unknown',
                        'timestamp': datetime.now(timezone.utc).isoformat()
                    })
                elif result.get('error') == 'cancelled':
                    # ✅ Ignorar resultados de cancelación (no son errores reales)
                    continue
                elif result.get('error'):
                    errors.append({
                        'error': result['error'],
                        'document_id': message_ids[idx-1] if idx <= len(message_ids) else 'unknown',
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
                'messages_found': messages_found,
                'documents_created': documents_created,
                'documents_updated': documents_updated,
                'documents_skipped': documents_skipped,
                'mode': mode
            }
            
            await self.db.commit()
            
            logger.info(
                f"[GMAIL V1] Sync completado: {documents_created} creados, {documents_updated} actualizados, "
                f"{documents_skipped} saltados, {len(errors)} errores",
                extra={"connector_id": str(self.connector_id), "status": status}
            )
            
            # Finalizar progreso exitosamente (si el tracker existe y estaba inicializado)
            try:
                await tracker.finish_progress(
                    tenant_id_str,
                    connector_id_str,
                    status="completed"
                )
                await tracker.append_log(
                    tenant_id_str,
                    connector_id_str,
                    f"✅ Sync Gmail completado: {documents_created} creados, {documents_updated} actualizados, "
                    f"{documents_skipped} saltados"
                )
            except Exception as tracker_error:
                logger.warning(f"[GMAIL V1] Error actualizando ProgressTracker al finalizar: {tracker_error}", exc_info=True)
            
            return {
                'status': status,
                'messages_found': messages_found,
                'documents_created': documents_created,
                'documents_updated': documents_updated,
                'documents_skipped': documents_skipped,
                'errors_count': len(errors),
                'sync_log_id': str(sync_log.id)
            }
        
        except Exception as e:
            logger.error(f"[GMAIL V1] Error crítico en sync: {e}", exc_info=True)
            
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
                    status="failed"
                )
                await tracker.append_log(
                    tenant_id_str,
                    connector_id_str,
                    f"❌ Error en sincronización de Gmail: {str(e)}",
                    level="error"
                )
            except Exception as tracker_error:
                logger.warning(f"[GMAIL V1] Error actualizando ProgressTracker tras fallo: {tracker_error}", exc_info=True)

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
