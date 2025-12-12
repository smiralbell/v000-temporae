"""Repository helpers for universal OBJECT tables.

Esta capa proporciona operaciones de guardado/upsert para las
nuevas tablas universal_documents / universal_messages /
universal_records / universal_events.

Se diseña para ser usada en modo "shadow write" desde los
conectores (Drive, Gmail, Calendar, Notion) sin romper el
modelo actual de Document/Chunk/Qdrant.
"""
from __future__ import annotations

from typing import Optional, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.src.database.models import (
    UniversalDocument as UniversalDocumentDB,
    UniversalMessage as UniversalMessageDB,
    UniversalRecord as UniversalRecordDB,
    UniversalEvent as UniversalEventDB,
)
from backend.src.universal.models import (
    UniversalDocument as UniversalDocumentModel,
    UniversalMessage as UniversalMessageModel,
    UniversalRecord as UniversalRecordModel,
    UniversalEvent as UniversalEventModel,
)


async def _upsert_universal_document(
    session: AsyncSession,
    model: UniversalDocumentModel,
) -> UniversalDocumentDB:
    """Upsert para UniversalDocument.

    Clave lógica: (tenant_id, external_id, source).
    """
    stmt = select(UniversalDocumentDB).where(
        UniversalDocumentDB.tenant_id == model.tenant_id,
        UniversalDocumentDB.external_id == model.external_id,
        UniversalDocumentDB.source == model.source,
    )
    result = await session.execute(stmt)
    existing: Optional[UniversalDocumentDB] = result.scalar_one_or_none()

    # Usamos mode="json" para que todos los tipos (datetime, etc.)
    # se conviertan a tipos serializables por JSON antes de guardar en JSONB.
    payload = model.model_dump(mode="json")

    if existing:
        existing.title = model.title
        existing.filename = model.filename
        existing.extension = model.extension
        existing.content_type = model.content_type
        existing.owner = model.ownership.owner
        existing.created_at_source = model.ownership.created_at
        existing.updated_at_source = model.ownership.updated_at
        existing.language = model.language
        existing.page_count = model.page_count
        existing.word_count = model.word_count
        existing.location_path = model.location.path
        existing.location_folder = model.location.folder
        existing.status_general = model.status_general
        existing.payload = payload
        return existing

    new_row = UniversalDocumentDB(
        tenant_id=model.tenant_id,
        external_id=model.external_id,
        source=model.source,
        status_general=model.status_general,
        title=model.title,
        filename=model.filename,
        extension=model.extension,
        content_type=model.content_type,
        owner=model.ownership.owner,
        created_at_source=model.ownership.created_at,
        updated_at_source=model.ownership.updated_at,
        language=model.language,
        page_count=model.page_count,
        word_count=model.word_count,
        location_path=model.location.path,
        location_folder=model.location.folder,
        payload=payload,
    )
    session.add(new_row)
    return new_row


async def _upsert_universal_message(
    session: AsyncSession,
    model: UniversalMessageModel,
) -> UniversalMessageDB:
    """Upsert para UniversalMessage.

    Clave lógica: (tenant_id, external_id, source).
    """
    stmt = select(UniversalMessageDB).where(
        UniversalMessageDB.tenant_id == model.tenant_id,
        UniversalMessageDB.external_id == model.external_id,
        UniversalMessageDB.source == model.source,
    )
    result = await session.execute(stmt)
    existing: Optional[UniversalMessageDB] = result.scalar_one_or_none()

    payload = model.model_dump(mode="json")

    if existing:
        existing.timestamp = model.timestamp
        existing.sender = model.sender
        existing.subject = model.subject
        existing.thread_id = model.conversation.thread_id
        existing.channel_type = model.channel.type
        existing.channel_id = model.channel.id
        existing.channel_name = model.channel.name
        existing.status_general = model.status_general
        existing.payload = payload
        return existing

    new_row = UniversalMessageDB(
        tenant_id=model.tenant_id,
        external_id=model.external_id,
        source=model.source,
        status_general=model.status_general,
        timestamp=model.timestamp,
        sender=model.sender,
        subject=model.subject,
        thread_id=model.conversation.thread_id,
        channel_type=model.channel.type,
        channel_id=model.channel.id,
        channel_name=model.channel.name,
        payload=payload,
    )
    session.add(new_row)
    return new_row


