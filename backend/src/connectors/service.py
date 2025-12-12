"""Connector service - Business logic for connectors."""
from typing import Dict, Any, Optional
from datetime import datetime, timedelta
import uuid
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from backend.src.connectors.repository import ConnectorRepository
from backend.src.connectors.factory import get_connector
# TokenManager legacy - usar TokenManagerV2 en su lugar
from backend.src.auth.oauth_state import generate_state_token, consume_state_token
from backend.src.auth.token_encryption import encrypt_token
from backend.src.database.models import Connector
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


class ConnectorService:
    """Service for connector operations following PipesHub AI pattern."""
    
    def __init__(self, db: AsyncSession):
        """
        Initialize connector service.
        
        Args:
            db: Database session
        """
        self.db = db
        self.repository = ConnectorRepository
    
    async def connect(
        self,
        tenant_id: uuid.UUID,
        connector_type: str,
        config: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Initiate OAuth connection flow (equivalent to PipesHub /connect).
        
        Args:
            tenant_id: Tenant ID
            connector_type: Type of connector (google_drive, slack, notion, etc.)
            config: Optional connector configuration
        
        Returns:
            Dict with connector_id, oauth_url, and state
        """
        logger.info(
            f"Starting OAuth connection for {connector_type} (tenant: {tenant_id})",
            extra={"connector_type": connector_type, "tenant_id": str(tenant_id)}
        )
        
        # Check if connector already exists and is active
        existing = await self.repository.get_by_type(
            self.db,
            tenant_id,
            connector_type,
            active_only=True
        )
        
        if existing:
            logger.info(
                f"Connector {connector_type} already exists and is active",
                extra={"connector_id": str(existing.id), "connector_type": connector_type}
            )
            return {
                'connector_id': str(existing.id),
                'oauth_url': None,
                'state': None,
                'message': f'Connector {connector_type} already connected'
            }
        
        # Create connector instance to validate credentials
        try:
            temp_connector = get_connector(
                connector_type,
                str(tenant_id),
                "temp",
                config or {}
            )
            
            # Validate credentials are configured
            if hasattr(temp_connector, 'client_id') and not temp_connector.client_id:
                raise ValueError(
                    f"Credentials for {connector_type} not configured. "
                    f"Please set {connector_type.upper().replace('_', '_')}_CLIENT_ID and "
                    f"{connector_type.upper().replace('_', '_')}_CLIENT_SECRET in .env"
                )
        except Exception as e:
            logger.error(f"Error validating connector credentials: {e}")
            raise ValueError(f"Invalid connector configuration: {str(e)}")
        
        # Create connector record
        connector = await self.repository.create(
            self.db,
            tenant_id,
            connector_type,
            name=f"{connector_type.replace('_', ' ').title()} Connector",
            config=config or {}
        )
        
        # Generate state token for CSRF protection
        state = generate_state_token(
            connector_id=str(connector.id),
            tenant_id=str(tenant_id),
            expires_in=600  # 10 minutes
        )
        
        # Save state in connector config
        await self.repository.update_config(
            self.db,
            connector.id,
            {'oauth_state': state}
        )
        
        # Get connector instance and generate OAuth URL
        connector_instance = get_connector(
            connector_type,
            str(tenant_id),
            str(connector.id),
            connector.config
        )
        
        oauth_url = await connector_instance.get_oauth_url()
        
        # Add state to URL if not included
        if 'state=' not in oauth_url:
            from urllib.parse import urlencode
            separator = '&' if '?' in oauth_url else '?'
            oauth_url = f"{oauth_url}{separator}state={state}"
        
        logger.info(
            f"Generated OAuth URL for {connector_type}",
            extra={
                "connector_id": str(connector.id),
                "connector_type": connector_type,
                "has_oauth_url": bool(oauth_url)
            }
        )
        
        return {
            'connector_id': str(connector.id),
            'oauth_url': oauth_url,
            'state': state,
            'message': f'OAuth flow initiated for {connector_type}'
        }
    
    async def callback(
        self,
        code: str,
        state: str,
        error: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Handle OAuth callback (equivalent to PipesHub /callback).
        
        Args:
            code: Authorization code from OAuth provider
            state: State token for CSRF validation
            error: Optional error from OAuth provider
        
        Returns:
            Dict with connection status
        """
        if error:
            logger.error(f"OAuth error received: {error}")
            raise ValueError(f"OAuth authorization error: {error}")
        
        if not code:
            raise ValueError("Authorization code required")
        
        if not state:
            raise ValueError("State token required for security")
        
        # Validate and consume state token
        state_data = consume_state_token(state)
        if not state_data:
            raise ValueError("Invalid or expired state token")
        
        connector_id = uuid.UUID(state_data['connector_id'])
        tenant_id = uuid.UUID(state_data['tenant_id'])
        
        # Get connector
        connector = await self.repository.get_by_id(self.db, connector_id, tenant_id)
        if not connector:
            raise ValueError(f"Connector {connector_id} not found")
        
        # Verify state matches (double validation)
        if connector.config.get('oauth_state') != state:
            raise ValueError("State token does not match connector")
        
        logger.info(
            f"Processing OAuth callback for connector {connector_id}",
            extra={"connector_id": str(connector_id), "connector_type": connector.type}
        )
        
        # Get connector instance
        connector_instance = get_connector(
            connector.type,
            str(tenant_id),
            str(connector_id),
            connector.config
        )
        
        # Exchange code for tokens
        logger.info(
            f"Exchanging code for tokens for connector {connector_id}",
            extra={"connector_id": str(connector_id), "connector_type": connector.type, "code_length": len(code)}
        )
        
        tokens = await connector_instance.handle_oauth_callback(code, state)
        
        logger.info(
            f"Token exchange response received for connector {connector_id}",
            extra={
                "connector_id": str(connector_id),
                "connector_type": connector.type,
                "has_access_token": 'access_token' in tokens if tokens else False,
                "has_refresh_token": 'refresh_token' in tokens if tokens else False,
                "has_expires_at": 'expires_at' in tokens if tokens else False,
                "token_keys": list(tokens.keys()) if tokens else []
            }
        )
        
        if not tokens or 'access_token' not in tokens:
            logger.error(
                f"Failed to obtain valid tokens for connector {connector_id}",
                extra={"connector_id": str(connector_id), "tokens_received": bool(tokens)}
            )
            raise ValueError("Failed to obtain valid tokens")
        
        # Calculate expiration - use expires_at from tokens if available, otherwise calculate from expires_in
        if 'expires_at' in tokens and tokens['expires_at']:
            # Notion returns expires_at directly as ISO string
            try:
                expires_at = datetime.fromisoformat(tokens['expires_at'].replace('Z', '+00:00'))
            except (ValueError, AttributeError):
                logger.warning(f"Invalid expires_at format from connector, calculating from expires_in")
                expires_in = tokens.get('expires_in', 3600)
                expires_at = datetime.utcnow() + timedelta(seconds=expires_in)
        else:
            # Calculate from expires_in (for providers like Google)
            expires_in = tokens.get('expires_in', 3600)
            expires_at = datetime.utcnow() + timedelta(seconds=expires_in)
        
        logger.info(
            f"Token expiration calculated for connector {connector_id}",
            extra={
                "connector_id": str(connector_id),
                "expires_at": expires_at.isoformat(),
                "expires_in_seconds": (expires_at - datetime.utcnow()).total_seconds() if expires_at else None
            }
        )
        
        # Usar TokenManagerV2 para guardar tokens
        from backend.src.connectors.token_manager_v2 import TokenManagerV2
        
        logger.info(
            f"Saving tokens to database for connector {connector_id}",
            extra={
                "connector_id": str(connector_id),
                "connector_type": connector.type,
                "has_access_token": bool(tokens.get('access_token')),
                "has_refresh_token": bool(tokens.get('refresh_token')),
                "expires_at": expires_at.isoformat(),
                "token_type": tokens.get('token_type', 'Bearer')
            }
        )
        
        # Guardar usando TokenManagerV2
        saved = await TokenManagerV2.save_token(
            self.db,
            connector,
            tokens['access_token'],  # Sin encriptar, TokenManagerV2 lo hace
            tokens.get('refresh_token'),
            expires_at,
            tokens.get('token_type', 'Bearer')
        )
        
        if not saved:
            logger.error(
                f"Failed to save tokens to database for connector {connector_id}",
                extra={"connector_id": str(connector_id)}
            )
            raise ValueError("Failed to save tokens to database")
        
        logger.info(
            f"Tokens successfully saved to database for connector {connector_id}",
            extra={"connector_id": str(connector_id)}
        )
        
        # Verificar guardado recargando desde BD
        await self.db.refresh(connector)
        reloaded_connector = await self.repository.get_by_id(self.db, connector_id, tenant_id)
        
        logger.info(
            f"Verifying token was saved correctly for connector {connector_id}",
            extra={
                "connector_id": str(connector_id),
                "reloaded_has_oauth_token": bool(reloaded_connector.oauth_token),
                "reloaded_oauth_token_keys": list(reloaded_connector.oauth_token.keys()) if reloaded_connector.oauth_token else []
            }
        )
        
        if not reloaded_connector.oauth_token:
            logger.error(f"CRITICAL: Token was not saved - oauth_token is None after reload")
            raise ValueError("Failed to save token - oauth_token is None after reload")
        
        if not reloaded_connector.oauth_token.get('access_token'):
            logger.error(f"CRITICAL: Token was not saved correctly - access_token missing after reload")
            raise ValueError("Failed to save token - access_token missing after reload")
        
        # Verificar guardado con diagnóstico
        from backend.src.connectors.oauth_diagnostics import OAuthDiagnostics
        diagnosis = await OAuthDiagnostics.diagnose_connector_oauth(
            self.db,
            str(connector_id),
            str(tenant_id)
        )
        
        if diagnosis.get("summary", {}).get("overall_status") != "OK":
            logger.warning(
                f"Token saved but diagnosis shows issues",
                extra={
                    "connector_id": str(connector_id),
                    "diagnosis": diagnosis
                }
            )
        else:
            logger.info(f"Token saved and verified successfully for connector {connector_id}")
        
        # Activate connector
        await self.repository.activate(self.db, connector_id)
        
        # Clean state from config
        config = connector.config.copy()
        config.pop('oauth_state', None)
        await self.repository.update_config(self.db, connector_id, config)
        
        logger.info(
            f"Successfully connected {connector.type}",
            extra={"connector_id": str(connector_id), "connector_type": connector.type}
        )
        
        return {
            'connector_id': str(connector_id),
            'status': 'connected',
            'message': f'Connector {connector.type} connected successfully',
            'connector_type': connector.type
        }
    
    async def disconnect(
        self,
        connector_id: uuid.UUID,
        tenant_id: uuid.UUID
    ) -> Dict[str, Any]:
        """
        Disconnect a connector (equivalent to PipesHub /disconnect).
        
        Args:
            connector_id: Connector ID
            tenant_id: Tenant ID for validation
        
        Returns:
            Dict with disconnection status
        """
        connector = await self.repository.get_by_id(self.db, connector_id, tenant_id)
        if not connector:
            raise ValueError(f"Connector {connector_id} not found")
        
        logger.info(
            f"Disconnecting {connector.type}",
            extra={"connector_id": str(connector_id), "connector_type": connector.type}
        )
        
        # Deactivate and clear tokens
        await self.repository.deactivate(self.db, connector_id)
        
        return {
            'connector_id': str(connector_id),
            'status': 'disconnected',
            'message': f'Connector {connector.type} disconnected successfully'
        }
    
    async def status(
        self,
        connector_id: uuid.UUID,
        tenant_id: uuid.UUID
    ) -> Dict[str, Any]:
        """
        Get connector status (equivalent to PipesHub /status).
        
        Args:
            connector_id: Connector ID
            tenant_id: Tenant ID for validation
        
        Returns:
            Dict with connector status
        """
        connector = await self.repository.get_by_id(self.db, connector_id, tenant_id)
        if not connector:
            raise ValueError(f"Connector {connector_id} not found")
        
        return await self.repository.get_status(self.db, connector_id)
    
    async def sync(
        self,
        connector_id: uuid.UUID,
        tenant_id: uuid.UUID,
        sync_type: str = 'full',
        max_results: Optional[int] = None  # ⚡ Límite configurable desde frontend
    ) -> Dict[str, Any]:
        """
        Sync connector documents (equivalent to PipesHub /sync).
        
        Args:
            connector_id: Connector ID
            tenant_id: Tenant ID for validation
            sync_type: 'full' or 'incremental'
        
        Returns:
            Dict with sync results
        """
        connector = await self.repository.get_by_id(self.db, connector_id, tenant_id)
        if not connector:
            raise ValueError(f"Connector {connector_id} not found")
        
        if not connector.is_active:
            raise ValueError(f"Connector {connector_id} is not active")
        
        logger.info(
            f"Starting {sync_type} sync for {connector.type}",
            extra={
                "connector_id": str(connector_id),
                "connector_type": connector.type,
                "sync_type": sync_type
            }
        )
        
        # Update sync status
        await self.repository.update_sync_status(self.db, connector_id, 'syncing')
        
        try:
            # Get connector instance
            connector_instance = get_connector(
                connector.type,
                str(tenant_id),
                str(connector_id),
                connector.config
            )
            
            # Ensure valid token (refresh if needed) - usar TokenManagerV2
            from backend.src.connectors.token_manager_v2 import TokenManagerV2
            
            logger.info(
                f"Validating token before sync for connector {connector.type}",
                extra={
                    "connector_id": str(connector_id),
                    "connector_type": connector.type,
                    "has_oauth_token": bool(connector.oauth_token)
                }
            )
            
            # Ejecutar diagnóstico antes de validar
            from backend.src.connectors.oauth_diagnostics import OAuthDiagnostics
            diagnosis = await OAuthDiagnostics.diagnose_connector_oauth(
                self.db,
                str(connector_id),
                str(tenant_id)
            )
            OAuthDiagnostics.log_diagnosis(diagnosis)
            
            token_valid = await TokenManagerV2.ensure_valid_token(
                connector_instance,
                connector,
                self.db
            )
            
            if not token_valid:
                # Log detallado antes de lanzar error
                oauth_token = connector.oauth_token
                token_data = None
                if oauth_token:
                    try:
                        from backend.src.auth.token_encryption import decrypt_token
                        access_token_encrypted = oauth_token.get('access_token')
                        if access_token_encrypted:
                            try:
                                token_data = {
                                    "has_access_token": True,
                                    "access_token_length": len(decrypt_token(access_token_encrypted))
                                }
                            except:
                                token_data = {"has_access_token": False, "decrypt_error": True}
                        else:
                            token_data = {"has_access_token": False}
                    except Exception as e:
                        token_data = {"error": str(e)}
                
                logger.error(
                    "OAUTH_VALIDATION_FAILED",
                    extra={
                        "connector_id": str(connector_id),
                        "connector_type": connector.type,
                        "is_notion": connector.type == "notion",
                        "oauth_token_is_none": oauth_token is None,
                        "oauth_token_keys": list(oauth_token.keys()) if oauth_token else [],
                        "has_access_token": token_data.get("has_access_token") if token_data else False,
                        "has_refresh_token": bool(oauth_token.get('refresh_token')) if oauth_token else False,
                        "expires_at": oauth_token.get('expires_at') if oauth_token else None,
                        "token_type": oauth_token.get('token_type') if oauth_token else None,
                        "diagnosis_summary": diagnosis.get("summary", {}),
                        "diagnosis_checks": diagnosis.get("checks", {})
                    }
                )
                raise ValueError("Failed to validate or refresh OAuth token")
            
            # Track sync start time
            sync_start_time = datetime.utcnow()
            
            # Guardar el tipo del connector antes de cualquier operación que pueda fallar
            connector_type = connector.type
            
            # Get connector provider instance using new factory
            from backend.src.connectors.connector_factory import get_connector_instance
            
            connector_provider = await get_connector_instance(
                connector_type,
                connector,
                self.db
            )
            
            # Execute sync using provider (pasar max_results si está disponible)
            result = await connector_provider.sync(
                sync_type=sync_type,
                max_results=max_results  # ⚡ Pasar límite configurable
            )
            
            # Calculate duration
            sync_end_time = datetime.utcnow()
            duration_ms = int((sync_end_time - sync_start_time).total_seconds() * 1000)
            
            # Use stats from result (already calculated by provider)
            # Create connector stats record using ConnectorStatsRepository
            from backend.src.repositories.connector_stats_repository import ConnectorStatsRepository
            
            stats = await ConnectorStatsRepository.create(
                self.db,
                connector_id,
                tenant_id,
                documents_found=result.get('documents_found', 0),
                documents_created=result.get('documents_created', 0),
                documents_updated=result.get('documents_updated', 0),
                documents_deleted=result.get('documents_deleted', 0),
                metadata_extracted=result.get('metadata_extracted', 0),
                signals_extracted=result.get('signals_extracted', 0),
                duration_ms=duration_ms
            )
            await self.db.commit()
            
            # Update connector status
            await self.repository.update_sync_status(
                self.db,
                connector_id,
                'idle',
                sync_end_time
            )
            
            logger.info(
                f"Sync completed: {result.get('documents_created', 0)} created, "
                f"{result.get('documents_updated', 0)} updated, {result.get('documents_deleted', 0)} deleted",
                extra={
                    "connector_id": str(connector_id),
                    "documents_created": result.get('documents_created', 0),
                    "documents_updated": result.get('documents_updated', 0),
                    "documents_deleted": result.get('documents_deleted', 0),
                    "duration_ms": duration_ms
                }
            )
            
            return {
                'status': 'completed',
                'connector_id': str(connector_id),
                'connector_type': connector.type,
                'sync_type': sync_type,
                'documents_found': result.get('documents_found', 0),
                'documents_created': result.get('documents_created', 0),
                'documents_updated': result.get('documents_updated', 0),
                'documents_deleted': result.get('documents_deleted', 0),
                'metadata_extracted': result.get('metadata_extracted', 0),
                'signals_extracted': result.get('signals_extracted', 0),
                'duration_ms': duration_ms
            }
            
        except Exception as e:
            # Usar connector_type guardado para evitar lazy loading en contexto de error
            connector_type_str = connector_type if 'connector_type' in locals() else 'unknown'
            logger.error(
                f"Sync failed for {connector_type_str}: {e}",
                exc_info=True,
                extra={"connector_id": str(connector_id), "connector_type": connector_type_str}
            )
            
            # Update status to error
            await self.repository.update_sync_status(self.db, connector_id, 'error')
            
            raise
    
    async def run_sync_job(
        self,
        connector_id: uuid.UUID,
        tenant_id: uuid.UUID,
        sync_type: str = "full",
        max_results: Optional[int] = None  # ⚡ Límite configurable desde frontend
    ) -> None:
        """
        Run sync job in background.
        
        This method is called by BackgroundTasks and handles the full sync process,
        ensuring proper error handling and status updates.
        
        Args:
            connector_id: Connector ID
            tenant_id: Tenant ID
            sync_type: 'full' or 'incremental'
        """
        try:
            # ⚡ OPTIMIZACIÓN: Reducir logs verbosos para permitir múltiples syncs en paralelo
            logger.debug(
                f"Starting sync job for connector {str(connector_id)[:8]}... (type: {sync_type})",
                extra={
                    "connector_id": str(connector_id),
                    "tenant_id": str(tenant_id),
                    "sync_type": sync_type
                }
            )
            
            # Execute sync (this will update sync_status to 'idle' on success)
            await self.sync(
                connector_id=connector_id,
                tenant_id=tenant_id,
                sync_type=sync_type,
                max_results=max_results  # ⚡ Pasar límite configurable
            )
            
            logger.info(
                f"✅ Sync completed for connector {str(connector_id)[:8]}...",
                extra={
                    "connector_id": str(connector_id),
                    "tenant_id": str(tenant_id)
                }
            )
            
        except Exception as e:
            logger.error(
                f"Background sync job failed for connector {connector_id}: {e}",
                exc_info=True,
                extra={
                    "connector_id": str(connector_id),
                    "tenant_id": str(tenant_id),
                    "sync_type": sync_type
                }
            )
            
            # Ensure sync_status is set to 'error' on failure
            try:
                await self.repository.update_sync_status(self.db, connector_id, 'error')
                await self.db.commit()
            except Exception as commit_error:
                logger.error(
                    f"Failed to update sync_status to 'error' for connector {connector_id}: {commit_error}",
                    exc_info=True
                )



