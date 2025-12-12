"""
Repository for signal storage and retrieval.
"""
import uuid
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone
from sqlalchemy import select, func, and_
from sqlalchemy.orm import Session
from sqlalchemy.ext.asyncio import AsyncSession

from backend.src.database.models import Signal
from backend.src.database.connection import AsyncSessionLocal, sync_engine
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


async def save_signal(signal: Dict[str, Any], tenant_id: uuid.UUID) -> str:
    """
    Save a single signal to PostgreSQL.
    
    Args:
        signal: Signal dictionary with tipo_senal, contenido, metadata
        tenant_id: Tenant ID for multi-tenant isolation
    
    Returns:
        Signal ID (UUID string)
    """
    try:
        async with AsyncSessionLocal() as db_session:
            # Extraer timestamp de metadata o usar ahora
            metadata = signal.get('metadata', {})
            timestamp_str = metadata.get('timestamp')
            if timestamp_str:
                try:
                    timestamp = datetime.fromisoformat(timestamp_str.replace('Z', '+00:00'))
                except:
                    timestamp = datetime.now(timezone.utc)
            else:
                timestamp = datetime.now(timezone.utc)
            
            # Extraer document_id y chunk_id de metadata
            document_id_str = metadata.get('document_id')
            chunk_id_str = metadata.get('chunk_id')
            
            # Convertir a UUID si están presentes
            document_id_uuid = None
            if document_id_str:
                try:
                    document_id_uuid = uuid.UUID(str(document_id_str))
                except (ValueError, AttributeError):
                    logger.warning(f"Invalid document_id in signal metadata: {document_id_str}")
            
            chunk_id_uuid = None
            if chunk_id_str:
                try:
                    chunk_id_uuid = uuid.UUID(str(chunk_id_str))
                except (ValueError, AttributeError):
                    logger.warning(f"Invalid chunk_id in signal metadata: {chunk_id_str}")
            
            # Crear objeto Signal
            signal_obj = Signal(
                id=uuid.uuid4(),
                tenant_id=tenant_id,  # ✅ AÑADIDO
                document_id=document_id_uuid,  # ✅ AÑADIDO
                chunk_id=chunk_id_uuid,  # ✅ AÑADIDO
                tipo_senal=signal.get('tipo_senal', 'unknown'),
                contenido=signal.get('contenido', {}),
                signal_metadata=metadata,
                timestamp=timestamp
            )
            
            db_session.add(signal_obj)
            await db_session.commit()
            
            signal_id = str(signal_obj.id)
            logger.debug(f"Signal saved: {signal_id}, tipo: {signal_obj.tipo_senal}, tenant: {tenant_id}")
            
            return signal_id
            
    except Exception as e:
        logger.error(f"Error saving signal: {e}", exc_info=True)
        raise


async def save_signal_batch(signals: List[Dict[str, Any]], tenant_id: uuid.UUID) -> List[str]:
    """
    Save multiple signals to PostgreSQL in a batch.
    
    Args:
        signals: List of signal dictionaries
        tenant_id: Tenant ID for multi-tenant isolation
    
    Returns:
        List of signal IDs (UUID strings)
    """
    if not signals:
        return []
    
    try:
        async with AsyncSessionLocal() as db_session:
            signal_objects = []
            signal_ids = []
            
            for signal in signals:
                # Extraer timestamp de metadata o usar ahora
                metadata = signal.get('metadata', {})
                timestamp_str = metadata.get('timestamp')
                if timestamp_str:
                    try:
                        timestamp = datetime.fromisoformat(timestamp_str.replace('Z', '+00:00'))
                    except:
                        timestamp = datetime.now(timezone.utc)
                else:
                    timestamp = datetime.now(timezone.utc)
                
                # Extraer document_id y chunk_id de metadata
                document_id_str = metadata.get('document_id')
                chunk_id_str = metadata.get('chunk_id')
                
                # Convertir a UUID si están presentes
                document_id_uuid = None
                if document_id_str:
                    try:
                        document_id_uuid = uuid.UUID(str(document_id_str))
                    except (ValueError, AttributeError):
                        logger.warning(f"Invalid document_id in signal metadata: {document_id_str}")
                
                chunk_id_uuid = None
                if chunk_id_str:
                    try:
                        chunk_id_uuid = uuid.UUID(str(chunk_id_str))
                    except (ValueError, AttributeError):
                        logger.warning(f"Invalid chunk_id in signal metadata: {chunk_id_str}")
                
                signal_id = uuid.uuid4()
                signal_obj = Signal(
                    id=signal_id,
                    tenant_id=tenant_id,  # ✅ AÑADIDO
                    document_id=document_id_uuid,  # ✅ AÑADIDO
                    chunk_id=chunk_id_uuid,  # ✅ AÑADIDO
                    tipo_senal=signal.get('tipo_senal', 'unknown'),
                    contenido=signal.get('contenido', {}),
                    signal_metadata=metadata,
                    timestamp=timestamp
                )
                
                signal_objects.append(signal_obj)
                signal_ids.append(str(signal_id))
            
            # Bulk insert
            db_session.add_all(signal_objects)
            await db_session.commit()
            
            logger.info(f"Saved {len(signal_ids)} signals in batch for tenant {tenant_id}")
            return signal_ids
            
    except Exception as e:
        logger.error(f"Error saving signal batch: {e}", exc_info=True)
        raise


