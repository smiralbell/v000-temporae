"""Gmail-specific query endpoints.

Permite:
- Listar hilos (threads) de Gmail por conector.
- Consultar todos los mensajes de un hilo.
- Consultar mensajes con filtros (fecha, remitente, etiqueta, palabra clave).

Todos los datos se leen desde la tabla `documents` usando `document_metadata`
enriquecida por el conector de Gmail (thread_id, from_email, gmail_labels, etc.).
"""
from typing import List, Optional, Dict, Any
from datetime import datetime
import uuid as uuid_lib

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc

from backend.src.auth.jwt import get_current_user
from backend.src.database.connection import get_db
from backend.src.database.models import User, Connector, Document
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)

router = APIRouter()


async def _get_gmail_connector(
    db: AsyncSession,
    connector_id: uuid_lib.UUID,
    tenant_id: uuid_lib.UUID,
) -> Connector:
    """Obtiene y valida que el conector exista, pertenezca al tenant y sea Gmail."""
    result = await db.execute(
        select(Connector).where(
            Connector.id == connector_id,
            Connector.tenant_id == tenant_id,
        )
    )
    connector = result.scalar_one_or_none()
    if not connector:
        raise HTTPException(status_code=404, detail="Connector not found")
    if connector.type != "gmail":
        raise HTTPException(
            status_code=400,
            detail=f"Connector type must be 'gmail', got '{connector.type}'",
        )
    return connector


