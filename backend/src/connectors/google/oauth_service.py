"""
OAuth service para conectores de Google (Gmail, Calendar, Drive).
Proporciona métodos comunes para OAuth de Google Workspace.
"""
from typing import Optional
from urllib.parse import urlencode
import httpx
from datetime import datetime, timedelta

from backend.src.connectors.base import BaseConnector
from backend.src.config import settings
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


class GoogleOAuthService(BaseConnector):
    """
    Servicio base para OAuth de Google Workspace.
    Proporciona métodos comunes para Drive, Gmail, Calendar, etc.
    """
    
    # Scopes por tipo de conector
    SCOPES = {
        'google_drive': 'https://www.googleapis.com/auth/drive.readonly',
        'gmail': 'https://www.googleapis.com/auth/gmail.readonly',
        'google_calendar': 'https://www.googleapis.com/auth/calendar.readonly'
    }
    
    def __init__(self, tenant_id: str, connector_id: str, config: dict):
        super().__init__(tenant_id, connector_id, config)
        self.client_id = config.get('client_id') or settings.google_client_id
        self.client_secret = config.get('client_secret') or settings.google_client_secret
        self.redirect_uri = config.get('redirect_uri') or settings.google_redirect_uri
        self.credentials = None
    
    def _get_scope(self, connector_type: str) -> str:
        """Obtener scope OAuth según tipo de conector."""
        return self.SCOPES.get(connector_type, self.SCOPES['google_drive'])
    
    async def get_oauth_url(self, state: Optional[str] = None, connector_type: str = 'google_drive') -> str:
        """
        Generar URL de autorización OAuth2 de Google.
        
        Args:
            state: State token para CSRF protection
            connector_type: Tipo de conector para determinar scope
        
        Returns:
            URL de autorización OAuth2
        """
        if not self.client_id:
            raise ValueError("Google Client ID no configurado")
        
        if not self.redirect_uri:
            raise ValueError("Google Redirect URI no configurado")
        
        # Obtener scope según tipo de conector
        scope = self._get_scope(connector_type)
        
        params = {
            'client_id': self.client_id,
            'redirect_uri': self.redirect_uri,
            'response_type': 'code',
            'scope': scope,
            'access_type': 'offline',  # Necesario para obtener refresh_token
            'prompt': 'consent'  # Forzar consent para obtener refresh_token
        }
        
        if state:
            params['state'] = state
        
        return f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}"
    
    async def handle_oauth_callback(self, code: str, state: Optional[str] = None) -> dict:
        """
        Intercambiar código de autorización por tokens.
        
        Args:
            code: Código de autorización OAuth2
            state: State token (opcional, para validación)
        
        Returns:
            Dict con access_token, refresh_token, expires_at, etc.
        """
        if not self.client_id or not self.client_secret:
            raise ValueError("Google OAuth credentials no configurados")
        
        token_url = "https://oauth2.googleapis.com/token"
        
        data = {
            'client_id': self.client_id,
            'client_secret': self.client_secret,
            'code': code,
            'grant_type': 'authorization_code',
            'redirect_uri': self.redirect_uri
        }
        
        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(token_url, data=data)
                response.raise_for_status()
                token_data = response.json()
                
                # Calcular expires_at
                expires_in = token_data.get('expires_in', 3600)
                expires_at = datetime.utcnow() + timedelta(seconds=expires_in)
                
                return {
                    'access_token': token_data.get('access_token'),
                    'refresh_token': token_data.get('refresh_token'),
                    'expires_at': expires_at.isoformat(),
                    'expires_in': expires_in,
                    'token_type': token_data.get('token_type', 'Bearer'),
                    'scope': token_data.get('scope', '')
                }
            except httpx.HTTPStatusError as e:
                logger.error(f"Error exchanging OAuth code: {e.response.text}")
                raise ValueError(f"Error exchanging OAuth code: {e.response.text}")
            except Exception as e:
                logger.error(f"Unexpected error in OAuth callback: {e}", exc_info=True)
                raise
    
    # Métodos abstractos requeridos por BaseConnector (stubs para OAuth)
    async def sync(self) -> dict:
        """Sync no implementado en OAuth service - usar connector específico."""
        raise NotImplementedError("Use connector-specific sync method")
    
    async def get_documents(self) -> list:
        """get_documents no implementado en OAuth service - usar connector específico."""
        raise NotImplementedError("Use connector-specific get_documents method")
    
    async def download_document(self, source_id: str) -> bytes:
        """download_document no implementado en OAuth service - usar connector específico."""
        raise NotImplementedError("Use connector-specific download_document method")
    
    async def get_permissions(self, source_id: str) -> dict:
        """get_permissions no implementado en OAuth service - usar connector específico."""
        raise NotImplementedError("Use connector-specific get_permissions method")


class GoogleDriveOAuthService(GoogleOAuthService):
    """OAuth service específico para Google Drive."""
    
    async def get_oauth_url(self, state: Optional[str] = None) -> str:
        return await super().get_oauth_url(state, 'google_drive')


class GmailOAuthService(GoogleOAuthService):
    """OAuth service específico para Gmail."""
    
    async def get_oauth_url(self, state: Optional[str] = None) -> str:
        return await super().get_oauth_url(state, 'gmail')


class GoogleCalendarOAuthService(GoogleOAuthService):
    """OAuth service específico para Google Calendar."""
    
    async def get_oauth_url(self, state: Optional[str] = None) -> str:
        return await super().get_oauth_url(state, 'google_calendar')