async def get_signals(
    tenant_id: uuid.UUID,  # ✅ AÑADIDO (obligatorio)
    limit: int = 100,
    offset: int = 0,
    document_id: Optional[str] = None,
    tipo_senal: Optional[str] = None,
    criticidad: Optional[str] = None
) -> List[Dict[str, Any]]:
    """
    Retrieve signals from PostgreSQL.
    
    Args:
        tenant_id: Tenant ID for multi-tenant isolation (required)
        limit: Maximum number of signals to return
        offset: Offset for pagination
        document_id: Filter by document ID
        tipo_senal: Filter by signal type
        criticidad: Filter by criticidad (baja/media/alta)
    
    Returns:
        List of signal dictionaries
    """
    try:
        async with AsyncSessionLocal() as db_session:
            query = select(Signal).where(Signal.tenant_id == tenant_id)  # ✅ FILTRO OBLIGATORIO
            
            # Aplicar filtros adicionales
            if document_id:
                # Filtrar por document_id como FK (más eficiente que JSONB)
                try:
                    doc_uuid = uuid.UUID(str(document_id))
                    query = query.where(Signal.document_id == doc_uuid)
                except (ValueError, AttributeError):
                    logger.warning(f"Invalid document_id filter: {document_id}")
            
            if tipo_senal:
                query = query.where(Signal.tipo_senal == tipo_senal)
            
            if criticidad:
                query = query.where(
                    Signal.signal_metadata['criticidad'].astext == criticidad
                )
            
            # Ordenar por timestamp DESC
            query = query.order_by(Signal.timestamp.desc())
            
            # Paginación
            query = query.limit(limit).offset(offset)
            
            result = await db_session.execute(query)
            signals = result.scalars().all()
            
            # Convertir a diccionarios
            signal_dicts = []
            for signal in signals:
                signal_dicts.append({
                    'id': str(signal.id),
                    'tenant_id': str(signal.tenant_id),  # ✅ AÑADIDO
                    'document_id': str(signal.document_id) if signal.document_id else None,  # ✅ AÑADIDO
                    'chunk_id': str(signal.chunk_id) if signal.chunk_id else None,  # ✅ AÑADIDO
                    'tipo_senal': signal.tipo_senal,
                    'contenido': signal.contenido,
                    'metadata': signal.signal_metadata,
                    'timestamp': signal.timestamp.isoformat() if signal.timestamp else None
                })
            
            return signal_dicts
            
    except Exception as e:
        logger.error(f"Error retrieving signals: {e}", exc_info=True)
        raise


async def count_signals(
    tenant_id: uuid.UUID,  # ✅ AÑADIDO (obligatorio)
    document_id: Optional[str] = None,
    tipo_senal: Optional[str] = None,
    criticidad: Optional[str] = None
) -> int:
    """
    Count signals matching filters.
    
    Args:
        tenant_id: Tenant ID for multi-tenant isolation (required)
        document_id: Filter by document ID
        tipo_senal: Filter by signal type
        criticidad: Filter by criticidad
    
    Returns:
        Total count of matching signals
    """
    try:
        async with AsyncSessionLocal() as db_session:
            query = select(func.count(Signal.id)).where(Signal.tenant_id == tenant_id)  # ✅ FILTRO OBLIGATORIO
            
            if document_id:
                # Filtrar por document_id como FK (más eficiente)
                try:
                    doc_uuid = uuid.UUID(str(document_id))
                    query = query.where(Signal.document_id == doc_uuid)
                except (ValueError, AttributeError):
                    logger.warning(f"Invalid document_id filter: {document_id}")
            
            if tipo_senal:
                query = query.where(Signal.tipo_senal == tipo_senal)
            
            if criticidad:
                query = query.where(
                    Signal.signal_metadata['criticidad'].astext == criticidad
                )
            
            result = await db_session.execute(query)
            count = result.scalar() or 0
            
            return count
            
    except Exception as e:
        logger.error(f"Error counting signals: {e}", exc_info=True)
        raise

