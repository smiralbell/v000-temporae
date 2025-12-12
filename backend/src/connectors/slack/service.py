"""Slack connector service."""
from typing import List, Dict, Any, Optional
from urllib.parse import urlencode
import httpx
from datetime import datetime, timedelta

from backend.src.connectors.base import BaseConnector
from backend.src.config import settings
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


class SlackService(BaseConnector):
    """Slack connector service implementation."""
    
    def __init__(self, tenant_id: str, connector_id: str, config: dict):
        super().__init__(tenant_id, connector_id, config)
        self.client_id = config.get('client_id') or settings.slack_client_id
        self.client_secret = config.get('client_secret') or settings.slack_client_secret
        self.redirect_uri = config.get('redirect_uri') or settings.slack_redirect_uri
        self.credentials = None  # Loaded from DB
        self.api_base = 'https://slack.com/api'
    
    async def get_oauth_url(self, state: Optional[str] = None) -> str:
        """
        Generate Slack OAuth2 authorization URL.
        
        Args:
            state: State token for CSRF protection
        
        Returns:
            OAuth2 authorization URL
        """
        if not self.client_id:
            raise ValueError("Slack Client ID not configured")
        
        if not self.redirect_uri:
            raise ValueError("Slack Redirect URI not configured")
        
        # Scopes necesarios para Slack
        scopes = [
            'files:read',      # Leer archivos compartidos
            'channels:read',   # Leer canales públicos
            'groups:read',     # Leer canales privados
            'im:read',         # Leer mensajes directos
            'mpim:read'        # Leer mensajes de grupo directo
        ]
        
        params = {
            'client_id': self.client_id,
            'redirect_uri': self.redirect_uri,
            'scope': ','.join(scopes),
            'user_scope': '',  # Slack v2 OAuth puede usar user_scope
        }
        
        if state:
            params['state'] = state
        
        # URL de autorización de Slack OAuth2 v2
        auth_url = f"https://slack.com/oauth/v2/authorize?{urlencode(params)}"
        
        logger.info(
            f"[Slack] Generated OAuth URL for connector {self.connector_id}",
            extra={
                "connector_id": self.connector_id,
                "redirect_uri": self.redirect_uri,
                "has_state": bool(state),
                "scopes": scopes
            }
        )
        
        return auth_url
    
    async def handle_oauth_callback(self, code: str, state: Optional[str] = None) -> dict:
        """
        Exchange authorization code for tokens.
        
        Args:
            code: Authorization code
            state: State token (optional, already validated)
        
        Returns:
            Dict with tokens and workspace info
        """
        if not self.client_id or not self.client_secret:
            raise ValueError("Slack credentials not configured")
        
        if not self.redirect_uri:
            raise ValueError("Slack Redirect URI not configured")
        
        logger.info(
            f"[Slack] Exchanging code for tokens",
            extra={
                "connector_id": self.connector_id,
                "code_length": len(code),
                "has_state": bool(state),
                "redirect_uri": self.redirect_uri
            }
        )
        
        # Slack OAuth2 v2 token exchange
        async with httpx.AsyncClient() as client:
            response = await client.post(
                'https://slack.com/api/oauth.v2.access',
                data={
                    'client_id': self.client_id,
                    'client_secret': self.client_secret,
                    'code': code,
                    'redirect_uri': self.redirect_uri
                },
                headers={
                    'Content-Type': 'application/x-www-form-urlencoded'
                }
            )
            
            # Slack puede retornar 200 incluso con errores, verificar 'ok' en JSON
            response_data = response.json()
            
            if not response_data.get('ok', False):
                error = response_data.get('error', 'unknown_error')
                logger.error(
                    f"[Slack] Token exchange failed: {error}",
                    extra={
                        "connector_id": self.connector_id,
                        "error": error,
                        "response": response_data
                    }
                )
                raise ValueError(f"Slack OAuth error: {error}")
            
            # Extraer tokens y información del workspace
            tokens = {
                'access_token': response_data.get('access_token'),
                'token_type': 'Bearer',
                'scope': response_data.get('scope', ''),
                'bot_user_id': response_data.get('bot_user_id'),
                'app_id': response_data.get('app_id'),
                'team': response_data.get('team', {}),
                'authed_user': response_data.get('authed_user', {}),
            }
            
            # Slack v2 puede retornar refresh_token en algunos casos
            if 'refresh_token' in response_data:
                tokens['refresh_token'] = response_data['refresh_token']
            
            # Slack tokens no expiran por defecto, pero podemos usar expires_in si está presente
            if 'expires_in' in response_data:
                tokens['expires_in'] = response_data['expires_in']
            else:
                # Slack tokens son permanentes por defecto, pero usamos 90 días como referencia
                tokens['expires_in'] = 90 * 24 * 3600  # 90 días en segundos
            
            logger.info(
                f"[Slack] Token exchange successful",
                extra={
                    "connector_id": self.connector_id,
                    "response_status": response.status_code,
                    "has_access_token": 'access_token' in tokens,
                    "has_bot_user_id": 'bot_user_id' in tokens,
                    "team_id": tokens.get('team', {}).get('id'),
                    "team_name": tokens.get('team', {}).get('name')
                }
            )
            
            return tokens
    
    async def sync(self, sync_type: str = 'incremental') -> dict:
        """
        Sync documents from Slack.
        
        Args:
            sync_type: 'full' or 'incremental'
        
        Returns:
            Dict with sync results
        """
        if not self.credentials:
            raise ValueError("Slack not authenticated. Complete OAuth flow first.")
        
        logger.info(
            f"[Slack] Starting sync: {sync_type}",
            extra={
                "connector_id": self.connector_id,
                "sync_type": sync_type
            }
        )
        
        # TODO: Implementar sincronización completa
        # Por ahora retornamos estructura básica
        return {
            'status': 'success',
            'sync_type': sync_type,
            'documents_synced': 0,
            'message': 'Slack sync not yet fully implemented'
        }
    
    async def get_documents(self) -> List[dict]:
        """
        List documents from Slack.
        
        Returns:
            List of document metadata
        """
        if not self.credentials:
            raise ValueError("Slack not authenticated. Complete OAuth flow first.")
        
        # TODO: Implementar listado de documentos
        # Esto incluiría:
        # - Archivos compartidos en canales
        # - Mensajes con contenido relevante
        # - Adjuntos
        
        return []
    
    async def download_document(self, source_id: str) -> bytes:
        """
        Download document from Slack.
        
        Args:
            source_id: Slack file ID or message ID
        
        Returns:
            Document bytes
        """
        if not self.credentials:
            raise ValueError("Slack not authenticated. Complete OAuth flow first.")
        
        # TODO: Implementar descarga de documentos
        # Usar Slack Files API: https://api.slack.com/methods/files.info
        
        raise NotImplementedError("Slack document download not yet implemented")
    
    async def get_permissions(self, source_id: str) -> dict:
        """
        Get document permissions from Slack.
        
        Args:
            source_id: Slack file ID or message ID
        
        Returns:
            Dict with permissions info
        """
        if not self.credentials:
            raise ValueError("Slack not authenticated. Complete OAuth flow first.")
        
        # TODO: Implementar obtención de permisos
        # Slack tiene permisos basados en canales y workspace
        
        return {
            'read': True,
            'write': False,
            'share': False
        }
