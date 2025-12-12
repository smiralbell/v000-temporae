"""Event Emitter - Sistema de eventos con Redis para procesamiento asíncrono."""
import json
import asyncio
from datetime import datetime
from typing import Dict, Any, Optional, Callable
import logging

try:
    import redis.asyncio as redis
    REDIS_AVAILABLE = True
except ImportError:
    REDIS_AVAILABLE = False
    redis = None

from backend.src.config import settings

logger = logging.getLogger(__name__)


class EventEmitter:
    """
    Emisor de eventos para procesamiento asíncrono de documentos.
    
    Usa Redis como cola de mensajes para eventos:
    - DOCUMENT_CREATED: Nuevo documento detectado
    - DOCUMENT_UPDATED: Documento modificado
    - DOCUMENT_DELETED: Documento eliminado
    """
    
    def __init__(self, redis_url: Optional[str] = None):
        """
        Inicializar EventEmitter.
        
        Args:
            redis_url: URL de Redis (opcional, usa settings.redis_url por defecto)
        """
        self.redis_url = redis_url or settings.redis_url or "redis://localhost:6379/0"
        self.redis_client: Optional[redis.Redis] = None
        self.queue_name = "document_events"
        self._initialized = False
    
    async def initialize(self) -> bool:
        """
        Inicializar conexión a Redis.
        
        Returns:
            True si se conectó correctamente, False si Redis no está disponible
        """
        if not REDIS_AVAILABLE:
            logger.warning("Redis no está disponible. Eventos no funcionarán.")
            return False
        
        if self._initialized and self.redis_client:
            return True
        
        try:
            self.redis_client = await redis.from_url(
                self.redis_url,
                encoding="utf-8",
                decode_responses=True
            )
            # Probar conexión
            await self.redis_client.ping()
            self._initialized = True
            logger.info(f"✅ EventEmitter conectado a Redis: {self.redis_url}")
            return True
        except Exception as e:
            logger.error(f"❌ Error conectando a Redis: {e}")
            self.redis_client = None
            self._initialized = False
            return False
    
    async def emit(self, event_type: str, data: Dict[str, Any]) -> bool:
        """
        Emitir evento a la cola de Redis.
        
        Args:
            event_type: Tipo de evento ('DOCUMENT_CREATED', 'DOCUMENT_UPDATED', 'DOCUMENT_DELETED')
            data: Datos del evento
        
        Returns:
            True si se emitió correctamente, False en caso de error
        """
        if not await self.initialize():
            logger.warning(f"⚠️  No se pudo emitir evento {event_type}: Redis no disponible")
            return False
        
        try:
            event = {
                'event_type': event_type,
                'timestamp': datetime.utcnow().isoformat(),
                'data': data
            }
            
            event_json = json.dumps(event, default=str)
            await self.redis_client.lpush(self.queue_name, event_json)
            
            logger.debug(f"📤 Evento emitido: {event_type} (tenant: {data.get('tenant_id', 'unknown')})")
            return True
            
        except Exception as e:
            logger.error(f"❌ Error emitiendo evento {event_type}: {e}")
            return False
    
    async def consume(self, handler: Callable[[Dict[str, Any]], None], timeout: int = 1):
        """
        Consumir eventos de la cola de Redis.
        
        Args:
            handler: Función async que procesa cada evento
            timeout: Timeout en segundos para bloquear esperando eventos
        """
        if not await self.initialize():
            logger.warning("⚠️  No se puede consumir eventos: Redis no disponible")
            return
        
        logger.info(f"🔄 Iniciando consumo de eventos de cola: {self.queue_name}")
        
        while True:
            try:
                # Bloquear esperando evento (BRPOP: bloquea hasta que haya un evento)
                result = await self.redis_client.brpop(self.queue_name, timeout=timeout)
                
                if result:
                    _, event_json = result
                    try:
                        event = json.loads(event_json)
                        logger.debug(f"📥 Evento recibido: {event.get('event_type')}")
                        await handler(event)
                    except json.JSONDecodeError as e:
                        logger.error(f"❌ Error parseando evento JSON: {e}")
                    except Exception as e:
                        logger.error(f"❌ Error procesando evento: {e}")
                        
            except redis.ConnectionError:
                logger.error("❌ Error de conexión a Redis. Reintentando...")
                await asyncio.sleep(5)
                await self.initialize()
            except Exception as e:
                logger.error(f"❌ Error en consume: {e}")
                await asyncio.sleep(1)
    
    async def get_queue_length(self) -> int:
        """Obtener longitud actual de la cola."""
        if not await self.initialize():
            return 0
        
        try:
            return await self.redis_client.llen(self.queue_name)
        except Exception as e:
            logger.error(f"Error obteniendo longitud de cola: {e}")
            return 0
    
    async def clear_queue(self):
        """Limpiar todos los eventos de la cola (útil para testing)."""
        if not await self.initialize():
            return
        
        try:
            await self.redis_client.delete(self.queue_name)
            logger.info(f"🗑️  Cola {self.queue_name} limpiada")
        except Exception as e:
            logger.error(f"Error limpiando cola: {e}")
    
    async def close(self):
        """Cerrar conexión a Redis."""
        if self.redis_client:
            await self.redis_client.close()
            self._initialized = False
            logger.info("🔌 Conexión a Redis cerrada")


# Singleton global
event_emitter = EventEmitter()

