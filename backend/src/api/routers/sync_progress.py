"""
API endpoints para seguimiento de progreso de sincronizaciones.

Este módulo expone endpoints REST y Server-Sent Events (SSE) para
que el frontend pueda monitorear el progreso de sincronizaciones en tiempo real.

Endpoints:
- GET /sync/status/{tenant_id}/{connection_id} - Estado actual
- GET /sync/stream/{tenant_id}/{connection_id} - Stream SSE en tiempo real
- DELETE /sync/progress/{tenant_id}/{connection_id} - Limpiar progreso
"""
from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import StreamingResponse
from typing import Optional
import asyncio
import json
import logging

from backend.src.services.progress_tracker import get_progress_tracker, ProgressState
from backend.src.auth.dependencies import get_current_user
from backend.src.database.models import User

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/sync", tags=["Sync Progress"])


@router.get("/status/{connection_id}")
async def get_sync_status(
    connection_id: str,
    current_user: User = Depends(get_current_user)
):
    """
    Obtiene el estado actual de una sincronización.
    
    Args:
        connection_id: ID de la conexión a consultar
        current_user: Usuario autenticado
        
    Returns:
        Estado completo del progreso
        
    Raises:
        404: Si no se encuentra progreso activo
    """
    tracker = get_progress_tracker()
    
    state = await tracker.get_progress(
        tenant_id=str(current_user.tenant_id),
        connection_id=connection_id
    )
    
    if not state:
        raise HTTPException(
            status_code=404,
            detail="No active synchronization found for this connection"
        )
    
    return state.to_dict()


@router.get("/stream/{connection_id}")
async def stream_sync_progress(
    connection_id: str,
    token: Optional[str] = None,  # Token desde query parameter (para EventSource)
    current_user: User = Depends(get_current_user)
):
    """
    Stream Server-Sent Events del progreso de sincronización.
    
    Envía eventos cada 500ms con el estado actualizado.
    
    Args:
        connection_id: ID de la conexión
        current_user: Usuario autenticado
        
    Returns:
        StreamingResponse con eventos SSE
        
    Example event:
        ```
        data: {
          "status": "running",
          "step": "processing_documents",
          "processed_documents": 12,
          "total_documents": 47,
          "percent": 25.5,
          "eta_seconds": 14.2,
          "current_message": "Procesando documento 12/47"
        }
        ```
    """
    tracker = get_progress_tracker()
    tenant_id = str(current_user.tenant_id)
    
    async def event_generator():
        """
        Genera eventos SSE continuamente.
        """
        retry_count = 0
        max_retries = 120  # 1 minuto de espera máximo sin progreso
        
        logger.info(
            f"[SSE] Stream iniciado: tenant={tenant_id[:8]}, connection={connection_id[:8]}"
        )
        
        # Enviar un evento inicial inmediatamente para confirmar conexión
        initial_state = await tracker.get_progress(tenant_id, connection_id)
        if initial_state:
            data = initial_state.to_dict()
            yield f"data: {json.dumps(data)}\n\n"
            logger.info(
                f"[SSE] Initial state sent: status={initial_state.status}, "
                f"total={initial_state.total_documents}, tenant={tenant_id[:8]}"
            )
        else:
            # Enviar estado vacío para que el frontend sepa que está conectado
            empty_state = {
                "status": "initializing",
                "step": "initializing",
                "total_documents": 0,
                "processed_documents": 0,
                "percent": 0,
                "current_message": "Esperando inicio de sincronización...",
                "tenant_id": tenant_id,
                "connection_id": connection_id
            }
            yield f"data: {json.dumps(empty_state)}\n\n"
            logger.info(
                f"[SSE] No state found yet, sent empty state. Waiting... "
                f"tenant={tenant_id[:8]}, connection={connection_id[:8]}"
            )
        
        while retry_count < max_retries:
            try:
                state = await tracker.get_progress(tenant_id, connection_id)
                
                if state:
                    retry_count = 0  # Reset counter si encontramos estado
                    
                    # Enviar evento SSE
                    data = state.to_dict()
                    yield f"data: {json.dumps(data)}\n\n"
                    
                    # Si completado o fallido, enviar evento final y terminar
                    if state.status in ["completed", "failed", "cancelled"]:
                        logger.info(
                            f"SSE stream ending: status={state.status}, "
                            f"tenant={tenant_id[:8]}, connection={connection_id[:8]}"
                        )
                        yield f"event: end\ndata: {json.dumps({'status': state.status})}\n\n"
                        break
                else:
                    # No hay estado aún, esperar
                    retry_count += 1
                    if retry_count == 1:
                        logger.info(
                            f"[SSE] Waiting for progress state: tenant={tenant_id[:8]}, "
                            f"connection={connection_id[:8]}"
                        )
                    if retry_count % 10 == 0:  # Log cada 5 segundos (10 * 0.5s)
                        logger.warning(
                            f"[SSE] Still waiting for progress after {retry_count * 0.5:.1f}s: "
                            f"tenant={tenant_id[:8]}, connection={connection_id[:8]}"
                        )
                    yield f": waiting for progress... (attempt {retry_count})\n\n"  # Keepalive comment
                
                # Esperar antes del siguiente update
                await asyncio.sleep(0.5)  # 500ms entre updates
                
            except asyncio.CancelledError:
                logger.info(f"SSE stream cancelled for connection {connection_id[:8]}")
                break
            except Exception as e:
                logger.error(f"Error in SSE stream: {e}", exc_info=True)
                yield f"event: error\ndata: {json.dumps({'error': str(e)})}\n\n"
                break
        
        # Si alcanzamos max_retries
        if retry_count >= max_retries:
            logger.warning(
                f"SSE stream timeout: no progress found for {connection_id[:8]}"
            )
            yield f"event: timeout\ndata: {json.dumps({'message': 'No progress found'})}\n\n"
    
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # Disable nginx buffering
            "Connection": "keep-alive",
        }
    )


