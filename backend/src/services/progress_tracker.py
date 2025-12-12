"""
Sistema de seguimiento de progreso en tiempo real para sincronizaciones.

Este módulo proporciona un sistema completo para rastrear el progreso de
sincronizaciones de conectores, con estimación de tiempo (ETA), logs y
eventos en tiempo real.

Dependencias:
- Redis (opcional, con fallback a memoria)
- asyncio para operaciones asíncronas

Funcionalidades:
- Seguimiento de progreso por tenant_id + connection_id
- Estimación de tiempo (ETA) dinámica
- Logs estructurados
- Eventos para SSE/WebSocket
- Persistencia opcional en Redis
"""
import asyncio
import time
import uuid
from typing import Dict, List, Optional, Any
from datetime import datetime, timezone
from enum import Enum
import logging
import json

logger = logging.getLogger(__name__)


class SyncStep(str, Enum):
    """Pasos del proceso de sincronización."""
    INITIALIZING = "initializing"
    COUNTING_DOCUMENTS = "counting_documents"
    FETCHING_DOCUMENTS = "fetching_documents"
    PROCESSING_DOCUMENTS = "processing_documents"
    EXTRACTING_CONTENT = "extracting_content"
    CHUNKING = "chunking"
    GENERATING_EMBEDDINGS = "generating_embeddings"
    INSERTING_VECTORS = "inserting_vectors"
    EXTRACTING_SIGNALS = "extracting_signals"
    SAVING_TO_DB = "saving_to_db"
    FINALIZING = "finalizing"
    COMPLETED = "completed"
    FAILED = "failed"


