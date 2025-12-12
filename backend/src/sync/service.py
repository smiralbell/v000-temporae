"""
Módulo: Sync Service
Propósito: Orquestación de sincronización de conectores OAuth2
Dependencias: connectors.factory, token_manager, database.models
Expone: SyncService (servicio de sincronización)

Este módulo orquesta el proceso completo de sincronización:
1. Validar conector activo
2. Refrescar tokens OAuth2 si es necesario
3. Ejecutar sync (full o incremental)
4. Emitir eventos de documentos
5. Actualizar estado del conector
6. Registrar logs de sincronización

Tipos de sincronización:
- Full: Sincroniza todos los documentos
- Incremental: Solo documentos modificados desde última sync

Ejemplo de uso:
    service = SyncService()
    result = await service.sync_connector(
        connector_id="uuid",
        sync_type="incremental"
    )
    
    # Output:
    {
        'status': 'completed',
        'documents_created': 5,
        'documents_updated': 2,
        'documents_deleted': 1
    }
"""
from typing import Dict, Any, Optional
from datetime import datetime
import uuid
import logging

from backend.src.connectors.factory import get_connector
from backend.src.connectors.token_manager import TokenManager
from backend.src.database.connection import AsyncSessionLocal
from backend.src.database.models import Connector, SyncLog
from sqlalchemy import select

logger = logging.getLogger(__name__)


class SyncService:
    """Servicio para sincronizar conectores con sus fuentes de datos."""
    
    async def sync_connector(
        self,
        connector_id: str,
        sync_type: str = 'incremental'
    ) -> Dict[str, Any]:
        """
        Sincronizar un conector.
        
        Args:
            connector_id: ID del conector a sincronizar
            sync_type: 'full' o 'incremental'
        
        Returns:
            Dict con resultados de la sincronización
        """
        async with AsyncSessionLocal() as db:
            # 1. Obtener conector
            connector = await db.get(Connector, uuid.UUID(connector_id))
            if not connector:
                raise ValueError("Conector no encontrado")
            
            if not connector.is_active:
                raise ValueError("Conector no está activo")
            
            # 2. Crear log de sync
            sync_log = SyncLog(
                id=uuid.uuid4(),
                tenant_id=connector.tenant_id,
                connector_id=connector.id,
                sync_type=sync_type,
                status='started'
            )
            db.add(sync_log)
            await db.commit()
            
            try:
                # 3. Obtener instancia del conector
                connector_instance = get_connector(
                    connector.type,
                    str(connector.tenant_id),
                    str(connector.id),
                    connector.config
                )
                
                # 4. Asegurar que el token es válido (refresh si es necesario)
                token_valid = await TokenManager.ensure_valid_token(
                    connector_instance,
                    connector,
                    db
                )
                
                if not token_valid:
                    raise ValueError("No se pudo validar o refrescar el token OAuth")
                
                # 5. Actualizar estado del conector
                connector.sync_status = 'syncing'
                await db.commit()
                
                # 6. Ejecutar sync
                logger.info(f"🔄 Iniciando sync {sync_type} para conector {connector.type} ({connector_id})")
                result = await connector_instance.sync(sync_type=sync_type)
                
                # 7. Actualizar log de sync
                sync_log.status = 'completed'
                sync_log.documents_found = result.get('total', 0)
                sync_log.documents_created = result.get('created', 0)
                sync_log.documents_updated = result.get('updated', 0)
                sync_log.documents_deleted = result.get('deleted', 0)
                sync_log.completed_at = datetime.utcnow()
                
                # 8. Actualizar conector
                connector.last_sync_at = datetime.utcnow()
                connector.sync_status = 'idle'
                
                # Guardar tiempo de última sync en config para incremental
                connector.config['last_sync_time'] = datetime.utcnow().isoformat()
                
                await db.commit()
                
                logger.info(
                    f"✅ Sync completado: {result.get('created', 0)} creados, "
                    f"{result.get('updated', 0)} actualizados, {result.get('deleted', 0)} eliminados"
                )
                
                return {
                    'sync_id': str(sync_log.id),
                    'status': 'completed',
                    'connector_id': connector_id,
                    'connector_type': connector.type,
                    'sync_type': sync_type,
                    'documents_found': result.get('total', 0),
                    'documents_created': result.get('created', 0),
                    'documents_updated': result.get('updated', 0),
                    'documents_deleted': result.get('deleted', 0),
                    'started_at': sync_log.started_at.isoformat() if sync_log.started_at else None,
                    'completed_at': sync_log.completed_at.isoformat() if sync_log.completed_at else None
                }
                
            except Exception as e:
                logger.error(f"❌ Error en sync: {e}", exc_info=True)
                
                # Actualizar log y conector con error
                sync_log.status = 'failed'
                sync_log.error_message = str(e)[:500]  # Limitar longitud
                sync_log.completed_at = datetime.utcnow()
                
                connector.sync_status = 'error'
                
                await db.commit()
                
                raise
    
    async def get_sync_status(self, sync_id: str) -> Dict[str, Any]:
        """
        Obtener estado de una sincronización.
        
        Args:
            sync_id: ID del log de sincronización
        
        Returns:
            Dict con estado de la sync
        """
        async with AsyncSessionLocal() as db:
            sync_log = await db.get(SyncLog, uuid.UUID(sync_id))
            if not sync_log:
                raise ValueError("Sync log no encontrado")
            
            return {
                'id': str(sync_log.id),
                'connector_id': str(sync_log.connector_id),
                'sync_type': sync_log.sync_type,
                'status': sync_log.status,
                'documents_found': sync_log.documents_found,
                'documents_created': sync_log.documents_created,
                'documents_updated': sync_log.documents_updated,
                'documents_deleted': sync_log.documents_deleted,
                'error_message': sync_log.error_message,
                'started_at': sync_log.started_at.isoformat() if sync_log.started_at else None,
                'completed_at': sync_log.completed_at.isoformat() if sync_log.completed_at else None
            }
    
    async def list_sync_logs(
        self,
        tenant_id: str,
        connector_id: Optional[str] = None,
        limit: int = 20
    ) -> Dict[str, Any]:
        """
        Listar logs de sincronización.
        
        Args:
            tenant_id: ID del tenant
            connector_id: Opcional, filtrar por conector
            limit: Límite de resultados
        
        Returns:
            Dict con lista de sync logs
        """
        async with AsyncSessionLocal() as db:
            query = select(SyncLog).where(
                SyncLog.tenant_id == uuid.UUID(tenant_id)
            )
            
            if connector_id:
                query = query.where(SyncLog.connector_id == uuid.UUID(connector_id))
            
            query = query.order_by(SyncLog.started_at.desc()).limit(limit)
            
            result = await db.execute(query)
            sync_logs = result.scalars().all()
            
            return {
                'sync_logs': [
                    {
                        'id': str(log.id),
                        'connector_id': str(log.connector_id),
                        'sync_type': log.sync_type,
                        'status': log.status,
                        'documents_created': log.documents_created,
                        'documents_updated': log.documents_updated,
                        'documents_deleted': log.documents_deleted,
                        'started_at': log.started_at.isoformat() if log.started_at else None,
                        'completed_at': log.completed_at.isoformat() if log.completed_at else None
                    }
                    for log in sync_logs
                ],
                'total': len(sync_logs)
            }

