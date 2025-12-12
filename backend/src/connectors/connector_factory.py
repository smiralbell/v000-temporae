"""Factory for creating connector provider instances."""
from typing import Dict, Any
import logging

from backend.src.connectors.providers.notion_connector import NotionConnector
from backend.src.connectors.providers.google_drive_connector import GoogleDriveConnector
from backend.src.connectors.providers.slack_connector import SlackConnector
from backend.src.connectors.providers.sharepoint_connector import SharePointConnector
from backend.src.connectors.token_manager_v2 import TokenManagerV2

# FASE 2: Importar nuevos conectores v2
try:
    from backend.src.connectors.providers.google.google_drive_connector_v2 import GoogleDriveConnectorV2
    from backend.src.connectors.providers.google.google_gmail_connector import GoogleGmailConnector
    from backend.src.connectors.providers.google.google_calendar_connector import GoogleCalendarConnector
except ImportError:
    GoogleDriveConnectorV2 = None
    GoogleGmailConnector = None
    GoogleCalendarConnector = None

from backend.src.vector.qdrant_service import QdrantVectorService
from backend.src.ingestion.service import IngestionService
from backend.src.database.models import Tenant

logger = logging.getLogger(__name__)


async def get_connector_instance(
    connector_type: str,
    connector_db,
    db_session
):
    """
    Get connector provider instance.
    
    FASE 2: Usa nuevos conectores v2 para Google cuando están disponibles.
    
    Args:
        connector_type: Type of connector ('notion', 'google_drive', 'gmail', 'google_calendar', 'slack', etc.)
        connector_db: Connector database record
        db_session: Database session
    
    Returns:
        Connector instance
    
    Raises:
        ValueError: If connector type is not supported
    """
    # Load and decrypt token
    token_data = TokenManagerV2.load_token(connector_db)
    if not token_data:
        raise ValueError(f"No valid token found for connector {connector_db.id}")
    
    access_token = token_data.get('access_token')
    if not access_token:
        raise ValueError(f"No access_token found in token data for connector {connector_db.id}")
    
    # FASE 2: Usar nuevos conectores v2 para Google
    if connector_type == "google_drive" and GoogleDriveConnectorV2:
        # Usar nuevo conector v2
        qdrant_service = QdrantVectorService()
        ingestion_service = IngestionService(str(connector_db.tenant_id))
        
        # Obtener tenant
        from sqlalchemy import select
        tenant_result = await db_session.execute(
            select(Tenant).where(Tenant.id == connector_db.tenant_id)
        )
        tenant = tenant_result.scalar_one_or_none()
        if not tenant:
            raise ValueError(f"Tenant {connector_db.tenant_id} not found")
        
        return GoogleDriveConnectorV2(
            db_session=db_session,
            qdrant_service=qdrant_service,
            ingestion_service=ingestion_service,
            access_token=access_token,
            tenant_id=connector_db.tenant_id,
            connector_id=connector_db.id
        )
    elif connector_type == "gmail" and GoogleGmailConnector:
        # Usar nuevo conector Gmail v1
        qdrant_service = QdrantVectorService()
        ingestion_service = IngestionService(str(connector_db.tenant_id))
        
        from sqlalchemy import select
        tenant_result = await db_session.execute(
            select(Tenant).where(Tenant.id == connector_db.tenant_id)
        )
        tenant = tenant_result.scalar_one_or_none()
        if not tenant:
            raise ValueError(f"Tenant {connector_db.tenant_id} not found")
        
        return GoogleGmailConnector(
            db_session=db_session,
            qdrant_service=qdrant_service,
            ingestion_service=ingestion_service,
            access_token=access_token,
            tenant_id=connector_db.tenant_id,
            connector_id=connector_db.id
        )
    elif connector_type == "google_calendar" and GoogleCalendarConnector:
        # Usar nuevo conector Calendar v1
        qdrant_service = QdrantVectorService()
        ingestion_service = IngestionService(str(connector_db.tenant_id))
        
        from sqlalchemy import select
        tenant_result = await db_session.execute(
            select(Tenant).where(Tenant.id == connector_db.tenant_id)
        )
        tenant = tenant_result.scalar_one_or_none()
        if not tenant:
            raise ValueError(f"Tenant {connector_db.tenant_id} not found")
        
        return GoogleCalendarConnector(
            db_session=db_session,
            qdrant_service=qdrant_service,
            ingestion_service=ingestion_service,
            access_token=access_token,
            tenant_id=connector_db.tenant_id,
            connector_id=connector_db.id
        )
    
    # Fallback a conectores legacy
    if connector_type == "notion":
        return NotionConnector(connector_db, token_data, db_session)
    elif connector_type == "google_drive":
        return GoogleDriveConnector(connector_db, token_data, db_session)
    elif connector_type == "slack":
        return SlackConnector(connector_db, token_data, db_session)
    elif connector_type == "sharepoint":
        return SharePointConnector(connector_db, token_data, db_session)
    else:
        raise ValueError(f"Unsupported connector type: {connector_type}")

