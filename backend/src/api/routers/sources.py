"""Sources router - Sincronización de conectores."""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession

from backend.src.auth.jwt import get_current_user
from backend.src.database.models import User
from backend.src.database.connection import get_db
from backend.src.sync.service import SyncService

router = APIRouter()


class SyncRequest(BaseModel):
    connector_id: str
    sync_type: str = "incremental"  # 'full' | 'incremental'


@router.post("/sync")
async def sync_source(
    request: SyncRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Iniciar sincronización de un conector.
    
    Args:
        request: SyncRequest con connector_id y sync_type
    
    Returns:
        Dict con sync_id y status
    """
    # Validar sync_type
    if request.sync_type not in ['full', 'incremental']:
        raise HTTPException(
            status_code=400,
            detail="sync_type debe ser 'full' o 'incremental'"
        )
    
    # Verificar que el conector pertenece al tenant del usuario
    from backend.src.database.models import Connector
    import uuid
    
    connector = await db.get(Connector, uuid.UUID(request.connector_id))
    if not connector:
        raise HTTPException(status_code=404, detail="Conector no encontrado")
    
    if connector.tenant_id != current_user.tenant_id:
        raise HTTPException(status_code=403, detail="No tienes permiso para sincronizar este conector")
    
    # Iniciar sync (asíncrono en background)
    import asyncio
    sync_service = SyncService()
    
    try:
        result = await sync_service.sync_connector(
            connector_id=request.connector_id,
            sync_type=request.sync_type
        )
        return result
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error iniciando sincronización: {str(e)}"
        )


@router.get("/sync/{sync_id}")
async def get_sync_status(
    sync_id: str,
    current_user: User = Depends(get_current_user)
):
    """
    Obtener estado de una sincronización.
    
    Args:
        sync_id: ID del log de sincronización
    
    Returns:
        Dict con estado detallado de la sync
    """
    sync_service = SyncService()
    
    try:
        status = await sync_service.get_sync_status(sync_id)
        
        # Verificar que pertenece al tenant del usuario
        from backend.src.database.connection import AsyncSessionLocal
        from backend.src.database.models import SyncLog
        import uuid
        
        async with AsyncSessionLocal() as db:
            sync_log = await db.get(SyncLog, uuid.UUID(sync_id))
            if sync_log and sync_log.tenant_id != current_user.tenant_id:
                raise HTTPException(status_code=403, detail="No tienes permiso para ver esta sincronización")
        
        return status
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error obteniendo estado: {str(e)}")


@router.get("/sync")
async def list_sync_logs(
    current_user: User = Depends(get_current_user),
    connector_id: Optional[str] = Query(None, description="Filtrar por conector"),
    limit: int = Query(20, ge=1, le=100, description="Límite de resultados")
):
    """
    Listar logs de sincronización del tenant.
    
    Args:
        connector_id: Opcional, filtrar por conector
        limit: Límite de resultados (1-100)
    
    Returns:
        Dict con lista de sync logs
    """
    sync_service = SyncService()
    
    try:
        result = await sync_service.list_sync_logs(
            tenant_id=str(current_user.tenant_id),
            connector_id=connector_id,
            limit=limit
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error listando sync logs: {str(e)}")


@router.get("/documents")
async def list_documents(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    connector_id: Optional[str] = Query(None, description="Filtrar por conector")
):
    """
    Listar documentos del tenant.
    
    Args:
        skip: Número de documentos a saltar (paginación)
        limit: Límite de resultados
        connector_id: Opcional, filtrar por conector
    
    Returns:
        Dict con lista de documentos y paginación
    """
    from backend.src.database.models import Document
    from sqlalchemy import select, func
    import uuid
    
    # Construir query
    query = select(Document).where(
        Document.tenant_id == current_user.tenant_id
    )
    
    if connector_id:
        query = query.where(Document.connector_id == uuid.UUID(connector_id))
    
    # Contar total
    count_query = select(func.count()).select_from(query.subquery())
    total_result = await db.execute(count_query)
    total = total_result.scalar()
    
    # Obtener documentos
    query = query.order_by(Document.created_at.desc()).offset(skip).limit(limit)
    result = await db.execute(query)
    documents = result.scalars().all()
    
    return {
        "documents": [
            {
                "id": str(doc.id),
                "title": doc.title,
                "source_type": doc.source_type,
                "mime_type": doc.mime_type,
                "file_size": doc.file_size,
                "processing_status": doc.processing_status,
                "created_at": doc.created_at.isoformat() if doc.created_at else None,
                "processed_at": doc.processed_at.isoformat() if doc.processed_at else None
            }
            for doc in documents
        ],
        "pagination": {
            "skip": skip,
            "limit": limit,
            "total": total
        }
    }

