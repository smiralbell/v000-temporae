"""Mappers from connector-specific data to universal OBJECT models.

Estos helpers convierten los datos enriquecidos de los conectores
(Google Drive v2, Gmail, Calendar, Notion) a los modelos
UniversalDocument / UniversalMessage / UniversalEvent / UniversalRecord.

En esta primera fase solo usamos los tipos que ya tenemos operativos:
- Google Drive, Notion  -> UniversalDocument
- Gmail                 -> UniversalMessage
- Google Calendar       -> UniversalEvent
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional
from datetime import datetime
from uuid import UUID

from backend.src.universal.models import (
    UniversalDocument,
    UniversalDocumentLocation,
    UniversalDocumentOwnership,
    UniversalMessage,
    UniversalMessageChannel,
    UniversalMessageConversation,
    UniversalMessageAttachment,
    UniversalEvent,
    UniversalEventParticipant,
)


def _parse_iso_dt(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Google Drive / Notion -> UniversalDocument
# ---------------------------------------------------------------------------


def build_universal_document_from_drive(
    *,
    tenant_id: UUID,
    file_id: str,
    file_data: Dict[str, Any],
    normalized_metadata: Dict[str, Any],
    text: str,
    parsed_structure: Optional[Dict[str, Any]] = None,
) -> UniversalDocument:
    """Construir UniversalDocument a partir de metadata de Google Drive.

    Se llama desde google_drive_connector_v2 cuando ya tenemos metadata
    enriquecida y el contenido extraído.
    """
    owners = normalized_metadata.get("owners", []) or []
    owner_email: Optional[str] = None
    if owners and isinstance(owners, list):
        first = owners[0]
        if isinstance(first, dict):
            owner_email = first.get("email") or first.get("emailAddress")

    shared_with = []
    shared_users = normalized_metadata.get("shared_users") or []
    for u in shared_users:
        if isinstance(u, dict) and u.get("email"):
            shared_with.append(u["email"])

    # Extraer location_path y location_folder de la jerarquía
    location_path = normalized_metadata.get("hierarchy", {}).get("folder_path") or file_data.get("folder_path") or ""
    location_folder = file_data.get("folder_name") or ""
    
    # Si no hay folder_name pero hay folder_path, extraer el nombre de la carpeta del path
    if not location_folder and location_path:
        # El folder_path puede ser algo como "/Carpeta1/Carpeta2" o "Carpeta1/Carpeta2"
        path_parts = location_path.strip("/").split("/")
        if path_parts:
            location_folder = path_parts[-1]  # Última carpeta en el path
    
    # Extraer page_count del parsed_structure si está disponible
    page_count = 0
    if parsed_structure:
        # Intentar obtener de metadata.total_pages
        metadata = parsed_structure.get("metadata", {})
        if isinstance(metadata, dict):
            page_count = metadata.get("total_pages", 0)
        # Si no está en metadata, intentar contar páginas en paragraphs
        if page_count == 0:
            paragraphs = parsed_structure.get("paragraphs", [])
            if paragraphs:
                # Contar páginas únicas si tienen campo page
                pages_set = set()
                for para in paragraphs:
                    if isinstance(para, dict):
                        page_num = para.get("page")
                        if page_num is not None:
                            pages_set.add(page_num)
                if pages_set:
                    page_count = len(pages_set)
    
    # Si no se encontró en parsed_structure, intentar desde file_data
    if page_count == 0:
        page_count = file_data.get("page_count", 0)
        # También verificar en extraction_result si está disponible
        if page_count == 0 and "extraction_result" in file_data:
            extraction_result = file_data.get("extraction_result", {})
            page_count = extraction_result.get("pages", 0)
    
    # Calcular word_count del texto
    word_count = 0
    if text:
        # Contar palabras (separadas por espacios)
        words = text.split()
        word_count = len(words)
    else:
        # Si no hay texto, intentar obtener de file_data
        word_count = file_data.get("word_count", 0)
    
    # Detectar idioma del texto
    language = normalized_metadata.get("language")
    if not language and text:
        # Detección simple de idioma basada en caracteres comunes
        # Esto es una heurística básica, se puede mejorar con langdetect si se agrega
        text_lower = text.lower()
        # Contar palabras comunes en español e inglés
        spanish_words = ["el", "la", "de", "que", "y", "a", "en", "un", "es", "se", "no", "te", "lo", "le", "da", "su", "por", "son", "con", "para"]
        english_words = ["the", "be", "to", "of", "and", "a", "in", "that", "have", "i", "it", "for", "not", "on", "with", "he", "as", "you", "do", "at"]
        
        spanish_count = sum(1 for word in spanish_words if word in text_lower)
        english_count = sum(1 for word in english_words if word in text_lower)
        
        # Si hay más palabras en español, asumir español
        if spanish_count > english_count and spanish_count > 2:
            language = "es"
        elif english_count > spanish_count and english_count > 2:
            language = "en"
        # Si no hay suficiente evidencia, dejar None
    
    # Extraer timestamps correctamente
    created_at_iso = normalized_metadata.get("timestamps", {}).get("created_at_iso")
    if not created_at_iso:
        created_at_iso = file_data.get("created_time_iso")
    modified_at_iso = normalized_metadata.get("timestamps", {}).get("modified_at_iso")
    if not modified_at_iso:
        modified_at_iso = file_data.get("modified_time_iso")

    return UniversalDocument(
        external_id=file_id,
        source="drive",
        title=file_data.get("title") or normalized_metadata.get("title"),
        filename=file_data.get("title"),
        extension=file_data.get("origin_file_extension") or file_data.get("extension"),
        content_type=file_data.get("file_type") or "document",
        text=text or "",
        page_count=page_count,
        word_count=word_count,
        language=language,
        location=UniversalDocumentLocation(path=location_path, folder=location_folder),
        ownership=UniversalDocumentOwnership(
            owner=owner_email,
            created_at=_parse_iso_dt(created_at_iso),
            updated_at=_parse_iso_dt(modified_at_iso),
            shared_with=shared_with,
            permissions=None,
        ),
        tenant_id=tenant_id,
        status_general="active",
        extra={
            "raw_metadata": normalized_metadata,
        },
    )


def build_universal_document_from_notion(
    *,
    tenant_id: UUID,
    page_id: str,
    raw_content: Dict[str, Any],
    normalized_metadata: Dict[str, Any],
    text: str,
) -> UniversalDocument:
    """Construir UniversalDocument a partir de una página de Notion.
    
    ⚡ Mejorado para rellenar todos los campos correctamente, similar a Google Drive.
    """
    title = raw_content.get("title") or normalized_metadata.get("title") or "Untitled"

    # ⚡ Extraer owner email (mejorado con múltiples fuentes)
    owner_email = None
    created_by = raw_content.get("created_by") or {}
    if isinstance(created_by, dict):
        # Intentar desde created_by directamente
        owner_email = created_by.get("email")
        # Si no hay email, intentar desde person
        if not owner_email and created_by.get("person"):
            owner_email = created_by.get("person", {}).get("email")
    
    # También intentar desde enhanced_metadata
    enhanced_metadata = raw_content.get("enhanced_metadata", {})
    if not owner_email and enhanced_metadata:
        created_by_user = enhanced_metadata.get("created_by_user", {})
        if isinstance(created_by_user, dict):
            owner_email = created_by_user.get("email")
            # También intentar desde person
            if not owner_email and created_by_user.get("person"):
                owner_email = created_by_user.get("person", {}).get("email")
    
    # ⚡ Extraer location_path y location_folder de la jerarquía COMPLETA
    location_path = None
    location_folder = None
    
    # Intentar desde enhanced_metadata primero (más completo)
    if enhanced_metadata:
        # Verificar si hay jerarquía completa con path
        hierarchy = enhanced_metadata.get("hierarchy", {})
        if hierarchy:
            # Si hay un path completo construido (desde get_page_hierarchy)
            if "path" in hierarchy:
                # El path puede ser algo como "Workspace > Folder > Page"
                path_str = hierarchy.get("path", "")
                if path_str:
                    # Convertir a formato de path con slashes
                    location_path = "/" + path_str.replace(" > ", "/")
            else:
                # Construir desde parents si están disponibles
                parents = hierarchy.get("parents", [])
                if parents:
                    # Construir path desde la lista de parents
                    path_parts = []
                    for parent in parents:
                        parent_title = parent.get("title", "Untitled")
                        path_parts.append(parent_title)
                    if path_parts:
                        location_path = "/" + "/".join(path_parts)
                else:
                    # Fallback: usar parent_type y parent_id
                    parent_type = hierarchy.get("parent_type")
                    parent_id = hierarchy.get("parent_id")
                    if parent_type and parent_id:
                        if parent_type == "database_id":
                            location_path = "/Database"
                        elif parent_type == "page_id":
                            location_path = "/Page"
                        elif parent_type == "workspace":
                            location_path = "/Workspace"
    
    # Si aún no hay location_path, intentar desde normalized_metadata
    if not location_path:
        hierarchy_meta = normalized_metadata.get("hierarchy", {})
        if hierarchy_meta:
            parent_type = hierarchy_meta.get("parent_type")
            if parent_type:
                if parent_type == "database_id":
                    location_path = "/Database"
                elif parent_type == "page_id":
                    location_path = "/Page"
                elif parent_type == "workspace":
                    location_path = "/Workspace"
    
    # Extraer location_folder del path si está disponible
    if location_path:
        # El path puede ser algo como "/Workspace/Folder/Page" o "/Database"
        path_parts = location_path.strip("/").split("/")
        if path_parts:
            # Usar la última parte como folder (o la primera si es simple)
            location_folder = path_parts[-1] if len(path_parts) > 0 else None
    
    # ⚡ Calcular page_count: Para Notion, estimar basado en bloques o longitud
    # Notion no tiene "páginas" físicas, pero podemos estimar basado en bloques o longitud
    page_count = 0
    blocks_count = raw_content.get("blocks_count", 0)
    if blocks_count > 0:
        # Estimar: ~20-30 bloques por "página" conceptual
        page_count = max(1, blocks_count // 25)
    else:
        # Fallback: estimar basado en longitud del texto (~500 palabras por página)
        if text:
            words = text.split()
            word_count_est = len(words)
            page_count = max(1, word_count_est // 500)
    
    # ⚡ Calcular word_count del texto
    word_count = 0
    if text:
        words = text.split()
        word_count = len(words)
    else:
        word_count = 0
    
    # ⚡ Detectar idioma del texto (similar a Drive)
    language = normalized_metadata.get("language")
    if not language and text:
        # Detección simple de idioma basada en palabras comunes
        text_lower = text.lower()
        spanish_words = ["el", "la", "de", "que", "y", "a", "en", "un", "es", "se", "no", "te", "lo", "le", "da", "su", "por", "son", "con", "para"]
        english_words = ["the", "be", "to", "of", "and", "a", "in", "that", "have", "i", "it", "for", "not", "on", "with", "he", "as", "you", "do", "at"]
        
        spanish_count = sum(1 for word in spanish_words if word in text_lower)
        english_count = sum(1 for word in english_words if word in text_lower)
        
        if spanish_count > english_count and spanish_count > 2:
            language = "es"
        elif english_count > spanish_count and english_count > 2:
            language = "en"
    
    # ⚡ Extraer timestamps correctamente (similar a Drive)
    created_at_iso = None
    updated_at_iso = None
    
    # Intentar desde normalized_metadata primero
    timestamps = normalized_metadata.get("timestamps", {})
    if timestamps:
        created_at_iso = timestamps.get("created_at_iso") or timestamps.get("created_at")
        updated_at_iso = timestamps.get("last_edited_at_iso") or timestamps.get("last_edited_at")
    
    # Fallback a raw_content
    if not created_at_iso:
        created_at_iso = raw_content.get("created_time")
    if not updated_at_iso:
        updated_at_iso = raw_content.get("last_edited_time")
    
    # También intentar desde enhanced_metadata
    if not created_at_iso or not updated_at_iso:
        enhanced_metadata = raw_content.get("enhanced_metadata", {})
        enhanced_timestamps = enhanced_metadata.get("timestamps", {})
        if enhanced_timestamps:
            if not created_at_iso:
                created_at_iso = enhanced_timestamps.get("created_at_iso") or enhanced_timestamps.get("created_at")
            if not updated_at_iso:
                updated_at_iso = enhanced_timestamps.get("last_edited_at_iso") or enhanced_timestamps.get("last_edited_at")

    # ⚡ Determinar extension basado en el tipo de contenido
    extension = None
    document_type = enhanced_metadata.get("document_type") if enhanced_metadata else None
    if document_type == "database" or document_type == "database_page":
        extension = ".notion-db"
    else:
        extension = ".notion"
    
    return UniversalDocument(
        external_id=page_id,
        source="notion",
        title=title,
        filename=title,
        extension=extension,  # ⚡ Extension basada en tipo de contenido
        content_type="page",
        text=text or "",
        page_count=page_count,
        word_count=word_count,
        language=language,
        location=UniversalDocumentLocation(path=location_path, folder=location_folder),
        ownership=UniversalDocumentOwnership(
            owner=owner_email,  # ⚡ Owner mejorado con múltiples fuentes
            created_at=_parse_iso_dt(created_at_iso),
            updated_at=_parse_iso_dt(updated_at_iso),
            shared_with=[],
            permissions=None,
        ),
        tenant_id=tenant_id,
        status_general="active",
        extra={
            "raw_metadata": normalized_metadata,
            "url": raw_content.get("url"),
            "blocks_count": blocks_count,
            "enhanced_metadata": raw_content.get("enhanced_metadata"),
            "document_type": document_type,
        },
    )


# ---------------------------------------------------------------------------
# Gmail -> UniversalMessage
# ---------------------------------------------------------------------------


def build_universal_message_from_gmail(
    *,
    tenant_id: UUID,
    message_id: str,
    email_data: Dict[str, Any],
    text: str,
    content_hash: Optional[str] = None,
) -> UniversalMessage:
    """Construir UniversalMessage a partir de un email de Gmail.

    Usa los campos ya normalizados en gmail_adapter/gmail_parser.
    """
    # Extraer listas de destinatarios
    to_list = [e.strip() for e in (email_data.get("to") or "").split(",") if e.strip()]
    cc_list = [e.strip() for e in (email_data.get("cc") or "").split(",") if e.strip()]
    bcc_list = [e.strip() for e in (email_data.get("bcc") or "").split(",") if e.strip()]

    # Construir lista de participantes (from, to, cc, bcc, reply_to)
    participants = set()
    sender = email_data.get("from", "")
    if sender:
        participants.add(sender)
    participants.update(to_list)
    participants.update(cc_list)
    participants.update(bcc_list)
    if email_data.get("reply_to"):
        participants.add(email_data.get("reply_to"))

    # Extraer timestamp correctamente
    timestamp = _parse_iso_dt(email_data.get("date_iso"))
    
    # Determinar tipo de canal basado en número de destinatarios
    # Si hay múltiples destinatarios o está en un thread, es un grupo
    channel_type = "dm"  # Por defecto
    if len(participants) > 2:
        channel_type = "group"
    elif email_data.get("thread_id"):
        channel_type = "group"  # Los threads suelen ser conversaciones grupales
    
    # Construir información del canal
    channel = UniversalMessageChannel(
        type=channel_type,
        id=email_data.get("thread_id"),  # Usar thread_id como ID del canal
        name=email_data.get("subject", ""),  # Usar subject como nombre del canal
        is_private=True,  # Los emails son privados por defecto
        participants=list(participants),
    )

    # Construir información de conversación/thread
    thread_id = email_data.get("thread_id")
    conversation = UniversalMessageConversation(
        thread_id=thread_id,
        is_thread_reply=bool(email_data.get("in_reply_to")),
        parent_message_id=email_data.get("in_reply_to"),
    )

    # Procesar adjuntos
    attachments: List[UniversalMessageAttachment] = []
    for att in email_data.get("attachments", []) or []:
        if not isinstance(att, dict):
            continue
        attachments.append(
            UniversalMessageAttachment(
                name=att.get("filename") or att.get("name"),
                type=att.get("mimeType") or att.get("mime_type") or att.get("type"),
                size=att.get("size"),
                external_url=att.get("attachment_id"),  # Usar attachment_id como URL externa
                content_markdown=att.get("content_markdown"),  # ⚡ Contenido extraído en markdown
            )
        )

    # ⚡ Determinar dirección del mensaje (sent/received) basado en labels
    labels = email_data.get("labels", []) or []
    message_direction = "unknown"  # Por defecto
    if isinstance(labels, list):
        labels_lower = [label.lower() if isinstance(label, str) else str(label).lower() for label in labels]
        if "sent" in labels_lower:
            message_direction = "sent"  # Mensaje enviado
        elif "inbox" in labels_lower:
            message_direction = "received"  # Mensaje recibido
        # También verificar si el sender es el mismo que el usuario (para detectar enviados)
        # Esto se puede mejorar comparando con el email del usuario autenticado

    return UniversalMessage(
        external_id=message_id,
        source="gmail",
        timestamp=timestamp,
        sender=sender,
        text=text or "",
        recipients=to_list,
        cc=cc_list,
        bcc=bcc_list,
        subject=email_data.get("subject"),
        channel=channel,
        conversation=conversation,
        mentions=[],
        reactions=[],
        attachments=attachments,
        tenant_id=tenant_id,
        status_general="active",
        extra={
            "labels": labels,
            "snippet": email_data.get("snippet"),
            "message_id_header": email_data.get("message_id"),
            "in_reply_to": email_data.get("in_reply_to"),
            "references": email_data.get("references"),
            "content_hash": content_hash,  # Para detectar cambios en syncs futuros
            "reply_to": email_data.get("reply_to"),
            "attachments_count": len(attachments),
            "direction": message_direction,  # ⚡ "sent" o "received" o "unknown"
            "is_sent": message_direction == "sent",  # ⚡ Boolean para fácil filtrado
            "is_received": message_direction == "received",  # ⚡ Boolean para fácil filtrado
        },
    )


# ---------------------------------------------------------------------------
# Google Calendar -> UniversalEvent
# ---------------------------------------------------------------------------


def build_universal_event_from_google_calendar(
    *,
    tenant_id: UUID,
    event_id: str,
    event_data: Dict[str, Any],
    text: str,
) -> UniversalEvent:
    """Construir UniversalEvent desde datos del conector de Google Calendar."""
    start_at = _parse_iso_dt(event_data.get("start_datetime_iso"))
    end_at = _parse_iso_dt(event_data.get("end_datetime_iso"))

    participants: List[UniversalEventParticipant] = []
    organizer = event_data.get("organizer", {}) or {}
    if organizer.get("email"):
        participants.append(
            UniversalEventParticipant(
                email=organizer["email"],
                role="organizer",
                response=None,
            )
        )
    for a in event_data.get("attendees", []) or []:
        if not isinstance(a, dict) or not a.get("email"):
            continue
        participants.append(
            UniversalEventParticipant(
                email=a["email"],
                role=a.get("role"),
                response=a.get("responseStatus"),
            )
        )

    return UniversalEvent(
        external_id=event_id,
        source="google_calendar",
        title=event_data.get("summary"),
        description=text or event_data.get("description"),
        start_at=start_at or datetime.utcnow(),
        end_at=end_at or start_at or datetime.utcnow(),
        all_day=bool(event_data.get("all_day")),
        participants=participants,
        location=event_data.get("location"),
        meeting_url=event_data.get("hangoutLink"),
        recurrence=(event_data.get("recurrence") or [None])[0],
        timestamps={
            "created_at": _parse_iso_dt(event_data.get("created")),
            "updated_at": _parse_iso_dt(event_data.get("updated")),
            "cancelled_at": None,
        },
        related_records=[],
        related_documents=[],
        related_messages=[],
        calendar=event_data.get("calendar_id"),
        color=event_data.get("colorId"),
        tenant_id=tenant_id,
        status_general=event_data.get("status"),
        extra={
            "raw": event_data,
        },
    )
