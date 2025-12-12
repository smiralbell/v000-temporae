"""Connectors router v2 - Following PipesHub AI pattern."""
from fastapi import APIRouter, Depends, HTTPException, Query, Path, BackgroundTasks
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
import uuid
import asyncio

from backend.src.auth.jwt import get_current_user
from backend.src.database.models import (
    User, Document, Chunk, Connector, ConnectorSyncLog,
    UniversalDocument, UniversalMessage, UniversalEvent, UniversalRecord
)
from backend.src.database.connection import get_db
from backend.src.connectors.service import ConnectorService
from backend.src.utils.logging import get_logger
from sqlalchemy import delete, select

logger = get_logger(__name__)

router = APIRouter()


async def run_sync_in_background(
    connector_id: uuid.UUID,
    tenant_id: uuid.UUID,
    sync_type: str,
    max_results: Optional[int] = None  # ⚡ Límite configurable desde frontend
):
    """
    Run sync in background with its own DB session.
    
    This function is called by FastAPI BackgroundTasks and creates a new DB session
    to avoid using the closed session from the original request.
    
    ⚡ CRITICAL: This function executes after the HTTP response is sent.
    """
    try:
        # ⚡ OPTIMIZACIÓN: Reducir logs verbosos a DEBUG para evitar saturación
        # Esto permite múltiples syncs en paralelo sin saturar los logs
        logger.debug(f"[SYNC] Starting sync for connector {str(connector_id)[:8]}... (type: {sync_type})")
        
        from backend.src.database.connection import AsyncSessionLocal
        
        # Create new DB session for background task
        async with AsyncSessionLocal() as db:
            try:
                service = ConnectorService(db)
                
                await service.run_sync_job(
                    connector_id=connector_id,
                    tenant_id=tenant_id,
                    sync_type=sync_type,
                    max_results=max_results  # ⚡ Pasar límite configurable
                )
                
                logger.info(
                    f"✅ [SYNC] Completed for connector {str(connector_id)[:8]}...",
                    extra={"connector_id": str(connector_id)}
                )
                
            except Exception as e:
                logger.error(
                    f"❌ [BACKGROUND] Sync job failed for connector {str(connector_id)[:8]}...: {e}",
                    exc_info=True,
                    extra={
                        "connector_id": str(connector_id),
                        "tenant_id": str(tenant_id),
                        "error": str(e)
                    }
                )
                # Re-raise to ensure error is logged at outer level too
                raise
    except Exception as outer_e:
        logger.error(
            f"❌ [BACKGROUND] ERROR CRÍTICO EN TASK: {outer_e}",
            exc_info=True,
            extra={
                "connector_id": str(connector_id),
                "tenant_id": str(tenant_id),
                "sync_type": sync_type
            }
        )
        # Don't re-raise here - we want the task to complete even if there's an error


class ConnectRequest(BaseModel):
    """Request to connect a connector."""
    type: str  # 'google_drive', 'slack', 'notion', etc.
    config: dict = {}


class ConnectResponse(BaseModel):
    """Response from connect endpoint."""
    connector_id: str
    oauth_url: Optional[str] = None
    state: Optional[str] = None
    message: str


class CallbackResponse(BaseModel):
    """Response from callback endpoint."""
    connector_id: str
    status: str
    message: str
    connector_type: str


class StatusResponse(BaseModel):
    """Response from status endpoint."""
    id: str
    type: str
    name: str
    is_active: bool
    sync_status: str
    last_sync_at: Optional[str]
    has_oauth: bool
    oauth_expired: bool
    documents_count: int
    created_at: Optional[str]
    updated_at: Optional[str]


class SyncRequest(BaseModel):
    """Request for sync endpoint."""
    sync_type: str = 'incremental'  # 'full' or 'incremental'
    max_results: Optional[int] = None  # ⚡ Límite de documentos/emails/eventos a sincronizar (None = usar default de constants)


class SyncResponse(BaseModel):
    """Response from sync endpoint."""
    status: str
    connector_id: str
    connector_type: str
    sync_type: str
    documents_found: int
    documents_created: int
    documents_updated: int
    documents_deleted: int
    metadata_extracted: Optional[int] = 0
    signals_extracted: Optional[int] = 0
    duration_ms: Optional[int] = None


