"""Test endpoint for background tasks diagnosis.

⚠️ DEBUG ONLY - Only loaded in development environment.
"""
import asyncio
import logging
import uuid
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from backend.src.database.connection import get_db
from backend.src.auth.jwt import get_current_user
from backend.src.database.models import User

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/test", tags=["Test"])


async def simple_background_task(message: str):
    """Simple background task for testing."""
    logger.info("=" * 80)
    logger.info(f"🧪 TEST BACKGROUND TASK EJECUTÁNDOSE: {message}")
    logger.info("=" * 80)
    
    await asyncio.sleep(2)
    
    logger.info("=" * 80)
    logger.info(f"🧪 TEST BACKGROUND TASK COMPLETADO: {message}")
    logger.info("=" * 80)


@router.post("/background")
async def test_background():
    """Test if background tasks work at all."""
    logger.info("🧪 [TEST] Endpoint /test/background llamado")
    
    # Try creating task
    logger.info("🧪 [TEST] Creando asyncio.create_task...")
    task = asyncio.create_task(simple_background_task("PRUEBA 123"))
    
    logger.info(f"🧪 [TEST] Task creado: {task}")
    logger.info(f"🧪 [TEST] Task.done(): {task.done()}")
    
    return {
        "status": "ok",
        "message": "Background task launched. Check backend logs.",
        "task_done": task.done()
    }


@router.post("/reset-sync-status/{connector_id}")
async def reset_sync_status(
    connector_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Reset connector sync_status to 'idle'."""
    from backend.src.connectors.repository import ConnectorRepository
    
    try:
        connector_uuid = uuid.UUID(connector_id)
    except ValueError:
        return {"status": "error", "message": "Invalid connector ID"}
    
    # Update sync_status to idle
    await ConnectorRepository.update_sync_status(db, connector_uuid, 'idle')
    await db.commit()
    
    logger.info(f"🔧 [TEST] Reset sync_status to 'idle' for connector {connector_id[:8]}...")
    
    return {
        "status": "ok",
        "message": f"Connector {connector_id} sync_status reset to 'idle'",
        "connector_id": connector_id
    }
