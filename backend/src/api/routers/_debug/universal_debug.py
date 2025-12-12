"""Debug / inspection endpoints for universal OBJECT tables.

⚠️ DEBUG ONLY - Only loaded in development environment.

Estos endpoints son solo para uso interno / debugging y permiten
inspeccionar rápidamente el contenido de las tablas
universal_documents / universal_messages / universal_events.

No exponen información sensible más allá de lo que ya está en
`documents` y respetan el tenant actual del usuario.
"""
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc

from backend.src.auth.jwt import get_current_user
from backend.src.database.connection import get_db
from backend.src.database.models import (
    User,
    UniversalDocument,
    UniversalMessage,
    UniversalEvent,
)

router = APIRouter()


@router.get("/universal/documents", summary="Listar documentos universales del tenant actual")
async def list_universal_documents(
    *,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    source: Optional[str] = Query(None, description="Filtrar por origen (drive, notion, uploaded, ...)")
):
    tenant_id: UUID = current_user.tenant_id

    stmt = select(UniversalDocument).where(UniversalDocument.tenant_id == tenant_id)
    if source:
        stmt = stmt.where(UniversalDocument.source == source)
    stmt = stmt.order_by(desc(UniversalDocument.created_at)).limit(limit).offset(offset)

    result = await db.execute(stmt)
    rows: List[UniversalDocument] = result.scalars().all()

    return {
        "items": [
            {
                "id": str(row.id),
                "external_id": row.external_id,
                "source": row.source,
                "title": row.title,
                "owner": row.owner,
                "created_at_source": row.created_at_source,
                "updated_at_source": row.updated_at_source,
                "status_general": row.status_general,
            }
            for row in rows
        ],
        "count": len(rows),
    }


@router.get("/universal/messages", summary="Listar mensajes universales del tenant actual")
async def list_universal_messages(
    *,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    source: Optional[str] = Query(None, description="Filtrar por origen (gmail, slack, ...)")
):
    tenant_id: UUID = current_user.tenant_id

    stmt = select(UniversalMessage).where(UniversalMessage.tenant_id == tenant_id)
    if source:
        stmt = stmt.where(UniversalMessage.source == source)
    stmt = stmt.order_by(desc(UniversalMessage.timestamp)).limit(limit).offset(offset)

    result = await db.execute(stmt)
    rows: List[UniversalMessage] = result.scalars().all()

    return {
        "items": [
            {
                "id": str(row.id),
                "external_id": row.external_id,
                "source": row.source,
                "sender": row.sender,
                "subject": row.subject,
                "timestamp": row.timestamp,
                "thread_id": row.thread_id,
                "status_general": row.status_general,
            }
            for row in rows
        ],
        "count": len(rows),
    }


@router.get("/universal/events", summary="Listar eventos universales del tenant actual")
async def list_universal_events(
    *,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    source: Optional[str] = Query(None, description="Filtrar por origen (google_calendar, outlook, ...)")
):
    tenant_id: UUID = current_user.tenant_id

    stmt = select(UniversalEvent).where(UniversalEvent.tenant_id == tenant_id)
    if source:
        stmt = stmt.where(UniversalEvent.source == source)
    stmt = stmt.order_by(desc(UniversalEvent.start_at)).limit(limit).offset(offset)

    result = await db.execute(stmt)
    rows: List[UniversalEvent] = result.scalars().all()

    return {
        "items": [
            {
                "id": str(row.id),
                "external_id": row.external_id,
                "source": row.source,
                "title": row.title,
                "start_at": row.start_at,
                "end_at": row.end_at,
                "calendar": row.calendar,
                "status_general": row.status_general,
            }
            for row in rows
        ],
        "count": len(rows),
    }