@router.delete("/progress/{connection_id}")
async def clear_sync_progress(
    connection_id: str,
    current_user: User = Depends(get_current_user)
):
    """
    Limpia el progreso almacenado de una sincronización.
    
    Útil para limpiar sincronizaciones antiguas o reiniciar el estado.
    
    Args:
        connection_id: ID de la conexión
        current_user: Usuario autenticado
        
    Returns:
        Confirmación de eliminación
    """
    tracker = get_progress_tracker()
    
    await tracker.reset_progress(
        tenant_id=str(current_user.tenant_id),
        connection_id=connection_id
    )
    
    return {
        "message": "Progress cleared successfully",
        "connection_id": connection_id
    }


@router.get("/active")
async def get_active_syncs(
    current_user: User = Depends(get_current_user)
):
    """
    Lista todas las sincronizaciones activas del tenant.
    
    Nota: Implementación básica. En producción, considerar mantener
    un índice de sincronizaciones activas por tenant.
    
    Args:
        current_user: Usuario autenticado
        
    Returns:
        Lista de sincronizaciones activas
    """
    # TODO: Implementar índice de sincronizaciones activas
    # Por ahora, retornamos un mensaje indicando que se debe consultar
    # cada conexión individualmente
    
    return {
        "message": "Query individual connections using /sync/status/{connection_id}",
        "tenant_id": str(current_user.tenant_id)
    }


@router.post("/test-progress/{connection_id}")
async def test_progress_simulation(
    connection_id: str,
    total_docs: int = 10,
    current_user: User = Depends(get_current_user)
):
    """
    Endpoint de prueba para simular una sincronización.
    
    Solo para desarrollo/testing.
    
    Args:
        connection_id: ID de conexión ficticia
        total_docs: Número de documentos a simular
        current_user: Usuario autenticado
        
    Returns:
        ID de la simulación iniciada
    """
    tracker = get_progress_tracker()
    tenant_id = str(current_user.tenant_id)
    
    # Iniciar progreso
    state = await tracker.start_progress(tenant_id, connection_id)
    
    # Simular en background
    asyncio.create_task(_simulate_sync(tracker, tenant_id, connection_id, total_docs))
    
    return {
        "message": "Test simulation started",
        "sync_id": state.sync_id,
        "connection_id": connection_id,
        "stream_url": f"/sync/stream/{connection_id}"
    }


async def _simulate_sync(
    tracker,
    tenant_id: str,
    connection_id: str,
    total_docs: int
):
    """Simula una sincronización para testing."""
    from backend.src.services.progress_tracker import SyncStep
    
    try:
        # Contar documentos
        await tracker.update_progress(
            tenant_id, connection_id,
            step=SyncStep.COUNTING_DOCUMENTS,
            total_documents=total_docs
        )
        await tracker.append_log(
            tenant_id, connection_id,
            f"Encontrados {total_docs} documentos"
        )
        await asyncio.sleep(1)
        
        # Procesar documentos
        await tracker.update_progress(
            tenant_id, connection_id,
            step=SyncStep.PROCESSING_DOCUMENTS
        )
        
        for i in range(1, total_docs + 1):
            await tracker.update_progress(
                tenant_id, connection_id,
                processed_documents=i
            )
            await tracker.append_log(
                tenant_id, connection_id,
                f"Procesando documento {i}/{total_docs}"
            )
            await asyncio.sleep(0.5)
        
        # Finalizar
        await tracker.finish_progress(tenant_id, connection_id, status="completed")
        
    except Exception as e:
        logger.error(f"Simulation error: {e}")
        await tracker.finish_progress(tenant_id, connection_id, status="failed")

