"""Connectors module."""
from backend.src.connectors.base import BaseConnector
from backend.src.connectors.factory import get_connector, get_available_connector_types

# Import connectors only if they exist (optional imports)
try:
    from backend.src.connectors.google_drive import GoogleDriveConnector
except ImportError:
    GoogleDriveConnector = None

try:
    from backend.src.connectors.file import FileConnector
except ImportError:
    FileConnector = None

# New service-based connectors (PipesHub-style)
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

__all__ = [
    "BaseConnector",
    "get_connector",
    "get_available_connector_types",
]
