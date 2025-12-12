"""Notion connector service."""
from typing import List, Dict, Any, Optional
from urllib.parse import urlencode
import httpx
from datetime import datetime, timedelta

from backend.src.connectors.base import BaseConnector
from backend.src.config import settings
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


class NotionService(BaseConnector):
    """Notion connector service implementation."""
    
    def __init__(self, tenant_id: str, connector_id: str, config: dict):
        super().__init__(tenant_id, connector_id, config)
        self.client_id = config.get('client_id') or settings.notion_client_id
        self.client_secret = config.get('client_secret') or settings.notion_client_secret
        self.redirect_uri = config.get('redirect_uri') or settings.notion_redirect_uri
        self.credentials = None  # Loaded from DB
        self.api_base = 'https://api.notion.com/v1'
    
    async def get_oauth_url(self, state: Optional[str] = None) -> str:
        """
        Generate Notion OAuth2 authorization URL.
        
        Args:
            state: State token for CSRF protection
        
        Returns:
            OAuth2 authorization URL
        """
        if not self.client_id:
            raise ValueError("Notion Client ID not configured")
        
        if not self.redirect_uri:
            raise ValueError("Notion Redirect URI not configured")
        
        params = {
            'client_id': self.client_id,
            'redirect_uri': self.redirect_uri,
            'response_type': 'code',
            'owner': 'user'
        }
        
        if state:
            params['state'] = state
        
        # URL de autorización de Notion
        auth_url = f"https://api.notion.com/v1/oauth/authorize?{urlencode(params)}"
        logger.info(f"[Notion] Generated OAuth URL for connector {self.connector_id}")
        return auth_url
    
    async def handle_oauth_callback(self, code: str, state: Optional[str] = None) -> dict:
        """
        Exchange authorization code for tokens.
        
        Args:
            code: Authorization code
            state: State token (optional, already validated)
        
        Returns:
            Dict with tokens
        """
        if not self.client_id or not self.client_secret:
            raise ValueError("Notion credentials not configured")
        
        logger.info(
            f"[Notion] Exchanging code for tokens",
            extra={
                "connector_id": self.connector_id,
                "code_length": len(code),
                "has_state": bool(state),
                "redirect_uri": self.redirect_uri
            }
        )
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                'https://api.notion.com/v1/oauth/token',
                data={
                    'grant_type': 'authorization_code',
                    'code': code,
                    'redirect_uri': self.redirect_uri
                },
                auth=(self.client_id, self.client_secret)
            )
            response.raise_for_status()
            tokens = response.json()
            
            logger.info(
                f"[Notion] Token exchange successful",
                extra={
                    "connector_id": self.connector_id,
                    "response_status": response.status_code,
                    "has_access_token": 'access_token' in tokens,
                    "has_bot_id": 'bot_id' in tokens,
                    "has_workspace_id": 'workspace_id' in tokens,
                    "token_keys": list(tokens.keys())
                }
            )
            
            # Notion no devuelve expires_in, pero los tokens no expiran
            # Establecer una fecha de expiración muy lejana (10 años)
            expires_at = datetime.utcnow() + timedelta(days=3650)
            
            result = {
                'access_token': tokens['access_token'],
                'bot_id': tokens.get('bot_id'),
                'workspace_id': tokens.get('workspace_id'),
                'workspace_name': tokens.get('workspace_name'),
                'workspace_icon': tokens.get('workspace_icon'),
                'expires_at': expires_at.isoformat(),
                'token_type': 'Bearer'
            }
            
            logger.info(
                f"[Notion] Returning token data",
                extra={
                    "connector_id": self.connector_id,
                    "has_access_token": bool(result.get('access_token')),
                    "has_bot_id": bool(result.get('bot_id')),
                    "has_workspace_id": bool(result.get('workspace_id')),
                    "expires_at": result.get('expires_at'),
                    "token_type": result.get('token_type')
                }
            )
            
            return result
    
    async def sync(self, sync_type: str = 'incremental') -> dict:
        """
        Sync documents from Notion.
        
        Args:
            sync_type: 'full' or 'incremental'
        
        Returns:
            Dict with sync results
        """
        # TODO: Implementar sincronización completa
        # Por ahora retornar estructura básica
        logger.info(f"[Notion] Sync requested: {sync_type} for connector {self.connector_id}")
        return {
            'status': 'pending',
            'message': 'Notion sync not yet fully implemented',
            'documents_found': 0,
            'documents_created': 0,
            'documents_updated': 0,
            'documents_deleted': 0
        }
    
    async def get_documents(self) -> List[dict]:
        """
        List documents from Notion.
        
        Returns:
            List of document metadata
        """
        # TODO: Implementar listado de documentos
        logger.info(f"[Notion] get_documents called for connector {self.connector_id}")
        return []
    
    async def download_document(self, source_id: str) -> bytes:
        """
        Download document from Notion.
        
        Args:
            source_id: Notion page ID
        
        Returns:
            Document content as bytes (markdown format)
        """
        # TODO: Implementar descarga de documentos
        logger.info(f"[Notion] download_document called for page {source_id}")
        return b''
    
    async def get_permissions(self, source_id: str) -> dict:
        """
        Get document permissions from Notion.
        
        Args:
            source_id: Notion page ID
        
        Returns:
            Permissions dict
        """
        # Notion maneja permisos a nivel de workspace
        # Las páginas heredan permisos del workspace
        return {
            'users': [],
            'groups': [],
            'roles': []
        }