@router.post("/connect", response_model=ConnectResponse)
async def connect(
    request: ConnectRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Connect a connector (equivalent to PipesHub /connect).
    
    Initiates OAuth flow for the specified connector type.
    Returns OAuth URL for user to authorize.
    """
    try:
        service = ConnectorService(db)
        result = await service.connect(
            tenant_id=current_user.tenant_id,
            connector_type=request.type,
            config=request.config
        )
        
        return ConnectResponse(
            connector_id=result['connector_id'],
            oauth_url=result.get('oauth_url'),
            state=result.get('state'),
            message=result.get('message', f'Connector {request.type} connection initiated')
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Error connecting {request.type}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error connecting connector: {str(e)}")


@router.get("/callback")
async def callback(
    code: str = Query(..., description="Authorization code from OAuth provider"),
    state: str = Query(..., description="State token for CSRF validation"),
    error: Optional[str] = Query(None, description="Error from OAuth provider"),
    db: AsyncSession = Depends(get_db)
):
    """
    OAuth callback endpoint (equivalent to PipesHub /callback).
    
    Handles OAuth callback, exchanges code for tokens, and activates connector.
    """
    logger.info(
        "=" * 80,
        extra={"event": "oauth_callback_start", "code_length": len(code), "has_state": bool(state), "has_error": bool(error)}
    )
    logger.info(f"OAuth Callback received - Code length: {len(code)}, State: {state[:20] if state else 'None'}..., Error: {error}")
    
    try:
        service = ConnectorService(db)
        
        logger.info("Calling ConnectorService.callback()")
        result = await service.callback(code=code, state=state, error=error)
        
        logger.info(
            "OAuth callback completed successfully",
            extra={
                "connector_id": result.get('connector_id'),
                "status": result.get('status'),
                "connector_type": result.get('connector_type')
            }
        )
        
        # Redirigir al frontend con parámetros de éxito
        from fastapi.responses import RedirectResponse
        from urllib.parse import urlencode
        
        frontend_url = "http://localhost:5173"  # TODO: Usar variable de entorno en producción
        redirect_params = {
            'oauth_success': 'true',
            'connector_id': result['connector_id'],
            'connector_type': result['connector_type'],
            'status': result['status']
        }
        redirect_url = f"{frontend_url}/connections?{urlencode(redirect_params)}"
        
        logger.info(f"Redirecting to frontend: {redirect_url}")
        return RedirectResponse(url=redirect_url)
    except ValueError as e:
        logger.error(f"ValueError in OAuth callback: {e}", exc_info=True)
        raise HTTPException(status_code=400, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error in OAuth callback: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error processing callback: {str(e)}")


@router.post("/{connector_id}/disconnect")
async def disconnect(
    connector_id: str = Path(..., description="Connector ID"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Disconnect a connector (equivalent to PipesHub /disconnect).
    
    Deactivates connector and clears OAuth tokens.
    """
    try:
        connector_uuid = uuid.UUID(connector_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid connector ID")
    
    try:
        service = ConnectorService(db)
        result = await service.disconnect(
            connector_id=connector_uuid,
            tenant_id=current_user.tenant_id
        )
        
        return {
            'connector_id': result['connector_id'],
            'status': result['status'],
            'message': result['message']
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Error disconnecting connector {connector_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error disconnecting connector: {str(e)}")


@router.get("/{connector_id}/status", response_model=StatusResponse)
async def status(
    connector_id: str = Path(..., description="Connector ID"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get connector status (equivalent to PipesHub /status).
    
    Returns detailed status information about the connector.
    """
    try:
        connector_uuid = uuid.UUID(connector_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid connector ID")
    
    try:
        service = ConnectorService(db)
        status_data = await service.status(
            connector_id=connector_uuid,
            tenant_id=current_user.tenant_id
        )
        
        return StatusResponse(**status_data)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Error getting status for connector {connector_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error getting connector status: {str(e)}")


@router.post("/{connector_id}/sync")
async def sync(
    connector_id: str = Path(..., description="Connector ID"),
    request: Optional[SyncRequest] = None,
    sync_type: Optional[str] = Query(None, description="Sync type: 'full' or 'incremental' (fallback if not in body)"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    background_tasks: BackgroundTasks = BackgroundTasks()
):
    """
    Sync connector documents (asynchronous background task).
    
    Triggers synchronization of documents from the connector source in background.
    Documents are processed through the ingestion pipeline (parse → chunk → embed → Qdrant).
    
    Returns immediately with status "started". Use GET /status to check progress.
    
    Accepts sync_type in request body or as query parameter (body takes precedence).
    """
    # ⚡ OPTIMIZACIÓN: Log mínimo para permitir múltiples syncs en paralelo sin saturación
    logger.info(f"[SYNC] Request for connector {connector_id[:8]}...")
    
    from datetime import datetime
    from backend.src.connectors.repository import ConnectorRepository
    
    # Determine sync_type: body takes precedence over query
    # DEFAULT CHANGED TO 'full' to ensure embeddings are generated on first sync
    final_sync_type = 'full'  # default - ensures embeddings and Qdrant upserts
    if request is not None and hasattr(request, 'sync_type') and request.sync_type:
        final_sync_type = request.sync_type
    elif sync_type:
        final_sync_type = sync_type
    
    # ⚡ Obtener max_results del request (opcional)
    max_results = None
    if request is not None and hasattr(request, 'max_results') and request.max_results is not None:
        max_results = request.max_results
        if max_results <= 0:
            raise HTTPException(status_code=400, detail="max_results must be a positive integer")
    
    # Validate sync_type
    if final_sync_type not in ['full', 'incremental']:
        raise HTTPException(status_code=400, detail="sync_type must be 'full' or 'incremental'")
    
    try:
        connector_uuid = uuid.UUID(connector_id)
    except ValueError:
        logger.error(f"[SYNC] UUID inválido: {connector_id}")
        raise HTTPException(status_code=400, detail="Invalid connector ID")
    
    try:
        # Get connector to validate it exists and is active
        connector = await ConnectorRepository.get_by_id(db, connector_uuid, current_user.tenant_id)
        if not connector:
            raise HTTPException(status_code=404, detail=f"Connector {connector_id} not found")
        
        if not connector.is_active:
            raise HTTPException(status_code=400, detail=f"Connector {connector_id} is not active")
        
        if not connector.oauth_token:
            raise HTTPException(status_code=400, detail=f"Connector {connector_id} is not connected (no OAuth token)")
        
        # Check if already syncing (con auto-reset si lleva más de 5 minutos)
        # Reducido de 30 a 5 minutos para detectar syncs colgados más rápido
        if connector.sync_status == 'syncing':
            # Auto-reset si el sync lleva más de 5 minutos (probablemente falló)
            if connector.last_sync_at:
                from datetime import datetime, timedelta, timezone
                # Usar timezone-aware datetime para comparar
                now_utc = datetime.now(timezone.utc)
                # Asegurar que last_sync_at también sea timezone-aware
                last_sync = connector.last_sync_at
                if last_sync.tzinfo is None:
                    # Si es naive, asumir UTC
                    last_sync = last_sync.replace(tzinfo=timezone.utc)
                
                time_since_last_sync = now_utc - last_sync
                if time_since_last_sync > timedelta(minutes=5):
                    logger.warning(
                        f"[SYNC] Connector {connector_id[:8]}... stuck in 'syncing' for {time_since_last_sync.total_seconds()/60:.1f} minutes. Auto-resetting to 'idle'..."
                    )
                    await ConnectorRepository.update_sync_status(db, connector_uuid, 'idle')
                    await db.commit()
                    # Continuar con el sync
                else:
                    # Sync en curso reciente - rechazar (solo para ESTE conector específico)
                    # ⚡ IMPORTANTE: Esto NO bloquea otros conectores - cada uno tiene su propio sync_status
                    logger.debug(f"[SYNC] Connector {connector_id[:8]}... ya está sincronizando (hace {time_since_last_sync.total_seconds():.0f}s)")
                    return JSONResponse(
                        status_code=200,
                        content={
                            "status": "already_syncing",
                            "connector_id": connector_id,
                            "message": "Synchronization is already in progress for this connector."
                        }
                    )
            else:
                # No hay last_sync_at, resetear (estado inconsistente)
                logger.warning(f"[SYNC] Connector {connector_id[:8]}... in 'syncing' state but no last_sync_at. Resetting to 'idle'...")
                await ConnectorRepository.update_sync_status(db, connector_uuid, 'idle')
                await db.commit()
        
        # Set sync_status to 'syncing' before launching background task
        await ConnectorRepository.update_sync_status(
            db,
            connector_uuid,
            'syncing',
            datetime.utcnow()
        )
        await db.commit()
        
        # ⚡ CRITICAL FIX: Create progress state IMMEDIATELY
        # So the SSE stream can find it right away
        from backend.src.services.progress_tracker import get_progress_tracker
        tracker = get_progress_tracker()
        
        # ⚡ CRITICAL: Use connector_id (string from Path) directly
        # This is the EXACT same format the SSE stream will use
        tenant_id_str = str(current_user.tenant_id)
        
        # ⚡ OPTIMIZACIÓN: Reducir logs verbosos a DEBUG
        logger.debug(f"[SYNC] Creating ProgressTracker for connector {connector_id[:8]}...")
        
        await tracker.start_progress(
            tenant_id=tenant_id_str,
            connection_id=connector_id  # String from Path - this is what SSE stream uses
        )
        
        # ⚡ CRITICAL: Update ProgressTracker IMMEDIATELY with initial state
        # This ensures the SSE stream gets an update right away
        from backend.src.services.progress_tracker import SyncStep
        await tracker.update_progress(
            tenant_id_str,
            connector_id,
            total_documents=0,
            processed_documents=0,
            step=SyncStep.INITIALIZING
        )
        
        await tracker.append_log(
            tenant_id_str,
            connector_id,
            f"🚀 Sincronización iniciada (tipo: {final_sync_type})"
        )
        
        # 🔍 CRITICAL: Launch background task using FastAPI BackgroundTasks
        # This ensures the task executes reliably after the response is sent
        # ⚡ OPTIMIZACIÓN: Múltiples syncs pueden ejecutarse en paralelo sin bloqueos
        try:
            # ⚡ CRITICAL: Use FastAPI BackgroundTasks instead of asyncio.create_task
            # BackgroundTasks guarantees execution after response is sent
            # ⚡ IMPORTANTE: Cada sync se ejecuta en su propia tarea en background,
            # permitiendo múltiples sincronizaciones en paralelo sin interferirse
            background_tasks.add_task(
                run_sync_in_background,
                connector_id=connector_uuid,
                tenant_id=current_user.tenant_id,
                sync_type=final_sync_type,
                max_results=max_results  # ⚡ Pasar límite configurable
            )
            
            logger.info(f"[SYNC] Started for connector {connector_id[:8]}... (type: {final_sync_type})")
                
        except Exception as e:
            logger.error(
                f"❌ [SYNC] ERROR CRÍTICO añadiendo background task: {e}",
                exc_info=True,
                extra={"connector_id": connector_id}
            )
            # Try to clean up ProgressTracker if task creation failed
            try:
                await tracker.finish_progress(
                    str(current_user.tenant_id),
                    connector_id,
                    status="failed"
                )
            except:
                pass
            raise HTTPException(
                status_code=500,
                detail=f"Error starting background sync: {str(e)}"
            )
        
        # Return immediately
        return JSONResponse(
            status_code=200,
            content={
                "status": "started",
                "connector_id": connector_id,
                "sync_type": final_sync_type,
                "started_at": datetime.utcnow().isoformat(),
                "message": "Synchronization started in background. You can check progress using GET /status endpoint."
            }
        )
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Error starting sync for connector {connector_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error starting sync: {str(e)}")


@router.post("/{connector_id}/cancel")
async def cancel_sync(
    connector_id: str = Path(..., description="Connector ID"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Cancelar una sincronización en curso.
    
    Marca la sincronización como cancelada y actualiza el estado del conector.
    """
    from backend.src.services.progress_tracker import get_progress_tracker
    from backend.src.connectors.repository import ConnectorRepository
    
    try:
        connector_uuid = uuid.UUID(connector_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid connector ID format")
    
    # Verificar que el conector existe y pertenece al tenant
    repository = ConnectorRepository()
    connector = await repository.get_by_id(db, connector_uuid)
    
    if not connector:
        raise HTTPException(status_code=404, detail="Connector not found")
    
    if connector.tenant_id != current_user.tenant_id:
        raise HTTPException(status_code=403, detail="Access denied")
    
    # Cancelar el progreso
    tracker = get_progress_tracker()
    await tracker.cancel_progress(str(current_user.tenant_id), connector_id)
    
    # Actualizar estado del conector
    await repository.update_sync_status(db, connector_uuid, 'idle')
    
    logger.info(f"Sync cancelled for connector {connector_id}")
    
    return JSONResponse(
        status_code=200,
        content={
            "status": "cancelled",
            "connector_id": connector_id,
            "message": "Sincronización cancelada exitosamente"
        }
    )


@router.get("/{connector_id}/progress")
async def get_sync_progress(
    connector_id: str = Path(..., description="Connector ID"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get real-time sync progress.
    
    Returns current progress information including:
    - sync_status: 'idle', 'syncing', 'error'
    - pages_processed: Number of pages processed so far
    - pages_total: Total pages found (if available)
    - documents_created: Documents created in this sync
    - documents_updated: Documents updated in this sync
    - chunks_created: Chunks created in this sync
    - current_page: Current page being processed (if syncing)
    """
    try:
        connector_uuid = uuid.UUID(connector_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid connector ID")
    
    try:
        from backend.src.connectors.repository import ConnectorRepository
        connector = await ConnectorRepository.get_by_id(db, connector_uuid, current_user.tenant_id)
        if not connector:
            raise HTTPException(status_code=404, detail=f"Connector {connector_id} not found")
        
        # Get latest stats - handle both dict and object returns
        from backend.src.repositories.connector_stats_repository import ConnectorStatsRepository
        latest_stats = await ConnectorStatsRepository.get_latest(db, connector_uuid, current_user.tenant_id)
        
        # Normalize stats to dict if it's an object
        if latest_stats and not isinstance(latest_stats, dict):
            # If it's a ConnectorStats model object
            latest_stats = {
                "documents_found": latest_stats.documents_found or 0,
                "documents_created": latest_stats.documents_created or 0,
                "documents_updated": latest_stats.documents_updated or 0,
                "documents_deleted": latest_stats.documents_deleted or 0,
                "metadata_extracted": latest_stats.metadata_extracted or 0,
                "signals_extracted": latest_stats.signals_extracted or 0,
                "duration_ms": latest_stats.duration_ms or 0,
                "last_sync_at": latest_stats.last_sync_at.isoformat() if latest_stats.last_sync_at else None
            }
        elif not latest_stats:
            # Return empty stats if None
            latest_stats = {
                "documents_found": 0,
                "documents_created": 0,
                "documents_updated": 0,
                "documents_deleted": 0,
                "metadata_extracted": 0,
                "signals_extracted": 0,
                "duration_ms": 0,
                "last_sync_at": None
            }
        
        # Calculate progress if syncing
        progress = None
        if connector.sync_status == 'syncing' and latest_stats:
            # Use stats as progress indicator
            processed = (latest_stats.get("documents_created", 0) or 0) + (latest_stats.get("documents_updated", 0) or 0)
            total = latest_stats.get("documents_found", 0) or 1
            percentage = min((processed / total) * 100, 95) if total > 0 else 0
            
            progress = {
                "processed": processed,
                "total": total,
                "percentage": round(percentage, 1)
            }
        
        return {
            "connector_id": connector_id,
            "sync_status": connector.sync_status,
            "last_sync_at": connector.last_sync_at.isoformat() if connector.last_sync_at else None,
            "progress": progress,
            "stats": {
                "documents_found": latest_stats.get("documents_found", 0),
                "documents_created": latest_stats.get("documents_created", 0),
                "documents_updated": latest_stats.get("documents_updated", 0),
                "documents_deleted": latest_stats.get("documents_deleted", 0),
                "metadata_extracted": latest_stats.get("metadata_extracted", 0),
                "signals_extracted": latest_stats.get("signals_extracted", 0),
                "chunks_created": 0,  # Will be calculated from chunks table if needed
                "duration_ms": latest_stats.get("duration_ms", 0)
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting sync progress for connector {connector_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error getting progress: {str(e)}")


@router.get("/{connector_id}/stats")
async def get_connector_stats(
    connector_id: str = Path(..., description="Connector ID"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get connector statistics.
    
    Returns latest statistics for the connector including documents processed,
    metadata extracted, signals detected, etc.
    """
    try:
        connector_uuid = uuid.UUID(connector_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid connector ID")
    
    try:
        from sqlalchemy import select, desc
        from backend.src.database.models import ConnectorStats
        
        # Get latest stats for this connector
        result = await db.execute(
            select(ConnectorStats)
            .where(
                ConnectorStats.connector_id == connector_uuid,
                ConnectorStats.tenant_id == current_user.tenant_id
            )
            .order_by(desc(ConnectorStats.last_sync_at))
            .limit(1)
        )
        stats = result.scalar_one_or_none()
        
        if not stats:
            # Return empty stats if none exist
            return {
                "documents_found": 0,
                "documents_created": 0,
                "documents_updated": 0,
                "documents_deleted": 0,
                "metadata_extracted": 0,
                "signals_extracted": 0,
                "last_sync_at": None,
                "duration_ms": 0
            }
        
        return {
            "documents_found": stats.documents_found,
            "documents_created": stats.documents_created,
            "documents_updated": stats.documents_updated,
            "documents_deleted": stats.documents_deleted,
            "metadata_extracted": stats.metadata_extracted,
            "signals_extracted": stats.signals_extracted,
            "last_sync_at": stats.last_sync_at.isoformat() if stats.last_sync_at else None,
            "duration_ms": stats.duration_ms
        }
    except Exception as e:
        logger.error(f"Error getting stats for connector {connector_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error getting connector stats: {str(e)}")


@router.get("/{connector_id}/documents")
async def get_connector_documents(
    connector_id: str = Path(..., description="Connector ID"),
    limit: int = Query(10, ge=1, le=100, description="Number of documents to return"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get recent documents processed by this connector.
    
    Returns the latest documents with basic metadata.
    """
    try:
        connector_uuid = uuid.UUID(connector_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid connector ID")
    
    try:
        from sqlalchemy import select, desc
        from backend.src.database.models import Document
        
        # Get recent documents for this connector
        result = await db.execute(
            select(Document)
            .where(
                Document.connector_id == connector_uuid,
                Document.tenant_id == current_user.tenant_id
            )
            .order_by(desc(Document.created_at))
            .limit(limit)
        )
        documents = result.scalars().all()
        
        return {
            "documents": [
                {
                    "id": str(doc.id),
                    "title": doc.title or "Untitled",
                    "source_id": doc.source_id,
                    "created_at": doc.created_at.isoformat() if doc.created_at else None,
                    "updated_at": doc.updated_at.isoformat() if doc.updated_at else None,
                    "metadata_summary": {
                        "file_type": doc.document_metadata.get("file_type") if doc.document_metadata else None,
                        "file_size": doc.file_size or (doc.document_metadata.get("file_size") if doc.document_metadata else None),
                        "mime_type": doc.mime_type or (doc.document_metadata.get("mime_type") if doc.document_metadata else None),
                    } if doc.document_metadata else {}
                }
                for doc in documents
            ],
            "total": len(documents)
        }
    except Exception as e:
        logger.error(f"Error getting documents for connector {connector_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error getting connector documents: {str(e)}")


@router.get("/")
async def list_connectors(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    List all connectors for the current tenant.
    
    Returns list of connectors with basic information.
    """
    try:
        from backend.src.connectors.repository import ConnectorRepository
        
        connectors = await ConnectorRepository.list_by_tenant(
            db,
            current_user.tenant_id,
            active_only=False
        )
        
        return {
            "connectors": [
                {
                    "id": str(connector.id),
                    "type": connector.type,
                    "name": connector.name,
                    "is_active": connector.is_active,
                    "sync_status": connector.sync_status,
                    "last_sync_at": connector.last_sync_at.isoformat() if connector.last_sync_at else None,
                    "created_at": connector.created_at.isoformat() if connector.created_at else None,
                    "has_oauth": connector.oauth_token is not None
                }
                for connector in connectors
            ],
            "total": len(connectors)
        }
    except Exception as e:
        logger.error(f"Error listing connectors: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error listing connectors: {str(e)}")


# ⚠️ DEBUG ENDPOINT - SOLO PARA DESARROLLO LOCAL
# NO USAR EN PRODUCCIÓN
@router.get("/{connector_id}/oauth-debug")
async def oauth_debug(
    connector_id: str = Path(..., description="Connector ID"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    DEBUG: Endpoint para diagnosticar estado OAuth de un conector.
    
    ⚠️ SOLO PARA DESARROLLO LOCAL - NO USAR EN PRODUCCIÓN
    
    Returns detailed OAuth token information for debugging.
    """
    try:
        from backend.src.connectors.repository import ConnectorRepository
        
        connector_uuid = uuid.UUID(connector_id)
        connector = await ConnectorRepository.get_by_id(db, connector_uuid, current_user.tenant_id)
        
        if not connector:
            return {
                "ok": False,
                "reason": "connector_not_found",
                "connector_id": connector_id
            }
        
        # Verificar si oauth_token es None
        if connector.oauth_token is None:
            return {
                "ok": False,
                "reason": "oauth_token_null",
                "connector_id": str(connector.id),
                "connector_type": connector.type,
                "is_active": connector.is_active
            }
        
        # Desencriptar para verificar estructura
        from backend.src.auth.token_encryption import decrypt_token
        
        oauth_token = connector.oauth_token
        access_token_encrypted = oauth_token.get('access_token')
        refresh_token_encrypted = oauth_token.get('refresh_token')
        
        has_access_token = False
        has_refresh_token = False
        access_token_length = 0
        
        if access_token_encrypted:
            try:
                access_token = decrypt_token(access_token_encrypted)
                has_access_token = True
                access_token_length = len(access_token)
            except Exception as e:
                logger.warning(f"Failed to decrypt access_token: {e}")
        
        if refresh_token_encrypted:
            try:
                refresh_token = decrypt_token(refresh_token_encrypted)
                has_refresh_token = True
            except Exception as e:
                logger.warning(f"Failed to decrypt refresh_token: {e}")
        
        return {
            "ok": True,
            "connector_id": str(connector.id),
            "type": connector.type,
            "is_active": connector.is_active,
            "oauth_token_keys": list(oauth_token.keys()),
            "has_access_token": has_access_token,
            "has_refresh_token": has_refresh_token,
            "access_token_length": access_token_length,
            "expires_at": oauth_token.get('expires_at'),
            "token_type": oauth_token.get('token_type'),
            "raw_oauth_token": oauth_token  # Para debug completo
        }
        
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Invalid connector ID: {str(e)}")
    except Exception as e:
        logger.error(f"Error in oauth-debug: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error in debug endpoint: {str(e)}")


@router.delete("/delete-all-data")
async def delete_all_user_data(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Borra todos los datos del usuario en las 4 tablas principales:
    - documents
    - chunks
    - connectors y connector_sync_logs
    - universal_* (universal_documents, universal_messages, universal_events, universal_records)
    
    También borra y recrea la colección de Qdrant de forma independiente.
    
    ⚠️ ADVERTENCIA: Esta acción es IRREVERSIBLE.
    """
    tenant_id = current_user.tenant_id
    
    # Variables para resultados
    chunks_count = 0
    documents_count = 0
    sync_logs_count = 0
    connectors_count = 0
    universal_docs_count = 0
    universal_messages_count = 0
    universal_events_count = 0
    universal_records_count = 0
    postgres_success = False
    
    # ============================================
    # PARTE 1: BORRAR DE POSTGRESQL (SIEMPRE)
    # ============================================
    try:
        logger.warning(f"🗑️ Iniciando borrado de todos los datos para tenant {tenant_id}")
        logger.info(f"[POSTGRES] Iniciando borrado de datos de PostgreSQL...")
        
        # 1. Borrar chunks (primero por foreign key constraint)
        chunks_deleted = await db.execute(
            delete(Chunk).where(
                Chunk.tenant_id == tenant_id
            )
        )
        chunks_count = chunks_deleted.rowcount
        logger.info(f"✅ Borrados {chunks_count} chunks")
        
        # 2. Borrar documentos
        documents_deleted = await db.execute(
            delete(Document).where(
                Document.tenant_id == tenant_id
            )
        )
        documents_count = documents_deleted.rowcount
        logger.info(f"✅ Borrados {documents_count} documentos")
        
        # 3. Borrar connector_sync_logs (antes de connectors por foreign key)
        sync_logs_deleted = await db.execute(
            delete(ConnectorSyncLog).where(
                ConnectorSyncLog.tenant_id == tenant_id
            )
        )
        sync_logs_count = sync_logs_deleted.rowcount
        logger.info(f"✅ Borrados {sync_logs_count} logs de sincronización")
        
        # 4. Borrar connectors
        connectors_deleted = await db.execute(
            delete(Connector).where(
                Connector.tenant_id == tenant_id
            )
        )
        connectors_count = connectors_deleted.rowcount
        logger.info(f"✅ Borrados {connectors_count} conectores")
        
        # 5. Borrar datos universales
        universal_docs_deleted = await db.execute(
            delete(UniversalDocument).where(
                UniversalDocument.tenant_id == tenant_id
            )
        )
        universal_docs_count = universal_docs_deleted.rowcount
        logger.info(f"✅ Borrados {universal_docs_count} documentos universales")
        
        universal_messages_deleted = await db.execute(
            delete(UniversalMessage).where(
                UniversalMessage.tenant_id == tenant_id
            )
        )
        universal_messages_count = universal_messages_deleted.rowcount
        logger.info(f"✅ Borrados {universal_messages_count} mensajes universales")
        
        universal_events_deleted = await db.execute(
            delete(UniversalEvent).where(
                UniversalEvent.tenant_id == tenant_id
            )
        )
        universal_events_count = universal_events_deleted.rowcount
        logger.info(f"✅ Borrados {universal_events_count} eventos universales")
        
        universal_records_deleted = await db.execute(
            delete(UniversalRecord).where(
                UniversalRecord.tenant_id == tenant_id
            )
        )
        universal_records_count = universal_records_deleted.rowcount
        logger.info(f"✅ Borrados {universal_records_count} registros universales")
        
        # Commit todas las operaciones de PostgreSQL
        await db.commit()
        postgres_success = True
        
        total_deleted = (
            chunks_count + documents_count + sync_logs_count + connectors_count +
            universal_docs_count + universal_messages_count + universal_events_count + universal_records_count
        )
        
        logger.info(f"✅ [POSTGRES] Borrado completado: {total_deleted} registros eliminados para tenant {tenant_id}")
        
    except Exception as postgres_error:
        await db.rollback()
        logger.error(f"❌ [POSTGRES] Error borrando datos de PostgreSQL para tenant {tenant_id}: {postgres_error}", exc_info=True)
        # NO lanzar excepción aquí - continuar con Qdrant de todas formas
    
    # ============================================
    # PARTE 2: BORRAR Y RECREAR QDRANT (SIEMPRE, INDEPENDIENTE)
    # ============================================
    qdrant_vectors_deleted = 0
    qdrant_collection_recreated = False
    qdrant_success = False
    qdrant_error_message = None
    
    try:
        logger.info(f"[QDRANT] ========================================")
        logger.info(f"[QDRANT] Iniciando borrado y recreación de colección de Qdrant...")
        logger.info(f"[QDRANT] Tenant ID: {tenant_id}")
        logger.info(f"[QDRANT] ========================================")
        
        from backend.src.vector.qdrant_service import QdrantVectorService
        
        qdrant_service = QdrantVectorService()
        logger.info(f"[QDRANT] QdrantService creado. Available: {qdrant_service.available}, Client: {qdrant_service.client is not None}")
        
        if not qdrant_service.available:
            logger.warning("[WARNING] [QDRANT] QdrantService.available = False")
            qdrant_error_message = "Qdrant no está disponible (available=False)"
        elif not qdrant_service.client:
            logger.warning("[WARNING] [QDRANT] QdrantService.client = None")
            qdrant_error_message = "Qdrant client no está inicializado"
        else:
            logger.info(f"[QDRANT] ✅ Qdrant disponible, procediendo a borrar colección...")
            
            # Borrar colección completa
            try:
                qdrant_vectors_deleted = await qdrant_service.delete_vectors_by_tenant(str(tenant_id))
                logger.info(f"✅ [QDRANT] Borrados {qdrant_vectors_deleted} vectores de Qdrant")
            except Exception as delete_error:
                logger.error(f"❌ [QDRANT] Error en delete_vectors_by_tenant: {delete_error}", exc_info=True)
                qdrant_error_message = f"Error borrando colección: {str(delete_error)}"
                raise  # Re-lanzar para que se capture en el except general
            
            # Recrear colección vacía para que esté lista si quiere volver a conectar
            try:
                logger.info(f"[QDRANT] Recreando colección vacía...")
                await qdrant_service.ensure_collection(
                    tenant_id=str(tenant_id),
                    dimensions=1536
                )
                qdrant_collection_recreated = True
                logger.info(f"✅ [QDRANT] Colección de Qdrant recreada vacía para tenant {tenant_id}")
            except Exception as recreate_error:
                logger.error(f"❌ [QDRANT] Error recreando colección: {recreate_error}", exc_info=True)
                qdrant_error_message = f"Error recreando colección: {str(recreate_error)}"
                # No re-lanzar aquí - la colección se puede recrear después
            
            qdrant_success = True
            logger.info(f"[QDRANT] ✅ Proceso de Qdrant completado exitosamente")
            
    except Exception as qdrant_error:
        qdrant_error_message = str(qdrant_error)
        logger.error(f"❌ [QDRANT] ========================================")
        logger.error(f"❌ [QDRANT] ERROR GENERAL en proceso de Qdrant: {qdrant_error}")
        logger.error(f"❌ [QDRANT] ========================================", exc_info=True)
        # NO lanzar excepción - solo loguear el error para que PostgreSQL no se vea afectado
    
    # ============================================
    # RESPUESTA FINAL
    # ============================================
    total_deleted = (
        chunks_count + documents_count + sync_logs_count + connectors_count +
        universal_docs_count + universal_messages_count + universal_events_count + universal_records_count
    )
    
    # Determinar estado general
    if postgres_success and qdrant_success:
        status = "success"
        message = "Todos los datos han sido borrados exitosamente (PostgreSQL y Qdrant)"
    elif postgres_success and not qdrant_success:
        status = "partial_success"
        message = f"Datos de PostgreSQL borrados exitosamente, pero hubo un problema con Qdrant: {qdrant_error_message or 'Error desconocido'}"
    elif not postgres_success and qdrant_success:
        status = "partial_success"
        message = f"Qdrant borrado exitosamente, pero hubo un problema con PostgreSQL"
    else:
        status = "error"
        message = "Hubo problemas borrando datos de PostgreSQL y Qdrant"
    
    logger.warning(f"🗑️ Proceso de borrado finalizado para tenant {tenant_id}: {status}")
    
    return JSONResponse(
        status_code=200 if postgres_success or qdrant_success else 500,
        content={
            "status": status,
            "message": message,
            "deleted": {
                "chunks": chunks_count,
                "documents": documents_count,
                "connectors": connectors_count,
                "sync_logs": sync_logs_count,
                "universal_documents": universal_docs_count,
                "universal_messages": universal_messages_count,
                "universal_events": universal_events_count,
                "universal_records": universal_records_count,
                "qdrant_vectors": qdrant_vectors_deleted,
                "total": total_deleted
            },
            "postgres": {
                "success": postgres_success,
                "records_deleted": total_deleted
            },
            "qdrant": {
                "success": qdrant_success,
                "collection_deleted": qdrant_vectors_deleted > 0,
                "collection_recreated": qdrant_collection_recreated,
                "vectors_deleted": qdrant_vectors_deleted,
                "error": qdrant_error_message
            }
        }
    )



