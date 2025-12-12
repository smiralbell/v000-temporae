"""File system connector (direct uploads)."""
from typing import List, Dict, Any, Optional

from backend.src.connectors.base import BaseConnector


class FileConnector(BaseConnector):
    """File system connector implementation (no OAuth2)."""
    
    async def get_oauth_url(self) -> str:
        """File connector doesn't use OAuth2."""
        raise NotImplementedError("File connector doesn't use OAuth2")
    
    async def handle_oauth_callback(self, code: str, state: Optional[str] = None) -> dict:
        """File connector doesn't use OAuth2."""
        raise NotImplementedError("File connector doesn't use OAuth2")
    
    async def sync(self) -> dict:
        """Sync documents from file uploads."""
        # File connector doesn't sync, files are uploaded directly
        return {'created': 0, 'updated': 0, 'total': 0}
    
    async def get_documents(self) -> List[dict]:
        """List uploaded documents."""
        # TODO: Implement file listing from storage
        return []
    
    async def download_document(self, source_id: str) -> bytes:
        """Download document from storage."""
        # TODO: Implement file download from storage
        raise NotImplementedError
    
    async def get_permissions(self, source_id: str) -> dict:
        """Get document permissions (manual assignment)."""
        # TODO: Get permissions from database
        return {'users': [], 'groups': [], 'roles': []}