async def _upsert_universal_record(
    session: AsyncSession,
    model: UniversalRecordModel,
) -> UniversalRecordDB:
    """Upsert para UniversalRecord.

    Clave lógica: (tenant_id, external_id, source).
    """
    stmt = select(UniversalRecordDB).where(
        UniversalRecordDB.tenant_id == model.tenant_id,
        UniversalRecordDB.external_id == model.external_id,
        UniversalRecordDB.source == model.source,
    )
    result = await session.execute(stmt)
    existing: Optional[UniversalRecordDB] = result.scalar_one_or_none()

    payload = model.model_dump(mode="json")

    if existing:
        existing.entity = model.entity
        existing.title = model.title
        existing.status = model.status
        existing.stage = model.stage
        existing.priority = model.priority
        existing.owner = model.owner
        existing.amount = model.properties.amount
        existing.customer = model.properties.customer
        existing.project = model.properties.project
        existing.created_at_source = model.timestamps.created_at
        existing.updated_at_source = model.timestamps.updated_at
        existing.completed_at_source = model.timestamps.completed_at
        existing.deadline = model.timestamps.deadline
        existing.status_general = model.status_general
        existing.payload = payload
        return existing

    new_row = UniversalRecordDB(
        tenant_id=model.tenant_id,
        external_id=model.external_id,
        source=model.source,
        status_general=model.status_general,
        entity=model.entity,
        title=model.title,
        status=model.status,
        stage=model.stage,
        priority=model.priority,
        owner=model.owner,
        amount=model.properties.amount,
        customer=model.properties.customer,
        project=model.properties.project,
        created_at_source=model.timestamps.created_at,
        updated_at_source=model.timestamps.updated_at,
        completed_at_source=model.timestamps.completed_at,
        deadline=model.timestamps.deadline,
        payload=payload,
    )
    session.add(new_row)
    return new_row


async def _upsert_universal_event(
    session: AsyncSession,
    model: UniversalEventModel,
) -> UniversalEventDB:
    """Upsert para UniversalEvent.

    Clave lógica: (tenant_id, external_id, source).
    """
    stmt = select(UniversalEventDB).where(
        UniversalEventDB.tenant_id == model.tenant_id,
        UniversalEventDB.external_id == model.external_id,
        UniversalEventDB.source == model.source,
    )
    result = await session.execute(stmt)
    existing: Optional[UniversalEventDB] = result.scalar_one_or_none()

    payload = model.model_dump(mode="json")

    if existing:
        existing.title = model.title
        existing.description = model.description
        existing.start_at = model.start_at
        existing.end_at = model.end_at
        existing.all_day = model.all_day
        existing.calendar = model.calendar
        existing.color = model.color
        existing.status_general = model.status_general
        existing.payload = payload
        return existing

    new_row = UniversalEventDB(
        tenant_id=model.tenant_id,
        external_id=model.external_id,
        source=model.source,
        status_general=model.status_general,
        title=model.title,
        description=model.description,
        start_at=model.start_at,
        end_at=model.end_at,
        all_day=model.all_day,
        calendar=model.calendar,
        color=model.color,
        payload=payload,
    )
    session.add(new_row)
    return new_row


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------


async def upsert_universal_document(
    session: AsyncSession,
    model: UniversalDocumentModel,
) -> UniversalDocumentDB:
    return await _upsert_universal_document(session, model)


async def upsert_universal_message(
    session: AsyncSession,
    model: UniversalMessageModel,
) -> UniversalMessageDB:
    return await _upsert_universal_message(session, model)


async def upsert_universal_record(
    session: AsyncSession,
    model: UniversalRecordModel,
) -> UniversalRecordDB:
    return await _upsert_universal_record(session, model)


async def upsert_universal_event(
    session: AsyncSession,
    model: UniversalEventModel,
) -> UniversalEventDB:
    return await _upsert_universal_event(session, model)
