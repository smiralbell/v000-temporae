"""Gestor de tokens OAuth - Refresh automático y actualización en BD."""
from typing import Optional, Dict, Any
from datetime import datetime, timedelta
import logging

logger = logging.getLogger(__name__)


class TokenManager:
    """Gestiona tokens OAuth con refresh automático."""
    
    @staticmethod
    async def ensure_valid_token(
        connector_instance,
        connector_db,
        db_session
    ) -> bool:
        """
        Asegurar que el token del conector es válido, refrescarlo si es necesario.
        
        Args:
            connector_instance: Instancia del conector
            connector_db: Registro del conector en BD
            db_session: Sesión de BD para actualizar tokens
        
        Returns:
            True si el token es válido, False si no se pudo refrescar
        """
        if not connector_db.oauth_token:
            logger.error(
                f"No oauth_token found in database for connector {connector_db.type}",
                extra={"connector_id": str(connector_db.id), "connector_type": connector_db.type}
            )
            return False
        
        from backend.src.auth.token_encryption import decrypt_token
        
        try:
            # Desencriptar tokens
            access_token = decrypt_token(connector_db.oauth_token.get('access_token', ''))
            refresh_token = decrypt_token(connector_db.oauth_token.get('refresh_token', '')) if connector_db.oauth_token.get('refresh_token') else None
            expires_at_str = connector_db.oauth_token.get('expires_at')
            
            # Cargar en instancia del conector
            connector_instance.credentials = {
                'access_token': access_token,
                'refresh_token': refresh_token,
                'expires_at': expires_at_str
            }
            
            # Verificar si expiró o está por expirar (menos de 5 minutos)
            if expires_at_str:
                try:
                    expires_at = datetime.fromisoformat(expires_at_str.replace('Z', '+00:00'))
                    time_until_expiry = (expires_at.replace(tzinfo=None) - datetime.utcnow()).total_seconds()
                    
                    logger.info(
                        f"Token expiration check for connector {connector_db.type}",
                        extra={
                            "connector_type": connector_db.type,
                            "expires_at": expires_at_str,
                            "time_until_expiry_seconds": time_until_expiry,
                            "has_refresh_token": bool(refresh_token)
                        }
                    )
                    
                    if time_until_expiry < 300:  # Menos de 5 minutos
                        # Refrescar token solo si hay refresh_token disponible
                        if refresh_token:
                            logger.info(f"Refreshing token for connector {connector_db.type}...")
                            new_tokens = await TokenManager.refresh_token(
                                connector_instance,
                                refresh_token
                            )
                            
                            if new_tokens:
                                # Actualizar en BD
                                from backend.src.auth.token_encryption import encrypt_token
                                connector_db.oauth_token = {
                                    'access_token': encrypt_token(new_tokens['access_token']),
                                    'refresh_token': encrypt_token(new_tokens.get('refresh_token', refresh_token)) if new_tokens.get('refresh_token') else connector_db.oauth_token.get('refresh_token'),
                                    'expires_at': new_tokens['expires_at'],
                                    'token_type': new_tokens.get('token_type', 'Bearer')
                                }
                                await db_session.commit()
                                
                                # Actualizar en instancia
                                connector_instance.credentials = {
                                    'access_token': new_tokens['access_token'],
                                    'refresh_token': new_tokens.get('refresh_token', refresh_token),
                                    'expires_at': new_tokens['expires_at']
                                }
                                
                                logger.info(f"Token refreshed successfully for connector {connector_db.type}")
                                return True
                            else:
                                logger.error(f"Failed to refresh token for connector {connector_db.type}")
                                return False
                        else:
                            # No hay refresh_token (normal para Notion)
                            # Para Notion, los tokens no expiran realmente, pero si expires_at está muy lejano, asumir válido
                            if connector_db.type == 'notion':
                                logger.info(f"Notion connector - no refresh token needed, token should be valid")
                                return True
                            else:
                                logger.warning(f"No refresh_token available for connector {connector_db.type}, token expired")
                                return False
                    else:
                        # Token aún válido
                        logger.info(f"Token still valid for connector {connector_db.type} ({time_until_expiry:.0f} seconds remaining)")
                        return True
                except Exception as e:
                    logger.warning(f"Error checking expiration for connector {connector_db.type}: {e}, assuming valid")
                    # Para Notion, si hay error parseando, asumir válido (tokens no expiran)
                    if connector_db.type == 'notion':
                        return True
                    return False
            else:
                # No hay expires_at
                # Para Notion, esto es normal (tokens no expiran)
                if connector_db.type == 'notion':
                    logger.info(f"Notion connector - no expires_at, assuming valid (tokens don't expire)")
                    return True
                else:
                    logger.warning(f"No expires_at for connector {connector_db.type}, assuming valid")
                    return True
                
        except Exception as e:
            logger.error(f"❌ Error en ensure_valid_token: {e}")
            return False
    
    @staticmethod
    async def refresh_token(
        connector_instance,
        refresh_token: str
    ) -> Optional[Dict[str, Any]]:
        """
        Refrescar access token usando refresh_token.
        
        Args:
            connector_instance: Instancia del conector
            refresh_token: Refresh token
        
        Returns:
            Nuevos tokens o None si falla
        """
        import httpx
        
        # Notion no tiene refresh tokens, retornar None
        connector_type = getattr(connector_instance, 'connector_type', None) or getattr(connector_instance, '__class__', {}).__name__.lower()
        if 'notion' in connector_type.lower():
            logger.warning(f"Notion does not support token refresh")
            return None
        
        try:
            # Determinar endpoint de refresh según el tipo de conector
            refresh_url = 'https://oauth2.googleapis.com/token'  # Default para Google
            
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    refresh_url,
                    data={
                        'client_id': connector_instance.client_id,
                        'client_secret': connector_instance.client_secret,
                        'refresh_token': refresh_token,
                        'grant_type': 'refresh_token'
                    }
                )
                response.raise_for_status()
                tokens = response.json()
                
                # Calcular expires_at
                expires_in = tokens.get('expires_in', 3600)
                expires_at = datetime.utcnow() + timedelta(seconds=expires_in)
                
                logger.info(f"Token refreshed successfully")
                
                return {
                    'access_token': tokens['access_token'],
                    'refresh_token': tokens.get('refresh_token', refresh_token),  # Mantener el anterior si no viene nuevo
                    'expires_in': expires_in,
                    'expires_at': expires_at.isoformat(),
                    'token_type': tokens.get('token_type', 'Bearer')
                }
        except Exception as e:
            logger.error(f"Error refreshing token: {e}", exc_info=True)
            return None

