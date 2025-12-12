"""
FASE 2: Adaptador para Google Drive API.

Convierte respuestas crudas de Google Drive API a un modelo universal
consistente con document_metadata schema.
"""
from typing import Dict, Any, List, Optional
from datetime import datetime
from backend.src.utils.logging import get_logger
from backend.src.connectors.providers.google.mime_helper import (
    get_file_info_from_mime,
    is_google_native_file,
    get_export_mime
)

logger = get_logger(__name__)


class GoogleDriveAdapter:
    """
    Adaptador que normaliza respuestas de Google Drive API.
    """
    
    def __init__(self, access_token: str):
        self.access_token = access_token
        self.api_base = 'https://www.googleapis.com/drive/v3'
        self.headers = {
            'Authorization': f'Bearer {access_token}',
            'Accept': 'application/json'
        }
    
    def normalize_file(self, file_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Normaliza un archivo de Google Drive a modelo universal.
        
        Args:
            file_data: JSON crudo de Google Drive API
        
        Returns:
            Dict normalizado con estructura consistente
        """
        file_id = file_data.get('id', '')
        mime_type = file_data.get('mimeType', '')
        name = file_data.get('name', 'Untitled')
        
        # Obtener información del archivo desde MIME type
        file_info = get_file_info_from_mime(mime_type)
        
        # Extraer timestamps
        created_time = file_data.get('createdTime', '')
        modified_time = file_data.get('modifiedTime', '')
        
        # Extraer propietarios
        owners = file_data.get('owners', [])
        owner_info = owners[0] if owners else {}
        
        # Extraer último modificador
        last_modifying_user = file_data.get('lastModifyingUser', {})
        
        # Normalizar a modelo universal
        normalized = {
            # Identidad
            'file_id': file_id,
            'external_id': file_id,
            'title': name,
            'mime_type': mime_type,
            'file_type': file_info['file_type'],
            'origin_file_extension': file_info['extension'],
            'connector_type': 'google_drive',
            'source': 'google_drive',
            
            # Tamaño
            'file_size': file_data.get('size', 0),
            
            # Timestamps
            'created_time': created_time,
            'modified_time': modified_time,
            'created_time_iso': self._parse_google_timestamp(created_time),
            'modified_time_iso': self._parse_google_timestamp(modified_time),
            
            # Propietarios y editores
            'owners': self._normalize_owners(owners),
            'owner_email': owner_info.get('emailAddress', ''),
            'owner_name': owner_info.get('displayName', ''),
            'last_modifying_user': self._normalize_user(last_modifying_user),
            
            # Permisos
            'shared': file_data.get('shared', False),
            'permissions': file_data.get('permissions', []),
            
            # Enlaces
            'web_view_link': file_data.get('webViewLink', ''),
            'web_content_link': file_data.get('webContentLink', ''),
            'export_links': file_data.get('exportLinks', {}),
            
            # Jerarquía
            'parents': file_data.get('parents', []),
            'folder_path': self._extract_folder_path(file_data),
            
            # Estado
            'trashed': file_data.get('trashed', False),
            'starred': file_data.get('starred', False),
            
            # Metadata cruda (para referencia)
            'raw_metadata': file_data,
            
            # Información de exportación
            'needs_export': is_google_native_file(mime_type),
            'export_mime': get_export_mime(mime_type) if is_google_native_file(mime_type) else mime_type
        }
        
        return normalized
    
    def normalize_file_list(self, files: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Normaliza una lista de archivos.
        
        Args:
            files: Lista de archivos crudos de Google Drive API
        
        Returns:
            Lista de archivos normalizados
        """
        return [self.normalize_file(file_data) for file_data in files]
    
    def _parse_google_timestamp(self, timestamp_str: Optional[str]) -> Optional[str]:
        """Convierte timestamp de Google a ISO8601."""
        if not timestamp_str:
            return None
        try:
            # Google timestamps vienen en formato RFC3339
            dt = datetime.fromisoformat(timestamp_str.replace('Z', '+00:00'))
            return dt.isoformat()
        except Exception as e:
            logger.warning(f"Error parsing timestamp {timestamp_str}: {e}")
            return timestamp_str
    
    def _normalize_owners(self, owners: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Normaliza lista de propietarios."""
        normalized = []
        for owner in owners:
            normalized.append({
                'id': owner.get('id', ''),
                'email': owner.get('emailAddress', ''),
                'name': owner.get('displayName', ''),
                'photo_link': owner.get('photoLink', '')
            })
        return normalized
    
    def _normalize_user(self, user: Dict[str, Any]) -> Dict[str, Any]:
        """Normaliza información de usuario."""
        if not user:
            return {}
        return {
            'id': user.get('id', ''),
            'email': user.get('emailAddress', ''),
            'name': user.get('displayName', ''),
            'photo_link': user.get('photoLink', '')
        }
    
    def _extract_folder_path(self, file_data: Dict[str, Any]) -> str:
        """
        Extrae ruta de carpetas.
        
        Por ahora retorna una cadena vacía ya que construir la ruta completa
        requiere múltiples requests a la API de Google Drive para obtener
        los nombres de cada carpeta padre. Esto se puede mejorar en el futuro
        con un método asíncrono que rastree la jerarquía completa.
        """
        # Por ahora retornar vacío, se puede mejorar obteniendo nombres de parents
        # La ruta completa se construye en gdrive_metadata_enricher._build_folder_path
        return ''
    
    async def list_files(
        self,
        query: Optional[str] = None,
        include_trashed: bool = False,
        page_size: int = 100
    ) -> List[Dict[str, Any]]:
        """
        Lista archivos de Google Drive.
        
        Args:
            query: Query adicional para filtrar (ej: "modifiedTime > '2024-01-01'")
            include_trashed: Incluir archivos en papelera
            page_size: Tamaño de página (máx 1000)
        
        Returns:
            Lista de archivos normalizados
        """
        import httpx
        
        files = []
        page_token = None
        
        # Construir query base
        base_query = "mimeType != 'application/vnd.google-apps.folder'"
        if not include_trashed:
            base_query += " and trashed = false"
        if query:
            base_query += f" and {query}"
        
        async with httpx.AsyncClient(timeout=60.0) as client:
            while True:
                params = {
                    'q': base_query,
                    'fields': (
                        'nextPageToken,files('
                        'id,name,mimeType,size,createdTime,modifiedTime,'
                        'owners(emailAddress,displayName,photoLink),'
                        'lastModifyingUser(emailAddress,displayName,photoLink),'
                        'shared,trashed,starred,'
                        'webViewLink,webContentLink,exportLinks,parents,driveId'
                        ')'
                    ),
                    'pageSize': min(page_size, 1000)
                }
                
                if page_token:
                    params['pageToken'] = page_token
                
                try:
                    response = await client.get(
                        f'{self.api_base}/files',
                        headers=self.headers,
                        params=params
                    )
                    response.raise_for_status()
                    data = response.json()
                    
                    file_list = data.get('files', [])
                    normalized_files = self.normalize_file_list(file_list)
                    files.extend(normalized_files)
                    
                    page_token = data.get('nextPageToken')
                    if not page_token:
                        break
                    
                except Exception as e:
                    logger.error(f"Error listing Google Drive files: {e}", exc_info=True)
                    break
        
        return files
    
    async def get_file_metadata(self, file_id: str) -> Dict[str, Any]:
        """
        Obtiene metadata completa de un archivo.
        
        Args:
            file_id: ID del archivo en Google Drive
        
        Returns:
            Metadata normalizada del archivo
        """
        import httpx
        
        async with httpx.AsyncClient(timeout=60.0) as client:
            try:
                response = await client.get(
                    f'{self.api_base}/files/{file_id}',
                    headers=self.headers,
                    params={
                        'fields': (
                            'id,name,mimeType,size,createdTime,modifiedTime,'
                            'owners(emailAddress,displayName,photoLink),'
                            'lastModifyingUser(emailAddress,displayName,photoLink),'
                            'shared,trashed,starred,'
                            'webViewLink,webContentLink,exportLinks,parents,driveId,'
                            'permissions,capabilities'
                        )
                    }
                )
                response.raise_for_status()
                file_data = response.json()
                return self.normalize_file(file_data)
            except Exception as e:
                logger.error(f"Error getting file metadata {file_id}: {e}", exc_info=True)
                raise
