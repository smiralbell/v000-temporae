"""Google Drive connector service."""
from typing import Dict, Any, Optional, List
from urllib.parse import urlencode
import httpx
import uuid
from datetime import datetime, timedelta

from backend.src.connectors.base import BaseConnector
from backend.src.config import settings
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


class GoogleDriveService(BaseConnector):
    """Google Drive connector service implementation."""
    
    def __init__(self, tenant_id: str, connector_id: str, config: dict):
        super().__init__(tenant_id, connector_id, config)
        self.client_id = config.get('client_id') or settings.google_client_id
        self.client_secret = config.get('client_secret') or settings.google_client_secret
        self.redirect_uri = config.get('redirect_uri') or settings.google_redirect_uri
        self.credentials = None  # Loaded from DB
    
    async def get_oauth_url(self, state: Optional[str] = None) -> str:
        """
        Generate Google OAuth2 authorization URL.
        
        Args:
            state: State token for CSRF protection
        
        Returns:
            OAuth2 authorization URL
        """
        if not self.client_id:
            raise ValueError("Google Client ID not configured")
        
        if not self.redirect_uri:
            raise ValueError("Google Redirect URI not configured")
        
        params = {
            'client_id': self.client_id,
            'redirect_uri': self.redirect_uri,
            'response_type': 'code',
            'scope': 'https://www.googleapis.com/auth/drive.readonly',
            'access_type': 'offline',  # Required for refresh_token
            'prompt': 'consent'  # Force consent to get refresh_token
        }
        
        if state:
            params['state'] = state
        
        return f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}"
    
    async def handle_oauth_callback(self, code: str, state: Optional[str] = None) -> dict:
        """
        Exchange authorization code for tokens.
        
        Args:
            code: Authorization code
            state: State token (optional, already validated)
        
        Returns:
            Dict with tokens
        """
        async with httpx.AsyncClient() as client:
            response = await client.post(
                'https://oauth2.googleapis.com/token',
                data={
                    'code': code,
                    'client_id': self.client_id,
                    'client_secret': self.client_secret,
                    'redirect_uri': self.redirect_uri,
                    'grant_type': 'authorization_code'
                }
            )
            response.raise_for_status()
            tokens = response.json()
            
            expires_in = tokens.get('expires_in', 3600)
            from datetime import datetime, timedelta
            expires_at = datetime.utcnow() + timedelta(seconds=expires_in)
            
            return {
                'access_token': tokens['access_token'],
                'refresh_token': tokens.get('refresh_token'),
                'expires_in': expires_in,
                'expires_at': expires_at.isoformat(),
                'token_type': tokens.get('token_type', 'Bearer')
            }
    
    async def sync(self, sync_type: str = 'incremental') -> dict:
        """
        Sync documents from Google Drive.
        
        Args:
            sync_type: 'full' or 'incremental'
        
        Returns:
            Dict with created, updated, deleted, total
        """
        await self._ensure_valid_credentials()
        
        # Get documents from Google Drive
        if sync_type == 'full':
            source_documents = await self.get_all_documents()
        else:
            source_documents = await self.get_documents_since(
                self.config.get('last_sync_time')
            )
        
        # Get existing documents from DB
        from backend.src.database.connection import AsyncSessionLocal
        from backend.src.database.models import Document
        from sqlalchemy import select
        
        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(Document).where(
                    Document.tenant_id == uuid.UUID(self.tenant_id),
                    Document.connector_id == uuid.UUID(self.connector_id),
                    Document.source_type == 'google_drive'
                )
            )
            existing_docs = result.scalars().all()
            existing_by_source_id = {doc.source_id: doc for doc in existing_docs}
        
        # Compare and emit events
        created = 0
        updated = 0
        deleted = 0
        current_source_ids = set()
        
        for source_doc in source_documents:
            source_id = source_doc['id']
            current_source_ids.add(source_id)
            
            existing = existing_by_source_id.get(source_id)
            
            if not existing:
                # New document
                try:
                    permissions = await self.get_permissions(source_id)
                    download_url = f"https://www.googleapis.com/drive/v3/files/{source_id}"
                    
                    self.emit_event('DOCUMENT_CREATED', {
                        'source_id': source_id,
                        'file_url': download_url,
                        'metadata': {
                            'name': source_doc['name'],
                            'mime_type': source_doc.get('mime_type'),
                            'size': source_doc.get('size', 0),
                            'created_time': source_doc.get('created_time'),
                            'modified_time': source_doc.get('modified_time'),
                            'extension': self._get_extension_from_mime(source_doc.get('mime_type'))
                        },
                        'acl': permissions
                    })
                    created += 1
                except Exception as e:
                    logger.warning(f"Error processing document {source_id}: {e}")
            else:
                # Check if changed
                source_modified = source_doc.get('modified_time')
                if source_modified:
                    from datetime import datetime
                    try:
                        source_modified_dt = datetime.fromisoformat(source_modified.replace('Z', '+00:00'))
                        if existing.updated_at and source_modified_dt > existing.updated_at.replace(tzinfo=None):
                            # Document updated
                            try:
                                permissions = await self.get_permissions(source_id)
                                download_url = f"https://www.googleapis.com/drive/v3/files/{source_id}"
                                
                                self.emit_event('DOCUMENT_UPDATED', {
                                    'document_id': str(existing.id),
                                    'source_id': source_id,
                                    'file_url': download_url,
                                    'metadata': {
                                        'name': source_doc['name'],
                                        'mime_type': source_doc.get('mime_type'),
                                        'size': source_doc.get('size', 0),
                                        'modified_time': source_modified,
                                        'extension': self._get_extension_from_mime(source_doc.get('mime_type'))
                                    },
                                    'acl': permissions
                                })
                                updated += 1
                            except Exception as e:
                                logger.warning(f"Error updating document {source_id}: {e}")
                    except Exception:
                        pass
        
        # Detect deleted documents
        existing_source_ids = set(existing_by_source_id.keys())
        deleted_source_ids = existing_source_ids - current_source_ids
        
        for source_id in deleted_source_ids:
            existing = existing_by_source_id[source_id]
            self.emit_event('DOCUMENT_DELETED', {
                'document_id': str(existing.id),
                'source_id': source_id
            })
            deleted += 1
        
        return {
            'created': created,
            'updated': updated,
            'deleted': deleted,
            'total': len(source_documents)
        }
    
    async def get_documents(self) -> list:
        """List documents from Google Drive (first page)."""
        await self._ensure_valid_credentials()
        page = await self._get_documents_page()
        return [
            {
                'id': file['id'],
                'name': file['name'],
                'mime_type': file.get('mimeType'),
                'size': int(file.get('size', 0)),
                'created_time': file.get('createdTime'),
                'modified_time': file.get('modifiedTime'),
                'owners': file.get('owners', [])
            }
            for file in page.get('files', [])
        ]
    
    async def download_document(self, source_id: str) -> bytes:
        """Download document from Google Drive."""
        await self._ensure_valid_credentials()
        
        async with httpx.AsyncClient() as client:
            headers = {'Authorization': f"Bearer {self.credentials['access_token']}"}
            
            # Get file metadata
            meta_response = await client.get(
                f'https://www.googleapis.com/drive/v3/files/{source_id}',
                headers=headers,
                params={'fields': 'mimeType, name'}
            )
            meta_response.raise_for_status()
            file_meta = meta_response.json()
            mime_type = file_meta.get('mimeType', '')
            
            # If Google Doc, export in appropriate format
            if mime_type.startswith('application/vnd.google-apps.'):
                export_mime = self._get_export_mime_type(mime_type)
                if export_mime:
                    response = await client.get(
                        f'https://www.googleapis.com/drive/v3/files/{source_id}/export',
                        headers=headers,
                        params={'mimeType': export_mime}
                    )
                else:
                    response = await client.get(
                        f'https://www.googleapis.com/drive/v3/files/{source_id}',
                        headers=headers,
                        params={'alt': 'media'}
                    )
            else:
                # Normal file, download directly
                response = await client.get(
                    f'https://www.googleapis.com/drive/v3/files/{source_id}',
                    headers=headers,
                    params={'alt': 'media'}
                )
            
            response.raise_for_status()
            return response.content
    
    async def get_permissions(self, source_id: str) -> dict:
        """Get document permissions from Google Drive."""
        if not self.credentials:
            raise ValueError("Connector not authenticated")
        
        async with httpx.AsyncClient() as client:
            headers = {'Authorization': f"Bearer {self.credentials['access_token']}"}
            response = await client.get(
                f'https://www.googleapis.com/drive/v3/files/{source_id}/permissions',
                headers=headers
            )
            response.raise_for_status()
            data = response.json()
            
            acl = {
                'users': [],
                'groups': [],
                'roles': []
            }
            
            for perm in data.get('permissions', []):
                if perm['type'] == 'user':
                    acl['users'].append(perm.get('emailAddress', perm['id']))
                elif perm['type'] == 'group':
                    acl['groups'].append(perm.get('emailAddress', perm['id']))
            
            return acl
    
    async def get_all_documents(self) -> list:
        """Get all documents from Google Drive (with pagination)."""
        all_documents = []
        page_token = None
        
        while True:
            documents_page = await self._get_documents_page(page_token)
            all_documents.extend(documents_page['files'])
            
            page_token = documents_page.get('nextPageToken')
            if not page_token:
                break
        
        return all_documents
    
    async def get_documents_since(self, since_time: Optional[str]) -> list:
        """Get documents modified since a date."""
        if not since_time:
            return await self.get_all_documents()
        
        from datetime import datetime
        try:
            since_dt = datetime.fromisoformat(since_time.replace('Z', '+00:00'))
            since_rfc3339 = since_dt.strftime('%Y-%m-%dT%H:%M:%S')
        except Exception:
            return await self.get_all_documents()
        
        all_documents = []
        page_token = None
        
        while True:
            documents_page = await self._get_documents_page(
                page_token,
                query=f"modifiedTime > '{since_rfc3339}'"
            )
            all_documents.extend(documents_page['files'])
            
            page_token = documents_page.get('nextPageToken')
            if not page_token:
                break
        
        return all_documents
    
    async def _get_documents_page(self, page_token: Optional[str] = None, query: Optional[str] = None) -> dict:
        """Get a page of documents from Google Drive."""
        await self._ensure_valid_credentials()
        
        base_query = "mimeType != 'application/vnd.google-apps.folder'"
        if query:
            final_query = f"{base_query} and {query}"
        else:
            final_query = base_query
        
        async with httpx.AsyncClient() as client:
            headers = {'Authorization': f"Bearer {self.credentials['access_token']}"}
            params = {
                'q': final_query,
                'fields': 'nextPageToken, files(id, name, mimeType, size, createdTime, modifiedTime, owners)',
                'pageSize': 1000
            }
            
            if page_token:
                params['pageToken'] = page_token
            
            response = await client.get(
                'https://www.googleapis.com/drive/v3/files',
                headers=headers,
                params=params
            )
            response.raise_for_status()
            return response.json()
    
    async def _ensure_valid_credentials(self):
        """Ensure credentials are valid, refresh if necessary."""
        if not self.credentials:
            raise ValueError("Connector not authenticated")
        
        expires_at_str = self.credentials.get('expires_at')
        if expires_at_str:
            from datetime import datetime
            try:
                expires_at = datetime.fromisoformat(expires_at_str.replace('Z', '+00:00'))
                if datetime.utcnow().replace(tzinfo=None) >= expires_at.replace(tzinfo=None):
                    await self._refresh_access_token()
            except Exception:
                pass
    
    async def _refresh_access_token(self):
        """Refresh access token using refresh_token."""
        from backend.src.connectors.token_manager import TokenManager
        
        refresh_token = self.credentials.get('refresh_token')
        if not refresh_token:
            raise ValueError("No refresh token available")
        
        new_tokens = await TokenManager.refresh_token(self, refresh_token)
        if new_tokens:
            self.credentials.update({
                'access_token': new_tokens['access_token'],
                'refresh_token': new_tokens.get('refresh_token', refresh_token),
                'expires_at': new_tokens['expires_at']
            })
        else:
            raise ValueError("Failed to refresh access token")
    
    def _get_extension_from_mime(self, mime_type: Optional[str]) -> str:
        """Get file extension from mime_type."""
        if not mime_type:
            return ''
        
        mime_to_ext = {
            'application/pdf': '.pdf',
            'application/vnd.google-apps.document': '.docx',
            'application/vnd.google-apps.spreadsheet': '.xlsx',
            'application/vnd.google-apps.presentation': '.pptx',
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document': '.docx',
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': '.xlsx',
            'application/vnd.openxmlformats-officedocument.presentationml.presentation': '.pptx',
            'text/plain': '.txt',
            'text/html': '.html',
            'text/markdown': '.md',
            'image/jpeg': '.jpg',
            'image/png': '.png',
        }
        
        return mime_to_ext.get(mime_type, '')
    
    def _get_export_mime_type(self, google_apps_mime: str) -> Optional[str]:
        """Get mime type for exporting Google Docs."""
        export_map = {
            'application/vnd.google-apps.document': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            'application/vnd.google-apps.spreadsheet': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            'application/vnd.google-apps.presentation': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
        }
        return export_map.get(google_apps_mime)

