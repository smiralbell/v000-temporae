"""Factory para crear instancias de conectores."""
from typing import Dict, Type, Optional
from backend.src.connectors.base import BaseConnector

# Import legacy connectors (if they exist)
try:
    from backend.src.connectors.google_drive import GoogleDriveConnector
except ImportError:
    GoogleDriveConnector = None

try:
    from backend.src.connectors.notion import NotionConnector
except (ImportError, AttributeError):
    NotionConnector = None

try:
    from backend.src.connectors.slack import SlackConnector
except (ImportError, AttributeError):
    SlackConnector = None

try:
    from backend.src.connectors.file import FileConnector
except ImportError:
    FileConnector = None

# Import new service-based connectors (PipesHub-style)
try:
    from backend.src.connectors.google.service import GoogleDriveService
except ImportError:
    GoogleDriveService = None

try:
    from backend.src.connectors.slack.service import SlackService
except ImportError:
    SlackService = None

try:
    from backend.src.connectors.notion.service import NotionService
except ImportError:
    NotionService = None

# Import Google OAuth services
try:
    from backend.src.connectors.google.oauth_service import (
        GoogleDriveOAuthService,
        GmailOAuthService,
        GoogleCalendarOAuthService
    )
except ImportError:
    GoogleDriveOAuthService = None
    GmailOAuthService = None
    GoogleCalendarOAuthService = None

# Mapa de tipos de conector a sus clases (legacy) - solo los que existen
CONNECTOR_CLASSES: Dict[str, Optional[Type[BaseConnector]]] = {}
if GoogleDriveConnector:
    CONNECTOR_CLASSES['google_drive'] = GoogleDriveConnector
if NotionConnector:
    CONNECTOR_CLASSES['notion'] = NotionConnector
if SlackConnector:
    CONNECTOR_CLASSES['slack'] = SlackConnector
if FileConnector:
    CONNECTOR_CLASSES['file'] = FileConnector

# Mapa de nuevos servicios (PipesHub-style) - preferir servicios nuevos
CONNECTOR_SERVICES: Dict[str, Optional[Type[BaseConnector]]] = {}
if GoogleDriveService:
    CONNECTOR_SERVICES['google_drive'] = GoogleDriveService
elif GoogleDriveConnector:
    CONNECTOR_SERVICES['google_drive'] = GoogleDriveConnector

if SlackService:
    CONNECTOR_SERVICES['slack'] = SlackService
elif SlackConnector:
    CONNECTOR_SERVICES['slack'] = SlackConnector

if NotionService:
    CONNECTOR_SERVICES['notion'] = NotionService
elif NotionConnector:
    CONNECTOR_SERVICES['notion'] = NotionConnector

if FileConnector:
    CONNECTOR_SERVICES['file'] = FileConnector

# Google Workspace connectors
if GoogleDriveOAuthService:
    CONNECTOR_SERVICES['google_drive'] = GoogleDriveOAuthService
elif GoogleDriveService:
    CONNECTOR_SERVICES['google_drive'] = GoogleDriveService
elif GoogleDriveConnector:
    CONNECTOR_SERVICES['google_drive'] = GoogleDriveConnector

if GmailOAuthService:
    CONNECTOR_SERVICES['gmail'] = GmailOAuthService

if GoogleCalendarOAuthService:
    CONNECTOR_SERVICES['google_calendar'] = GoogleCalendarOAuthService


def get_connector(
    connector_type: str,
    tenant_id: str,
    connector_id: str,
    config: dict,
    use_service: bool = True
) -> BaseConnector:
    """
    Crear instancia de conector.
    
    Args:
        connector_type: Tipo de conector ('google_drive', 'notion', 'slack', 'file')
        tenant_id: ID del tenant
        connector_id: ID del conector
        config: Configuración del conector
        use_service: If True, use new service-based connectors (PipesHub-style)
    
    Returns:
        Instancia del conector
    
    Raises:
        ValueError: Si el tipo de conector no es conocido
    """
    # Prefer new service-based connectors if available
    if use_service:
        connector_class = CONNECTOR_SERVICES.get(connector_type)
        if connector_class:
            return connector_class(tenant_id, connector_id, config)
    
    # Fallback to legacy connectors
    connector_class = CONNECTOR_CLASSES.get(connector_type)
    
    if not connector_class:
        available_types = ', '.join(CONNECTOR_CLASSES.keys())
        raise ValueError(
            f"Tipo de conector desconocido: {connector_type}. "
            f"Tipos disponibles: {available_types}"
        )
    
    return connector_class(tenant_id, connector_id, config)


def get_available_connector_types() -> list:
    """Obtener lista de tipos de conectores disponibles."""
    return list(CONNECTOR_CLASSES.keys())