@router.get("/gmail/{connector_id}/threads")
async def list_gmail_threads(
    connector_id: str = Path(..., description="Gmail connector ID"),
    limit: int = Query(100, ge=1, le=500, description="Número máximo de hilos a devolver"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Lista hilos (threads) para un conector Gmail, con conteo y última fecha."""
    try:
        connector_uuid = uuid_lib.UUID(connector_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid connector ID format")

    await _get_gmail_connector(db, connector_uuid, current_user.tenant_id)

    # Obtener documentos Gmail para este conector (limit razonable)
    result = await db.execute(
        select(Document)
        .where(
            Document.tenant_id == current_user.tenant_id,
            Document.connector_id == connector_uuid,
            Document.connector_type == "gmail",
        )
        .order_by(desc(Document.created_at))
    )
    docs: List[Document] = result.scalars().all()

    threads: Dict[str, Dict[str, Any]] = {}
    for doc in docs:
        meta = doc.document_metadata or {}
        thread_id = meta.get("thread_id") or meta.get("gmail_thread_id")
        if not thread_id:
            continue
        sent_at = meta.get("sent_at_iso") or meta.get("timestamps", {}).get("created_at_iso")
        try:
            sent_dt = datetime.fromisoformat(sent_at) if sent_at else None
        except Exception:
            sent_dt = None

        thr = threads.get(thread_id)
        if not thr:
            threads[thread_id] = {
                "thread_id": thread_id,
                "messages_count": 1,
                "last_sent_at": sent_at,
                "last_subject": doc.title or meta.get("subject") or "",
            }
        else:
            thr["messages_count"] += 1
            # Actualizar última fecha si corresponde
            if sent_dt and thr.get("last_sent_at"):
                try:
                    current_last = datetime.fromisoformat(thr["last_sent_at"])
                    if sent_dt > current_last:
                        thr["last_sent_at"] = sent_at
                        thr["last_subject"] = doc.title or meta.get("subject") or ""
                except Exception:
                    pass

    # Ordenar hilos por última fecha descendente y aplicar límite
    thread_list = list(threads.values())
    thread_list.sort(key=lambda t: t.get("last_sent_at") or "", reverse=True)
    thread_list = thread_list[:limit]

    return {
        "connector_id": connector_id,
        "threads": thread_list,
        "total": len(thread_list),
    }


@router.get("/gmail/{connector_id}/thread/{thread_id}")
async def get_thread_messages(
    connector_id: str = Path(..., description="Gmail connector ID"),
    thread_id: str = Path(..., description="threadId de Gmail"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Devuelve todos los mensajes de un hilo, ordenados por fecha."""
    try:
        connector_uuid = uuid_lib.UUID(connector_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid connector ID format")

    await _get_gmail_connector(db, connector_uuid, current_user.tenant_id)

    result = await db.execute(
        select(Document)
        .where(
            Document.tenant_id == current_user.tenant_id,
            Document.connector_id == connector_uuid,
            Document.connector_type == "gmail",
        )
    )
    docs: List[Document] = result.scalars().all()

    # Filtrar por thread_id desde metadata
    messages = []
    for doc in docs:
        meta = doc.document_metadata or {}
        doc_thread_id = meta.get("thread_id") or meta.get("gmail_thread_id")
        if doc_thread_id != thread_id:
            continue
        sent_at = meta.get("sent_at_iso") or meta.get("timestamps", {}).get("created_at_iso")
        messages.append(
            {
                "id": str(doc.id),
                "thread_id": doc_thread_id,
                "subject": doc.title or meta.get("subject") or "",
                "from_email": meta.get("from_email"),
                "to_emails": meta.get("to_emails", []),
                "cc_emails": meta.get("cc_emails", []),
                "bcc_emails": meta.get("bcc_emails", []),
                "participants_emails": meta.get("participants_emails", []),
                "sent_at_iso": sent_at,
                "labels": meta.get("gmail_labels", []),
                "origin": meta.get("origin"),
                "snippet": meta.get("snippet"),
            }
        )

    # Ordenar por fecha
    def _parse_dt(v: Optional[str]):
        if not v:
            return datetime.min
        try:
            return datetime.fromisoformat(v)
        except Exception:
            return datetime.min

    messages.sort(key=lambda m: _parse_dt(m.get("sent_at_iso")))

    return {
        "connector_id": connector_id,
        "thread_id": thread_id,
        "messages": messages,
        "total": len(messages),
    }


@router.get("/gmail/{connector_id}/messages")
async def list_messages_with_filters(
    connector_id: str = Path(..., description="Gmail connector ID"),
    from_email: Optional[str] = Query(None, description="Filtrar por remitente (contains, case-insensitive)"),
    label: Optional[str] = Query(None, description="Filtrar por etiqueta Gmail (INBOX, SENT, IMPORTANT, etc.)"),
    date_from: Optional[str] = Query(None, description="Fecha mínima ISO (sent_at_iso)"),
    date_to: Optional[str] = Query(None, description="Fecha máxima ISO (sent_at_iso)"),
    q: Optional[str] = Query(None, description="Palabra clave en subject/snippet"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Lista mensajes de Gmail para un conector con filtros básicos."""
    try:
        connector_uuid = uuid_lib.UUID(connector_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid connector ID format")

    await _get_gmail_connector(db, connector_uuid, current_user.tenant_id)

    result = await db.execute(
        select(Document)
        .where(
            Document.tenant_id == current_user.tenant_id,
            Document.connector_id == connector_uuid,
            Document.connector_type == "gmail",
        )
        .order_by(desc(Document.created_at))
    )
    docs: List[Document] = result.scalars().all()

    filtered = []
    # Parse fechas si se proporcionan
    dt_from = None
    dt_to = None
    try:
        if date_from:
            dt_from = datetime.fromisoformat(date_from)
        if date_to:
            dt_to = datetime.fromisoformat(date_to)
    except Exception:
        raise HTTPException(status_code=400, detail="date_from/date_to must be ISO 8601 strings")

    for doc in docs:
        meta = doc.document_metadata or {}

        # Filtros en memoria usando metadata enriquecida
        # from_email
        if from_email:
            fe = (meta.get("from_email") or "").lower()
            if from_email.lower() not in fe:
                continue

        # label
        if label:
            labels = [l.lower() for l in meta.get("gmail_labels", [])]
            if label.lower() not in labels:
                continue

        # fecha
        sent_at = meta.get("sent_at_iso") or meta.get("timestamps", {}).get("created_at_iso")
        try:
            sent_dt = datetime.fromisoformat(sent_at) if sent_at else None
        except Exception:
            sent_dt = None

        if dt_from and sent_dt and sent_dt < dt_from:
            continue
        if dt_to and sent_dt and sent_dt > dt_to:
            continue

        # palabra clave q en subject/snippet
        if q:
            subject = (doc.title or meta.get("subject") or "").lower()
            snippet = (meta.get("snippet") or "").lower()
            if q.lower() not in subject and q.lower() not in snippet:
                continue

        filtered.append(
            {
                "id": str(doc.id),
                "thread_id": meta.get("thread_id"),
                "subject": doc.title or meta.get("subject") or "",
                "from_email": meta.get("from_email"),
                "to_emails": meta.get("to_emails", []),
                "cc_emails": meta.get("cc_emails", []),
                "bcc_emails": meta.get("bcc_emails", []),
                "participants_emails": meta.get("participants_emails", []),
                "sent_at_iso": sent_at,
                "labels": meta.get("gmail_labels", []),
                "origin": meta.get("origin"),
                "snippet": meta.get("snippet"),
            }
        )

    total = len(filtered)
    items = filtered[offset : offset + limit]

    return {
        "connector_id": connector_id,
        "total": total,
        "limit": limit,
        "offset": offset,
        "messages": items,
    }

