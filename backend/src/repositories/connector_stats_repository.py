"""Connector stats repository for PostgreSQL operations."""
from typing import Dict, Any
from uuid import UUID
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc

from backend.src.database.models import ConnectorStats
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


class ConnectorStatsRepository:
    """Repository for connector statistics operations."""
    
    @staticmethod
    async def create(
        db: AsyncSession,
        connector_id: UUID,
        tenant_id: UUID,
        documents_found: int = 0,
        documents_created: int = 0,
        documents_updated: int = 0,
        documents_deleted: int = 0,
        metadata_extracted: int = 0,
        signals_extracted: int = 0,
        duration_ms: int = 0
    ) -> ConnectorStats:
        """
        Create a new stats record.
        
        Args:
            db: Database session
            connector_id: Connector ID
            tenant_id: Tenant ID
            documents_found: Number of documents found
            documents_created: Number of documents created
            documents_updated: Number of documents updated
            documents_deleted: Number of documents deleted
            metadata_extracted: Number of metadata items extracted
            signals_extracted: Number of signals extracted
            duration_ms: Sync duration in milliseconds
        
        Returns:
            Created stats record
        """
        stats = ConnectorStats(
            connector_id=connector_id,
            tenant_id=tenant_id,
            documents_found=documents_found,
            documents_created=documents_created,
            documents_updated=documents_updated,
            documents_deleted=documents_deleted,
            metadata_extracted=metadata_extracted,
            signals_extracted=signals_extracted,
            duration_ms=duration_ms,
            last_sync_at=datetime.utcnow()
        )
        
        db.add(stats)
        await db.flush()
        await db.refresh(stats)
        
        logger.info(
            f"Created stats record for connector {connector_id}",
            extra={
                "connector_id": str(connector_id),
                "documents_created": documents_created,
                "documents_updated": documents_updated,
                "duration_ms": duration_ms
            }
        )
        
        return stats
    
    @staticmethod
    async def get_latest(
        db: AsyncSession,
        connector_id: UUID,
        tenant_id: UUID
    ):
        """
        Get latest stats for a connector.
        
        Args:
            db: Database session
            connector_id: Connector ID
            tenant_id: Tenant ID
        
        Returns:
            ConnectorStats model object or None if not found
        """
        result = await db.execute(
            select(ConnectorStats)
            .where(
                ConnectorStats.connector_id == connector_id,
                ConnectorStats.tenant_id == tenant_id
            )
            .order_by(desc(ConnectorStats.last_sync_at))
            .limit(1)
        )
        stats = result.scalar_one_or_none()
        
        return stats

