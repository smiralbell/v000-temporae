"""
API endpoints for signal management.
"""
from typing import Optional, List
from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from backend.src.database.connection import get_db
from backend.src.database.signals_repository import get_signals, count_signals
from backend.src.auth.dependencies import get_current_user
from backend.src.database.models import User
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)

router = APIRouter(tags=["signals"])  # El prefijo /api/signals se añade en main.py


@router.get("")
async def list_signals(
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    tipo_senal: Optional[str] = None,
    criticidad: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get all signals with pagination and optional filters.
    
    Requires authentication. Returns signals from the database.
    
    Args:
        limit: Maximum number of signals to return
        offset: Offset for pagination
        tipo_senal: Filter by signal type
        criticidad: Filter by criticidad (baja/media/alta)
        current_user: Current authenticated user
        db: Database session
    
    Returns:
        Dictionary with signals list and pagination info
    """
    try:
        # Obtener señales
        signals = await get_signals(
            limit=limit,
            offset=offset,
            tipo_senal=tipo_senal,
            criticidad=criticidad
        )
        
        # Contar total
        total = await count_signals(
            tipo_senal=tipo_senal,
            criticidad=criticidad
        )
        
        logger.info(
            f"Retrieved {len(signals)} signals (total: {total})",
            extra={
                "user_id": str(current_user.id),
                "limit": limit,
                "offset": offset,
                "filters": {
                    "tipo_senal": tipo_senal,
                    "criticidad": criticidad
                }
            }
        )
        
        return {
            "signals": signals if signals else [],
            "pagination": {
                "total": total if total else 0,
                "limit": limit,
                "offset": offset,
                "has_more": (offset + limit) < (total if total else 0)
            }
        }
        
    except Exception as e:
        logger.error(
            f"Error retrieving signals: {e}",
            exc_info=True,
            extra={"user_id": str(current_user.id)}
        )
        # No exponer detalles del error en producción
        from backend.src.config import settings
        if settings.environment == "production":
            raise HTTPException(
                status_code=500,
                detail="Error retrieving signals. Please try again later."
            )
        else:
            raise HTTPException(
                status_code=500,
                detail=f"Error retrieving signals: {str(e)}"
            )


@router.get("/documents/{document_id}")
async def get_document_signals(
    document_id: str,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get signals for a specific document.
    
    Args:
        document_id: Document ID
        limit: Maximum number of signals to return
        offset: Offset for pagination
        current_user: Current authenticated user
        db: Database session
    
    Returns:
        Dictionary with signals list and pagination info
    """
    try:
        # Obtener señales del documento
        signals = await get_signals(
            limit=limit,
            offset=offset,
            document_id=document_id
        )
        
        # Contar total para este documento
        total = await count_signals(document_id=document_id)
        
        logger.info(
            f"Retrieved {len(signals)} signals for document {document_id} (total: {total})",
            extra={
                "user_id": str(current_user.id),
                "document_id": document_id,
                "limit": limit,
                "offset": offset
            }
        )
        
        return {
            "signals": signals,
            "pagination": {
                "total": total,
                "limit": limit,
                "offset": offset,
                "has_more": (offset + limit) < total
            },
            "document_id": document_id
        }
        
    except Exception as e:
        logger.error(f"Error retrieving document signals: {e}", exc_info=True)
        # No exponer detalles del error en producción
        from backend.src.config import settings
        if settings.environment == "production":
            raise HTTPException(
                status_code=500,
                detail="Error retrieving document signals. Please try again later."
            )
        else:
            raise HTTPException(status_code=500, detail=str(e))

