"""Connector repository - Database operations for connectors."""
from typing import Optional, Dict, Any, List
from datetime import datetime
import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from sqlalchemy.orm import selectinload

from backend.src.database.models import Connector, Document
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


class ConnectorRepository:
    """Repository for connector database operations."""
    
    @staticmethod
    async def create(
        db: AsyncSession,
        tenant_id: uuid.UUID,
        connector_type: str,
        name: str,
        config: Dict[str, Any] = None
    ) -> Connector:
        """
        Create a new connector.
        
        Args:
            db: Database session
            tenant_id: Tenant ID
            connector_type: Type of connector (google_drive, slack, notion, etc.)
            name: Connector name
            config: Optional configuration dict
        
        Returns:
            Created connector
        """
        connector = Connector(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            type=connector_type,
            name=name,
            config=config or {},
            is_active=False,
            sync_status='idle'
        )
        db.add(connector)
        await db.commit()
        await db.refresh(connector)
        
        logger.info(
            f"Created connector: {connector.id} (type: {connector_type}, tenant: {tenant_id})",
            extra={
                "connector_id": str(connector.id),
                "connector_type": connector_type,
                "tenant_id": str(tenant_id)
            }
        )
        
        return connector
    
    @staticmethod
    async def get_by_id(
        db: AsyncSession,
        connector_id: uuid.UUID,
        tenant_id: Optional[uuid.UUID] = None
    ) -> Optional[Connector]:
        """
        Get connector by ID.
        
        Args:
            db: Database session
            connector_id: Connector ID
            tenant_id: Optional tenant ID for validation
        
        Returns:
            Connector or None
        """
        query = select(Connector).where(Connector.id == connector_id)
        
        if tenant_id:
            query = query.where(Connector.tenant_id == tenant_id)
        
        result = await db.execute(query)
        return result.scalar_one_or_none()
    
    @staticmethod
    async def get_by_type(
        db: AsyncSession,
        tenant_id: uuid.UUID,
        connector_type: str,
        active_only: bool = False
    ) -> Optional[Connector]:
        """
        Get connector by type for a tenant.
        
        Args:
            db: Database session
            tenant_id: Tenant ID
            connector_type: Type of connector
            active_only: Only return active connectors
        
        Returns:
            Connector or None
        """
        query = select(Connector).where(
            Connector.tenant_id == tenant_id,
            Connector.type == connector_type
        )
        
        if active_only:
            query = query.where(Connector.is_active == True)
        
        query = query.order_by(Connector.created_at.desc())
        
        result = await db.execute(query)
        return result.scalar_one_or_none()
    
    @staticmethod
    async def list_by_tenant(
        db: AsyncSession,
        tenant_id: uuid.UUID,
        active_only: bool = False
    ) -> List[Connector]:
        """
        List all connectors for a tenant.
        
        Args:
            db: Database session
            tenant_id: Tenant ID
            active_only: Only return active connectors
        
        Returns:
            List of connectors
        """
        query = select(Connector).where(Connector.tenant_id == tenant_id)
        
        if active_only:
            query = query.where(Connector.is_active == True)
        
        query = query.order_by(Connector.created_at.desc())
        
        result = await db.execute(query)
        return result.scalars().all()
    
    @staticmethod
    async def update_tokens(
        db: AsyncSession,
        connector_id: uuid.UUID,
        access_token: str,
        refresh_token: Optional[str],
        expires_at: datetime,
        token_type: str = "Bearer"
    ) -> Connector:
        """
        Update OAuth tokens for a connector.
        
        Args:
            db: Database session
            connector_id: Connector ID
            access_token: Encrypted access token
            refresh_token: Encrypted refresh token (optional)
            expires_at: Token expiration datetime
            token_type: Token type (default: Bearer)
        
        Returns:
            Updated connector
        """
        connector = await ConnectorRepository.get_by_id(db, connector_id)
        if not connector:
            raise ValueError(f"Connector {connector_id} not found")
        
        # Log before saving
        logger.info(
            f"Saving tokens to database for connector {connector_id}",
            extra={
                "connector_id": str(connector_id),
                "has_access_token": bool(access_token),
                "has_refresh_token": bool(refresh_token),
                "expires_at": expires_at.isoformat(),
                "token_type": token_type,
                "access_token_length": len(access_token) if access_token else 0,
                "refresh_token_length": len(refresh_token) if refresh_token else 0
            }
        )
        
        connector.oauth_token = {
            'access_token': access_token,
            'refresh_token': refresh_token,
            'expires_at': expires_at.isoformat(),
            'token_type': token_type
        }
        
        await db.commit()
        await db.refresh(connector)
        
        # Verify what was saved
        saved_token = connector.oauth_token
        logger.info(
            f"Tokens saved to database for connector {connector_id}",
            extra={
                "connector_id": str(connector_id),
                "saved_has_access_token": bool(saved_token.get('access_token')) if saved_token else False,
                "saved_has_refresh_token": bool(saved_token.get('refresh_token')) if saved_token else False,
                "saved_expires_at": saved_token.get('expires_at') if saved_token else None,
                "saved_token_type": saved_token.get('token_type') if saved_token else None
            }
        )
        
        # Verify no fields are missing
        if not saved_token:
            logger.error(f"ERROR: oauth_token is None after save for connector {connector_id}")
        elif not saved_token.get('access_token'):
            logger.error(f"ERROR: access_token is missing after save for connector {connector_id}")
        elif not saved_token.get('expires_at'):
            logger.error(f"ERROR: expires_at is missing after save for connector {connector_id}")
        else:
            logger.info(f"All token fields verified for connector {connector_id}")
        
        return connector
    
    @staticmethod
    async def activate(
        db: AsyncSession,
        connector_id: uuid.UUID
    ) -> Connector:
        """
        Activate a connector.
        
        Args:
            db: Database session
            connector_id: Connector ID
        
        Returns:
            Updated connector
        """
        connector = await ConnectorRepository.get_by_id(db, connector_id)
        if not connector:
            raise ValueError(f"Connector {connector_id} not found")
        
        connector.is_active = True
        connector.sync_status = 'idle'
        
        await db.commit()
        await db.refresh(connector)
        
        logger.info(
            f"Activated connector: {connector_id}",
            extra={"connector_id": str(connector_id), "connector_type": connector.type}
        )
        
        return connector
    
    @staticmethod
    async def deactivate(
        db: AsyncSession,
        connector_id: uuid.UUID
    ) -> Connector:
        """
        Deactivate a connector.
        
        Args:
            db: Database session
            connector_id: Connector ID
        
        Returns:
            Updated connector
        """
        connector = await ConnectorRepository.get_by_id(db, connector_id)
        if not connector:
            raise ValueError(f"Connector {connector_id} not found")
        
        connector.is_active = False
        connector.sync_status = 'idle'
        # Clear tokens
        connector.oauth_token = None
        
        await db.commit()
        await db.refresh(connector)
        
        logger.info(
            f"Deactivated connector: {connector_id}",
            extra={"connector_id": str(connector_id), "connector_type": connector.type}
        )
        
        return connector
    
    @staticmethod
    async def update_sync_status(
        db: AsyncSession,
        connector_id: uuid.UUID,
        status: str,
        last_sync_at: Optional[datetime] = None
    ) -> Connector:
        """
        Update sync status for a connector.
        
        Args:
            db: Database session
            connector_id: Connector ID
            status: Sync status ('idle', 'syncing', 'error')
            last_sync_at: Optional last sync timestamp
        
        Returns:
            Updated connector
        """
        connector = await ConnectorRepository.get_by_id(db, connector_id)
        if not connector:
            raise ValueError(f"Connector {connector_id} not found")
        
        connector.sync_status = status
        if last_sync_at:
            connector.last_sync_at = last_sync_at
            connector.config['last_sync_time'] = last_sync_at.isoformat()
        
        await db.commit()
        await db.refresh(connector)
        
        return connector
    
    @staticmethod
    async def update_config(
        db: AsyncSession,
        connector_id: uuid.UUID,
        config_updates: Dict[str, Any]
    ) -> Connector:
        """
        Update connector configuration.
        
        Args:
            db: Database session
            connector_id: Connector ID
            config_updates: Dictionary with config updates (merged with existing)
        
        Returns:
            Updated connector
        """
        connector = await ConnectorRepository.get_by_id(db, connector_id)
        if not connector:
            raise ValueError(f"Connector {connector_id} not found")
        
        # Merge with existing config
        connector.config = {**connector.config, **config_updates}
        
        await db.commit()
        await db.refresh(connector)
        
        logger.info(
            f"Updated config for connector: {connector_id}",
            extra={"connector_id": str(connector_id), "config_keys": list(config_updates.keys())}
        )
        
        return connector
    
    @staticmethod
    async def delete(
        db: AsyncSession,
        connector_id: uuid.UUID,
        delete_documents: bool = False
    ) -> bool:
        """
        Delete a connector.
        
        Args:
            db: Database session
            connector_id: Connector ID
            delete_documents: If True, also delete associated documents
        
        Returns:
            True if deleted successfully
        """
        connector = await ConnectorRepository.get_by_id(db, connector_id)
        if not connector:
            return False
        
        # Delete associated documents if requested
        if delete_documents:
            documents_result = await db.execute(
                select(Document).where(Document.connector_id == connector_id)
            )
            documents = documents_result.scalars().all()
            
            for document in documents:
                await db.delete(document)
            
            logger.info(
                f"Deleted {len(documents)} documents for connector: {connector_id}",
                extra={"connector_id": str(connector_id), "documents_deleted": len(documents)}
            )
        
        await db.delete(connector)
        await db.commit()
        
        logger.info(
            f"Deleted connector: {connector_id}",
            extra={"connector_id": str(connector_id), "connector_type": connector.type}
        )
        
        return True
    
    @staticmethod
    async def get_status(
        db: AsyncSession,
        connector_id: uuid.UUID
    ) -> Dict[str, Any]:
        """
        Get connector status information.
        
        Args:
            db: Database session
            connector_id: Connector ID
        
        Returns:
            Status dictionary
        """
        connector = await ConnectorRepository.get_by_id(db, connector_id)
        if not connector:
            raise ValueError(f"Connector {connector_id} not found")
        
        # Count associated documents
        documents_result = await db.execute(
            select(Document).where(Document.connector_id == connector_id)
        )
        documents_count = len(documents_result.scalars().all())
        
        return {
            'id': str(connector.id),
            'type': connector.type,
            'name': connector.name,
            'is_active': connector.is_active,
            'sync_status': connector.sync_status,
            'last_sync_at': connector.last_sync_at.isoformat() if connector.last_sync_at else None,
            'has_oauth': connector.oauth_token is not None,
            'oauth_expired': ConnectorRepository._is_token_expired(connector),
            'documents_count': documents_count,
            'created_at': connector.created_at.isoformat() if connector.created_at else None,
            'updated_at': connector.updated_at.isoformat() if connector.updated_at else None
        }
    
    @staticmethod
    def _is_token_expired(connector: Connector) -> bool:
        """Check if OAuth token is expired."""
        if not connector.oauth_token:
            return True
        
        expires_at_str = connector.oauth_token.get('expires_at')
        if not expires_at_str:
            return False
        
        try:
            expires_at = datetime.fromisoformat(expires_at_str.replace('Z', '+00:00'))
            return datetime.utcnow().replace(tzinfo=None) >= expires_at.replace(tzinfo=None)
        except Exception:
            return False