class ProgressState:
    """Estado de progreso de una sincronización."""
    
    def __init__(
        self,
        tenant_id: str,
        connection_id: str,
        sync_id: Optional[str] = None
    ):
        self.tenant_id = tenant_id
        self.connection_id = connection_id
        self.sync_id = sync_id or str(uuid.uuid4())
        
        # Estado
        self.total_documents = 0
        self.processed_documents = 0
        self.failed_documents = 0
        self.percent = 0.0
        self.eta_seconds: Optional[float] = None
        self.step = SyncStep.INITIALIZING
        self.status = "running"  # running, completed, failed
        
        # Timestamps
        self.start_time = time.time()
        self.last_update_time = time.time()
        self.end_time: Optional[float] = None
        
        # Logs y detalles
        self.logs: List[Dict[str, Any]] = []
        self.current_message = "Inicializando sincronización..."
        
        # Métricas detalladas
        self.chunks_created = 0
        self.embeddings_generated = 0
        self.vectors_inserted = 0
        self.signals_extracted = 0
        self.errors: List[str] = []
        
        # Para cálculo de ETA
        self._processing_times: List[float] = []
        self._last_processed_count = 0
        self._last_eta_calculation = time.time()
        
        # Flag de cancelación
        self.cancelled = False
    
    def to_dict(self) -> Dict[str, Any]:
        """Convierte el estado a diccionario."""
        elapsed = time.time() - self.start_time
        
        return {
            "tenant_id": self.tenant_id,
            "connection_id": self.connection_id,
            "sync_id": self.sync_id,
            "status": self.status,
            "step": self.step.value,
            "total_documents": self.total_documents,
            "processed_documents": self.processed_documents,
            "failed_documents": self.failed_documents,
            "percent": round(self.percent, 2),
            "eta_seconds": round(self.eta_seconds, 1) if self.eta_seconds else None,
            "current_message": self.current_message,
            "start_time": self.start_time,
            "last_update_time": self.last_update_time,
            "end_time": self.end_time,
            "elapsed_seconds": round(elapsed, 1),
            "cancelled": self.cancelled,  # ✅ CRITICAL: Incluir flag de cancelación para SSE
            "metrics": {
                "chunks_created": self.chunks_created,
                "embeddings_generated": self.embeddings_generated,
                "vectors_inserted": self.vectors_inserted,
                "signals_extracted": self.signals_extracted,
            },
            "logs": self.logs[-50:],  # Últimos 50 logs
            "errors": self.errors,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ProgressState':
        """Crea un ProgressState desde un diccionario."""
        state = cls(
            tenant_id=data["tenant_id"],
            connection_id=data["connection_id"],
            sync_id=data.get("sync_id")
        )
        
        state.total_documents = data.get("total_documents", 0)
        state.processed_documents = data.get("processed_documents", 0)
        state.failed_documents = data.get("failed_documents", 0)
        state.percent = data.get("percent", 0.0)
        state.eta_seconds = data.get("eta_seconds")
        state.step = SyncStep(data.get("step", "initializing"))
        state.status = data.get("status", "running")
        state.current_message = data.get("current_message", "")
        state.start_time = data.get("start_time", time.time())
        state.last_update_time = data.get("last_update_time", time.time())
        state.end_time = data.get("end_time")
        state.cancelled = data.get("cancelled", False)  # ✅ CRITICAL: Restaurar flag de cancelación
        
        metrics = data.get("metrics", {})
        state.chunks_created = metrics.get("chunks_created", 0)
        state.embeddings_generated = metrics.get("embeddings_generated", 0)
        state.vectors_inserted = metrics.get("vectors_inserted", 0)
        state.signals_extracted = metrics.get("signals_extracted", 0)
        
        state.logs = data.get("logs", [])
        state.errors = data.get("errors", [])
        
        return state


class ProgressTracker:
    """
    Gestor central de progreso de sincronizaciones.
    
    Utiliza Redis si está disponible, con fallback a memoria.
    """
    
    def __init__(self, redis_client=None):
        """
        Inicializa el tracker.
        
        Args:
            redis_client: Cliente Redis opcional para persistencia
        """
        self.redis = redis_client
        self._memory_store: Dict[str, ProgressState] = {}
        self._lock = asyncio.Lock()
        
        logger.info(
            f"ProgressTracker initialized with {'Redis' if redis_client else 'memory'} backend"
        )
    
    def _get_key(self, tenant_id: str, connection_id: str) -> str:
        """Genera la key para almacenar el progreso."""
        return f"sync_progress:{tenant_id}:{connection_id}"
    
    async def start_progress(
        self,
        tenant_id: str,
        connection_id: str,
        sync_id: Optional[str] = None
    ) -> ProgressState:
        """
        Inicia un nuevo seguimiento de progreso.
        
        Args:
            tenant_id: ID del tenant
            connection_id: ID de la conexión
            sync_id: ID opcional de la sincronización
            
        Returns:
            Estado inicial del progreso
        """
        async with self._lock:
            state = ProgressState(tenant_id, connection_id, sync_id)
            
            key = self._get_key(tenant_id, connection_id)
            
            if self.redis:
                try:
                    await self.redis.setex(
                        key,
                        3600,  # Expira en 1 hora
                        json.dumps(state.to_dict())
                    )
                except Exception as e:
                    logger.warning(f"Redis error, falling back to memory: {e}")
                    self._memory_store[key] = state
            else:
                self._memory_store[key] = state
            
            logger.info(
                f"Progress started: tenant={tenant_id}, connection={connection_id}, sync={state.sync_id}"
            )
            
            return state
    
    async def get_progress(
        self,
        tenant_id: str,
        connection_id: str
    ) -> Optional[ProgressState]:
        """
        Obtiene el estado actual del progreso.
        
        Args:
            tenant_id: ID del tenant
            connection_id: ID de la conexión
            
        Returns:
            Estado del progreso o None si no existe
        """
        key = self._get_key(tenant_id, connection_id)
        
        if self.redis:
            try:
                data = await self.redis.get(key)
                if data:
                    return ProgressState.from_dict(json.loads(data))
            except Exception as e:
                logger.warning(f"Redis error, falling back to memory: {e}")
        
        return self._memory_store.get(key)
    
    async def update_progress(
        self,
        tenant_id: str,
        connection_id: str,
        **updates
    ) -> Optional[ProgressState]:
        """
        Actualiza el progreso.
        
        Args:
            tenant_id: ID del tenant
            connection_id: ID de la conexión
            **updates: Campos a actualizar (processed_documents, step, etc.)
            
        Returns:
            Estado actualizado o None si no existe
        """
        async with self._lock:
            state = await self.get_progress(tenant_id, connection_id)
            
            if not state:
                logger.warning(
                    f"Progress not found: tenant={tenant_id}, connection={connection_id}"
                )
                return None
            
            # Actualizar campos
            for field, value in updates.items():
                if hasattr(state, field):
                    setattr(state, field, value)
            
            # Actualizar timestamp
            state.last_update_time = time.time()
            
            # Calcular porcentaje
            if state.total_documents > 0:
                state.percent = (state.processed_documents / state.total_documents) * 100
            
            # Calcular ETA
            state.eta_seconds = self._calculate_eta(state)
            
            # Guardar
            await self._save_state(state)
            
            return state
    
    async def append_log(
        self,
        tenant_id: str,
        connection_id: str,
        message: str,
        level: str = "info",
        metadata: Optional[Dict[str, Any]] = None
    ):
        """
        Añade un log al progreso.
        
        Args:
            tenant_id: ID del tenant
            connection_id: ID de la conexión
            message: Mensaje del log
            level: Nivel del log (info, warning, error)
            metadata: Metadatos adicionales
        """
        async with self._lock:
            state = await self.get_progress(tenant_id, connection_id)
            
            if not state:
                return
            
            log_entry = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "level": level,
                "message": message,
                "step": state.step.value,
            }
            
            if metadata:
                log_entry["metadata"] = metadata
            
            state.logs.append(log_entry)
            state.current_message = message
            state.last_update_time = time.time()
            
            # Guardar
            await self._save_state(state)
            
            logger.info(
                f"[{tenant_id[:8]}][{connection_id[:8]}] {message}",
                extra={"tenant_id": tenant_id, "connection_id": connection_id}
            )
    
    async def finish_progress(
        self,
        tenant_id: str,
        connection_id: str,
        status: str = "completed"
    ):
        """
        Marca el progreso como completado.
        
        Args:
            tenant_id: ID del tenant
            connection_id: ID de la conexión
            status: Estado final (completed, failed)
        """
        async with self._lock:
            state = await self.get_progress(tenant_id, connection_id)
            
            if not state:
                return
            
            state.status = status
            state.step = SyncStep.COMPLETED if status == "completed" else SyncStep.FAILED
            state.end_time = time.time()
            state.eta_seconds = 0
            state.percent = 100.0 if status == "completed" else state.percent
            
            elapsed = state.end_time - state.start_time
            
            message = (
                f"Sincronización {'completada' if status == 'completed' else 'fallida'}: "
                f"{state.processed_documents}/{state.total_documents} documentos "
                f"en {elapsed:.1f}s"
            )
            
            state.current_message = message
            state.logs.append({
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "level": "info" if status == "completed" else "error",
                "message": message,
                "step": state.step.value,
            })
            
            # Guardar
            await self._save_state(state)
            
            logger.info(
                f"Progress finished: tenant={tenant_id}, connection={connection_id}, "
                f"status={status}, elapsed={elapsed:.1f}s"
            )
    
    async def cancel_progress(self, tenant_id: str, connection_id: str):
        """
        Cancela una sincronización en curso.
        
        Args:
            tenant_id: ID del tenant
            connection_id: ID de la conexión
        """
        async with self._lock:
            state = await self.get_progress(tenant_id, connection_id)
            
            if not state:
                logger.warning(f"No progress found to cancel: tenant={tenant_id}, connection={connection_id}")
                return
            
            state.cancelled = True
            state.status = "cancelled"
            state.step = SyncStep.FAILED
            state.end_time = time.time()
            state.current_message = "Sincronización cancelada por el usuario"
            
            state.logs.append({
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "level": "warning",
                "message": "🛑 Sincronización cancelada por el usuario",
                "step": state.step.value,
            })
            
            await self._save_state(state)
            
            logger.info(f"Progress cancelled: tenant={tenant_id}, connection={connection_id}")
    
    async def reset_progress(self, tenant_id: str, connection_id: str):
        """
        Elimina el progreso almacenado.
        
        Args:
            tenant_id: ID del tenant
            connection_id: ID de la conexión
        """
        async with self._lock:
            key = self._get_key(tenant_id, connection_id)
            
            if self.redis:
                try:
                    await self.redis.delete(key)
                except Exception as e:
                    logger.warning(f"Redis error: {e}")
            
            self._memory_store.pop(key, None)
            
            logger.info(f"Progress reset: tenant={tenant_id}, connection={connection_id}")
    
    async def _save_state(self, state: ProgressState):
        """Guarda el estado en el backend."""
        key = self._get_key(state.tenant_id, state.connection_id)
        
        if self.redis:
            try:
                await self.redis.setex(
                    key,
                    3600,  # 1 hora
                    json.dumps(state.to_dict())
                )
            except Exception as e:
                logger.warning(f"Redis error, using memory: {e}")
                self._memory_store[key] = state
        else:
            self._memory_store[key] = state
    
    def _calculate_eta(self, state: ProgressState) -> Optional[float]:
        """
        Calcula el tiempo estimado restante (ETA).
        
        Args:
            state: Estado actual del progreso
            
        Returns:
            ETA en segundos o None si no hay suficientes datos
        """
        if state.total_documents == 0 or state.processed_documents == 0:
            return None
        
        # Calcular tiempo transcurrido
        elapsed = time.time() - state.start_time
        
        # Documentos pendientes
        remaining = state.total_documents - state.processed_documents
        
        if remaining <= 0:
            return 0
        
        # Tiempo promedio por documento
        avg_time_per_doc = elapsed / state.processed_documents
        
        # ETA = documentos_restantes * tiempo_promedio
        eta = remaining * avg_time_per_doc
        
        # Suavizar ETA (promedio móvil)
        state._processing_times.append(avg_time_per_doc)
        if len(state._processing_times) > 10:
            state._processing_times.pop(0)
        
        avg = sum(state._processing_times) / len(state._processing_times)
        smoothed_eta = remaining * avg
        
        return smoothed_eta


# Instancia global (singleton)
_global_tracker: Optional[ProgressTracker] = None


def get_progress_tracker(redis_client=None) -> ProgressTracker:
    """
    Obtiene la instancia global del tracker.
    
    Args:
        redis_client: Cliente Redis opcional
        
    Returns:
        Instancia del ProgressTracker
    """
    global _global_tracker
    
    if _global_tracker is None:
        _global_tracker = ProgressTracker(redis_client)
    
    return _global_tracker

