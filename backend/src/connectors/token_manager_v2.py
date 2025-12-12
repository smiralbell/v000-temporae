"""Token Manager robusto siguiendo patr?n PipesHub AI."""
from typing import Optional, Dict, Any
from datetime import datetime, timedelta
import logging

from backend.src.auth.token_encryption import decrypt_token, encrypt_token
from backend.src.config import settings

logger = logging.getLogger(__name__)


class TokenManagerV2:
    """
    Gestor robusto de tokens OAuth siguiendo patr?n PipesHub.
    
    M?todos principales:
    - validate_token: Validar token y verificar expiraci?n
    - refresh_token: Refrescar token si est? expirado
    - save_token: Guardar token en BD
    - load_token: Cargar token desde BD
    - is_expired: Verificar si token est? expirado
    """
    
    @staticmethod
    def load_token(connector_db) -> Optional[Dict[str, Any]]:
        """
        Cargar y desencriptar token desde BD.
        
        Args:
            connector_db: Registro del conector en BD
        
        Returns:
            Dict con tokens desencriptados o None si no hay token
        """
        if not connector_db:
            logger.error("load_token: connector_db is None")
            return None
            
        if not connector_db.oauth_token:
            logger.error(
                f"load_token: oauth_token is None for connector {connector_db.type}",
                extra={
                    "connector_id": str(connector_db.id),
                    "connector_type": connector_db.type,
                    "is_active": connector_db.is_active
                }
            )
            return None
        
        try:
            oauth_token = connector_db.oauth_token
            
            logger.debug(
                f"load_token: oauth_token keys for connector {connector_db.type}",
                extra={
                    "connector_id": str(connector_db.id),
                    "oauth_token_keys": list(oauth_token.keys()) if oauth_token else []
                }
            )
            
            # Desencriptar access_token
            access_token_encrypted = oauth_token.get('access_token')
            if not access_token_encrypted:
                logger.error(
                    f"load_token: access_token missing in oauth_token for connector {connector_db.type}",
                    extra={
                        "connector_id": str(connector_db.id),
                        "oauth_token_keys": list(oauth_token.keys())
                    }
                )
                return None
            
            try:
                access_token = decrypt_token(access_token_encrypted)
            except Exception as e:
                logger.error(
                    f"load_token: Failed to decrypt access_token for connector {connector_db.type}: {e}",
                    exc_info=True,
                    extra={"connector_id": str(connector_db.id)}
                )
                return None
            
            # Desencriptar refresh_token si existe
            refresh_token = None
            refresh_token_encrypted = oauth_token.get('refresh_token')
            if refresh_token_encrypted:
                try:
                    refresh_token = decrypt_token(refresh_token_encrypted)
                except Exception as e:
                    logger.warning(f"Failed to decrypt refresh_token: {e}")
            
            result = {
                'access_token': access_token,
                'refresh_token': refresh_token,
                'expires_at': oauth_token.get('expires_at'),
                'token_type': oauth_token.get('token_type', 'Bearer')
            }
            
            logger.debug(
                f"Token loaded for connector {connector_db.type}",
                extra={
                    "connector_id": str(connector_db.id),
                    "has_access_token": bool(access_token),
                    "has_refresh_token": bool(refresh_token),
                    "expires_at": result.get('expires_at')
                }
            )
            
            return result
            
        except Exception as e:
            logger.error(
                f"Error loading token for connector {connector_db.type}: {e}",
                exc_info=True,
                extra={"connector_id": str(connector_db.id) if connector_db else None}
            )
            return None
    
    @staticmethod
    def is_expired(expires_at_str: Optional[str], buffer_seconds: int = 300) -> bool:
        """
        Verificar si token est? expirado o por expirar.
        
        Args:
            expires_at_str: Fecha de expiraci?n en formato ISO
            buffer_seconds: Segundos de buffer antes de considerar expirado (default 5 min)
        
        Returns:
            True si est? expirado o por expirar, False si es v?lido
        """
        if not expires_at_str:
            # Sin expires_at, asumir v?lido (Notion no expira)
            return False
        
        try:
            expires_at = datetime.fromisoformat(expires_at_str.replace('Z', '+00:00'))
            now = datetime.utcnow()
            time_until_expiry = (expires_at.replace(tzinfo=None) - now).total_seconds()
            
            is_expired = time_until_expiry < buffer_seconds
            
            logger.debug(
                f"Token expiration check",
                extra={
                    "expires_at": expires_at_str,
                    "time_until_expiry_seconds": time_until_expiry,
                    "buffer_seconds": buffer_seconds,
                    "is_expired": is_expired
                }
            )
            
            return is_expired
            
        except Exception as e:
            logger.warning(f"Error parsing expires_at '{expires_at_str}': {e}, assuming valid")
            return False
    
    @staticmethod
    async def validate_token(
        connector_db,
        connector_type: str
    ) -> Dict[str, Any]:
        """
        Validar token completo: cargar, verificar expiraci?n, determinar si necesita refresh.
        
        Args:
            connector_db: Registro del conector en BD
            connector_type: Tipo de conector ('notion', 'google_drive', etc.)
        
        Returns:
            Dict con:
            - valid: bool
            - needs_refresh: bool
            - token_data: dict con tokens desencriptados
            - error: str si hay error
        """
        logger.info(
            f"Validating token for connector {connector_type}",
            extra={"connector_id": str(connector_db.id), "connector_type": connector_type}
        )
        
        # Cargar token
        token_data = TokenManagerV2.load_token(connector_db)
        if not token_data:
            logger.error(
                f"validate_token: Failed to load token for connector {connector_type}",
                extra={
                    "connector_id": str(connector_db.id),
                    "connector_type": connector_type,
                    "has_oauth_token": bool(connector_db.oauth_token),
                    "oauth_token_is_none": connector_db.oauth_token is None
                }
            )
            return {
                "valid": False,
                "needs_refresh": False,
                "token_data": None,
                "error": "No token found in database"
            }
        
        # Log detallado del token cargado
        logger.info(
            f"validate_token: Token loaded for connector {connector_type}",
            extra={
                "connector_id": str(connector_db.id),
                "has_access_token": bool(token_data.get('access_token')),
                "has_refresh_token": bool(token_data.get('refresh_token')),
                "expires_at": token_data.get('expires_at'),
                "token_type": token_data.get('token_type')
            }
        )
        
        # Para Notion, validaci?n simplificada: solo necesita access_token
        if connector_type == 'notion':
            has_access_token = bool(token_data.get('access_token'))
            if not has_access_token:
                logger.error(
                    f"validate_token: Notion connector missing access_token",
                    extra={
                        "connector_id": str(connector_db.id),
                        "token_data_keys": list(token_data.keys())
                    }
                )
                return {
                    "valid": False,
                    "needs_refresh": False,
                    "token_data": token_data,
                    "error": "Notion connector missing access_token"
                }
            
            logger.info(
                f"validate_token: Notion connector - access_token present, token is valid",
                extra={"connector_id": str(connector_db.id)}
            )
            return {
                "valid": True,
                "needs_refresh": False,
                "token_data": token_data,
                "error": None
            }
        
        # Verificar expiraci?n para otros conectores
        expires_at_str = token_data.get('expires_at')
        expired = TokenManagerV2.is_expired(expires_at_str)
        
        # Si est? expirado, verificar si hay refresh_token
        if expired:
            if token_data.get('refresh_token'):
                logger.info(f"Token expired but refresh_token available, needs refresh")
                return {
                    "valid": False,
                    "needs_refresh": True,
                    "token_data": token_data,
                    "error": "Token expired, refresh available"
                }
            else:
                logger.error(f"Token expired and no refresh_token available")
                return {
                    "valid": False,
                    "needs_refresh": False,
                    "token_data": token_data,
                    "error": "Token expired and no refresh_token"
                }
        
        # Token v?lido
        logger.info(f"Token is valid for connector {connector_type}")
        return {
            "valid": True,
            "needs_refresh": False,
            "token_data": token_data,
            "error": None
        }
    
    @staticmethod
    async def refresh_token(
        connector_instance,
        refresh_token: str,
        connector_type: str
    ) -> Optional[Dict[str, Any]]:
        """
        Refrescar access token usando refresh_token.
        
        Args:
            connector_instance: Instancia del conector (puede o no tener client_id/client_secret)
            refresh_token: Refresh token
            connector_type: Tipo de conector
        
        Returns:
            Nuevos tokens o None si falla
        """
        import httpx
        
        # Notion no tiene refresh tokens
        if connector_type == 'notion':
            logger.warning("Notion does not support token refresh")
            return None
        
        logger.info(f"Refreshing token for connector {connector_type}")
        
        try:
            # Determinar endpoint seg?n tipo de conector
            # Todos los conectores de Google Workspace (drive, gmail, calendar) usan el mismo endpoint de refresh
            if connector_type in ('google_drive', 'gmail', 'google_calendar'):
                refresh_url = 'https://oauth2.googleapis.com/token'
            else:
                logger.error(f"Unknown connector type for refresh: {connector_type}")
                return None
            
            # Obtener client_id y client_secret:
            # 1) intentar leerlos de la instancia (por si el conector los expone)
            # 2) fallback a settings.* configurados en el backend
            client_id = getattr(connector_instance, 'client_id', None) or settings.google_client_id
            client_secret = getattr(connector_instance, 'client_secret', None) or settings.google_client_secret
            
            if not client_id or not client_secret:
                logger.error(
                    "Missing Google OAuth client_id/client_secret for token refresh",
                    extra={
                        "connector_type": connector_type,
                        "has_instance_client_id": bool(getattr(connector_instance, 'client_id', None)),
                        "has_instance_client_secret": bool(getattr(connector_instance, 'client_secret', None)),
                        "has_settings_client_id": bool(settings.google_client_id),
                        "has_settings_client_secret": bool(settings.google_client_secret),
                    },
                )
                return None
            
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    refresh_url,
                    data={
                        'client_id': client_id,
                        'client_secret': client_secret,
                        'refresh_token': refresh_token,
                        'grant_type': 'refresh_token',
                    },
                    timeout=30.0,
                )
                
                if response.status_code != 200:
                    logger.error(
                        f"Token refresh failed: {response.status_code} - {response.text}",
                        extra={"connector_type": connector_type},
                    )
                    return None
                
                response.raise_for_status()
                tokens = response.json()
                
                # Calcular expires_at
                expires_in = tokens.get('expires_in', 3600)
                expires_at = datetime.utcnow() + timedelta(seconds=expires_in)
                
                result = {
                    'access_token': tokens['access_token'],
                    'refresh_token': tokens.get('refresh_token', refresh_token),  # Mantener anterior si no viene nuevo
                    'expires_in': expires_in,
                    'expires_at': expires_at.isoformat(),
                    'token_type': tokens.get('token_type', 'Bearer'),
                }
                
                logger.info(f"Token refreshed successfully for connector {connector_type}")
                return result
                
        except httpx.HTTPStatusError as e:
            logger.error(
                f"HTTP error refreshing token: {e.response.status_code} - {e.response.text}",
                exc_info=True,
            )
            return None
        except Exception as e:
            logger.error(f"Error refreshing token: {e}", exc_info=True)
            return None
    
    @staticmethod
    async def save_token(
        db_session,
        connector_db,
        access_token: str,
        refresh_token: Optional[str],
        expires_at: datetime,
        token_type: str = "Bearer"
    ) -> bool:
        """
        Guardar token encriptado en BD.
        
        Args:
            db_session: Sesi?n de BD
            connector_db: Registro del conector
            access_token: Access token (sin encriptar)
            refresh_token: Refresh token (sin encriptar, opcional)
            expires_at: Fecha de expiraci?n
            token_type: Tipo de token (default: Bearer)
        
        Returns:
            True si se guard? correctamente, False si fall?
        """
        try:
            logger.info(
                f"Saving token to database for connector {connector_db.type}",
                extra={
                    "connector_id": str(connector_db.id),
                    "has_access_token": bool(access_token),
                    "has_refresh_token": bool(refresh_token),
                    "expires_at": expires_at.isoformat(),
                    "token_type": token_type
                }
            )
            
            # Encriptar tokens
            encrypted_access_token = encrypt_token(access_token)
            encrypted_refresh_token = None
            if refresh_token:
                encrypted_refresh_token = encrypt_token(refresh_token)
            
            # Guardar en BD
            connector_db.oauth_token = {
                'access_token': encrypted_access_token,
                'refresh_token': encrypted_refresh_token,
                'expires_at': expires_at.isoformat(),
                'token_type': token_type
            }
            
            await db_session.commit()
            await db_session.refresh(connector_db)
            
            # Verificar guardado
            saved_token = connector_db.oauth_token
            if not saved_token or not saved_token.get('access_token'):
                logger.error(f"Token not saved correctly - oauth_token is None or missing access_token")
                return False
            
            logger.info(
                f"Token saved successfully for connector {connector_db.type}",
                extra={
                    "connector_id": str(connector_db.id),
                    "saved_has_access_token": bool(saved_token.get('access_token')),
                    "saved_has_refresh_token": bool(saved_token.get('refresh_token')),
                    "saved_expires_at": saved_token.get('expires_at'),
                    "saved_token_type": saved_token.get('token_type')
                }
            )
            
            return True
            
        except Exception as e:
            logger.error(
                f"Error saving token: {e}",
                exc_info=True,
                extra={"connector_id": str(connector_db.id) if connector_db else None}
            )
            await db_session.rollback()
            return False
    
    @staticmethod
    async def ensure_valid_token(
        connector_instance,
        connector_db,
        db_session
    ) -> bool:
        """
        Asegurar que el token es v?lido, refresc?ndolo si es necesario.
        M?todo principal que combina validate + refresh + save.
        
        Args:
            connector_instance: Instancia del conector
            connector_db: Registro del conector en BD
            db_session: Sesi?n de BD
        
        Returns:
            True si el token es v?lido, False si no se pudo validar/refrescar
        """
        connector_type = connector_db.type
        
        logger.info(
            f"Ensuring valid token for connector {connector_type}",
            extra={"connector_id": str(connector_db.id)}
        )
        
        # Validar token
        validation = await TokenManagerV2.validate_token(connector_db, connector_type)
        
        if validation["valid"]:
            # Token v?lido, cargar en instancia
            token_data = validation["token_data"]
            connector_instance.credentials = {
                'access_token': token_data['access_token'],
                'refresh_token': token_data.get('refresh_token'),
                'expires_at': token_data.get('expires_at')
            }
            return True
        
        # Token no v?lido
        if not validation["needs_refresh"]:
            logger.error(
                f"Token invalid and cannot be refreshed: {validation.get('error')}",
                extra={"connector_id": str(connector_db.id)}
            )
            return False
        
        # Intentar refrescar
        token_data = validation["token_data"]
        refresh_token = token_data.get('refresh_token')
        if not refresh_token:
            logger.error(f"No refresh_token available for connector {connector_type}")
            return False
        
        new_tokens = await TokenManagerV2.refresh_token(
            connector_instance,
            refresh_token,
            connector_type
        )
        
        if not new_tokens:
            logger.error(f"Failed to refresh token for connector {connector_type}")
            return False
        
        # Guardar nuevo token
        expires_at = datetime.fromisoformat(new_tokens['expires_at'].replace('Z', '+00:00'))
        saved = await TokenManagerV2.save_token(
            db_session,
            connector_db,
            new_tokens['access_token'],
            new_tokens.get('refresh_token'),
            expires_at.replace(tzinfo=None),
            new_tokens.get('token_type', 'Bearer')
        )
        
        if not saved:
            logger.error(f"Failed to save refreshed token for connector {connector_type}")
            return False
        
        # Cargar en instancia
        connector_instance.credentials = {
            'access_token': new_tokens['access_token'],
            'refresh_token': new_tokens.get('refresh_token'),
            'expires_at': new_tokens['expires_at']
        }
        
        logger.info(f"Token validated and refreshed successfully for connector {connector_type}")
        return True

