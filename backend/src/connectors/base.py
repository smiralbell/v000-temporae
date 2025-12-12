"""Base connector class."""
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
import hashlib


class BaseConnector(ABC):
    """Base class for all connectors."""
    
    def __init__(self, tenant_id: str, connector_id: str, config: dict):
        self.tenant_id = tenant_id
        self.connector_id = connector_id
        self.config = config
    
    @abstractmethod
    async def get_oauth_url(self) -> str:
        """Generate OAuth2 authorization URL."""
        raise NotImplementedError
    
    @abstractmethod
    async def handle_oauth_callback(self, code: str, state: Optional[str] = None) -> dict:
        """Exchange authorization code for tokens."""
        raise NotImplementedError
    
    @abstractmethod
    async def sync(self) -> dict:
        """Sync documents from source."""
        raise NotImplementedError
    
    @abstractmethod
    async def get_documents(self) -> List[dict]:
        """List documents from source."""
        raise NotImplementedError
    
    @abstractmethod
    async def download_document(self, source_id: str) -> bytes:
        """Download raw document."""
        raise NotImplementedError
    
    @abstractmethod
    async def get_permissions(self, source_id: str) -> dict:
        """Get document permissions from source."""
        raise NotImplementedError
    
    def emit_event(self, event_type: str, data: dict):
        """
        Emitir evento para procesamiento asíncrono.
        
        Args:
            event_type: Tipo de evento ('DOCUMENT_CREATED', 'DOCUMENT_UPDATED', 'DOCUMENT_DELETED')
            data: Datos del evento (debe incluir tenant_id, connector_id, etc.)
        """
        from backend.src.events.event_emitter import event_emitter
        import asyncio
        
        # Asegurar que data incluye información necesaria
        event_data = {
            'tenant_id': self.tenant_id,
            'connector_id': self.connector_id,
            **data
        }
        
        # Emitir evento de forma asíncrona (no bloquea)
        try:
            # Si ya hay un loop corriendo, usar create_task
            loop = asyncio.get_event_loop()
            if loop.is_running():
                asyncio.create_task(event_emitter.emit(event_type, event_data))
            else:
                loop.run_until_complete(event_emitter.emit(event_type, event_data))
        except RuntimeError:
            # Si no hay loop, crear uno nuevo
            asyncio.run(event_emitter.emit(event_type, event_data))
    
    @staticmethod
    def calculate_content_hash(content: bytes) -> str:
        """Calculate SHA256 hash of content."""
        return hashlib.sha256(content).hexdigest()

