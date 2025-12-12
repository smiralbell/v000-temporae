"""
Google Drive Metadata Enricher - Extrae metadata RICA de Google Drive.

Este módulo enriquece la metadata extraída de Google Drive con información valiosa:
- Información completa de propietarios y editores
- Permisos y compartidos
- Tipos de archivos
- Jerarquía de carpetas
- Timestamps precisos
"""
import httpx
import asyncio
from typing import Dict, Any, List, Optional
from datetime import datetime
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


class GoogleDriveMetadataEnricher:
    """
    Enriquecimiento de metadata de Google Drive con información rica.
    """
    
    def __init__(self, access_token: str):
        self.access_token = access_token
        self.api_base = 'https://www.googleapis.com/drive/v3'
        self.headers = {
            'Authorization': f'Bearer {access_token}',
            'Accept': 'application/json'
        }
        self.rate_limit_delay = 0.1  # Google Drive permite más requests
    
    async def enrich_file_metadata(
        self,
        file_id: str,
        file_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Enriquecer metadata de archivo con información completa.
        
        Args:
            file_id: ID del archivo en Google Drive
            file_data: Datos crudos de la API de Google Drive
            
        Returns:
            Metadata enriquecida con información completa
        """
        # Obtener permisos completos (quién tiene acceso al archivo)
        permissions_list = await self.get_file_permissions(file_id)
        
        # Extraer usuarios compartidos (excluyendo propietarios)
        shared_users = []
        for perm in permissions_list:
            if perm.get('type') == 'user' and perm.get('role') != 'owner':
                shared_users.append({
                    'id': perm.get('id'),
                    'email': perm.get('emailAddress'),
                    'display_name': perm.get('displayName'),
                    'role': perm.get('role'),  # 'reader', 'writer', 'commenter'
                    'permission_id': perm.get('id')
                })
        
        # Enriquecer propietarios
        owners = await self._enrich_owners(file_data.get('owners', []))
        
        # Obtener información del creador (primer propietario o quien creó)
        creator = None
        if owners:
            creator = {
                'id': owners[0].get('id'),
                'display_name': owners[0].get('display_name'),
                'email': owners[0].get('email'),
                'photo_link': owners[0].get('photo_link')
            }
        
        enriched = {
            # ─────────────────────────────────────────────────────────────
            # INFORMACIÓN BÁSICA
            # ─────────────────────────────────────────────────────────────
            'id': file_id,
            'name': file_data.get('name', 'Untitled'),
            'title': file_data.get('name', 'Untitled'),  # Alias para título
            'mime_type': file_data.get('mimeType', ''),
            'size': int(file_data.get('size', 0)) if file_data.get('size') else None,
            
            # ─────────────────────────────────────────────────────────────
            # PROPIETARIOS Y EDITORES
            # ─────────────────────────────────────────────────────────────
            'owners': owners,
            'creator': creator,  # Persona que creó el documento
            'last_modifying_user': await self._enrich_user(
                file_data.get('lastModifyingUser', {})
            ),
            
            # ─────────────────────────────────────────────────────────────
            # USUARIOS COMPARTIDOS (quienes tienen acceso)
            # ─────────────────────────────────────────────────────────────
            'shared_users': shared_users,
            'shared_count': len(shared_users),
            
            # ─────────────────────────────────────────────────────────────
            # TIPO DE DOCUMENTO
            # ─────────────────────────────────────────────────────────────
            'document_type': self._infer_document_type(
                file_data.get('mimeType', ''),
                file_data.get('name', '')
            ),
            
            # ─────────────────────────────────────────────────────────────
            # JERARQUÍA Y UBICACIÓN
            # ─────────────────────────────────────────────────────────────
            'hierarchy': {
                'parents': file_data.get('parents', []),
                'is_in_shared_drive': file_data.get('driveId') is not None,
                'shared_drive_id': file_data.get('driveId'),
                'folder_path': await self._build_folder_path(file_data.get('parents', []))
            },
            
            # ─────────────────────────────────────────────────────────────
            # TIMESTAMPS PRECISOS
            # ─────────────────────────────────────────────────────────────
            'timestamps': {
                'created_at': file_data.get('createdTime'),
                'modified_at': file_data.get('modifiedTime'),
                'viewed_at': file_data.get('viewedByMeTime'),
                'shared_at': file_data.get('sharedWithMeTime'),
                'created_at_iso': self._parse_iso_timestamp(file_data.get('createdTime')),
                'modified_at_iso': self._parse_iso_timestamp(file_data.get('modifiedTime'))
            },
            
            # ─────────────────────────────────────────────────────────────
            # PERMISOS Y COMPARTIDOS
            # ─────────────────────────────────────────────────────────────
            'permissions': {
                'can_edit': file_data.get('capabilities', {}).get('canEdit', False),
                'can_comment': file_data.get('capabilities', {}).get('canComment', False),
                'can_share': file_data.get('capabilities', {}).get('canShare', False),
                'can_download': file_data.get('capabilities', {}).get('canDownload', False),
                'is_shared': file_data.get('shared', False),
                'shared_with_me': file_data.get('sharedWithMe', False)
            },
            
            # ─────────────────────────────────────────────────────────────
            # URLS Y ENLACES
            # ─────────────────────────────────────────────────────────────
            'urls': {
                'web_view_link': file_data.get('webViewLink'),
                'web_content_link': file_data.get('webContentLink'),
                'thumbnail_link': file_data.get('thumbnailLink'),
                'alternate_link': file_data.get('alternateLink')
            },
            
            # ─────────────────────────────────────────────────────────────
            # ESTADO
            # ─────────────────────────────────────────────────────────────
            'status': {
                'trashed': file_data.get('trashed', False),
                'starred': file_data.get('starred', False),
                'viewed_by_me': file_data.get('viewedByMe', False)
            },
            
            # ─────────────────────────────────────────────────────────────
            # METADATA ADICIONAL
            # ─────────────────────────────────────────────────────────────
            'additional_metadata': {
                'description': file_data.get('description'),
                'md5_checksum': file_data.get('md5Checksum'),
                'version': file_data.get('version'),
                'has_thumbnail': bool(file_data.get('thumbnailLink')),
                'export_links': file_data.get('exportLinks', {})
            }
        }
        
        return enriched
    
    async def _enrich_owners(self, owners: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Enriquecer información de propietarios."""
        enriched_owners = []
        
        for owner in owners:
            enriched_owner = {
                'id': owner.get('id'),
                'display_name': owner.get('displayName'),
                'email': owner.get('emailAddress'),
                'photo_link': owner.get('photoLink'),
                'permission_id': owner.get('permissionId'),
                'kind': owner.get('kind')
            }
            enriched_owners.append(enriched_owner)
        
        return enriched_owners
    
    async def _enrich_user(self, user_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Enriquecer información de usuario."""
        if not user_data:
            return None
        
        return {
            'id': user_data.get('id'),
            'display_name': user_data.get('displayName'),
            'email': user_data.get('emailAddress'),
            'photo_link': user_data.get('photoLink'),
            'kind': user_data.get('kind')
        }
    
    async def _build_folder_path(self, parents: List[str]) -> Optional[str]:
        """
        Construir ruta de carpeta basada en parents.
        
        Rastrea la jerarquía completa de carpetas desde el root hasta el parent directo.
        Esto requiere múltiples requests a la API de Google Drive.
        
        Args:
            parents: Lista de IDs de carpetas padre (normalmente solo uno, pero puede haber múltiples)
            
        Returns:
            Ruta completa como string (ej: "/Mi Unidad/Carpeta1/Carpeta2") o None si no se puede construir
        """
        if not parents:
            return None
        
        # Google Drive normalmente tiene un solo parent, pero puede tener múltiples
        # Usamos el primero (el más común)
        parent_id = parents[0] if parents else None
        if not parent_id:
            return None
        
        # Construir ruta desde el parent hasta el root
        path_parts = []
        current_id = parent_id
        max_depth = 20  # Evitar loops infinitos
        visited = set()  # Evitar loops circulares
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            for depth in range(max_depth):
                if current_id in visited:
                    # Loop detectado, salir
                    break
                visited.add(current_id)
                
                try:
                    # Obtener metadata de la carpeta
                    response = await client.get(
                        f'{self.api_base}/files/{current_id}',
                        headers=self.headers,
                        params={
                            'fields': 'id,name,parents,mimeType'
                        }
                    )
                    response.raise_for_status()
                    folder_data = response.json()
                    
                    folder_name = folder_data.get('name', 'Unknown')
                    folder_mime = folder_data.get('mimeType', '')
                    
                    # Solo agregar si es una carpeta (no el root)
                    if folder_mime == 'application/vnd.google-apps.folder':
                        path_parts.insert(0, folder_name)  # Insertar al inicio para mantener orden
                    
                    # Obtener siguiente parent
                    folder_parents = folder_data.get('parents', [])
                    if not folder_parents:
                        # Llegamos al root (Mi Unidad)
                        break
                    
                    current_id = folder_parents[0]
                    await asyncio.sleep(self.rate_limit_delay)  # Rate limiting
                    
                except Exception as e:
                    logger.debug(f"[METADATA ENRICHER] Error obteniendo carpeta {current_id}: {e}")
                    # Si falla, retornar lo que tengamos hasta ahora
                    break
        
        if path_parts:
            # Construir ruta completa
            return '/' + '/'.join(path_parts)
        
        return None
    
    def _infer_document_type(
        self,
        mime_type: str,
        file_name: str
    ) -> str:
        """
        Inferir el tipo de documento basado en MIME type y nombre.
        
        Returns:
            'document', 'spreadsheet', 'presentation', 'pdf', 'image', 'folder', etc.
        """
        # Google Workspace files
        if mime_type == 'application/vnd.google-apps.document':
            return 'google_doc'
        elif mime_type == 'application/vnd.google-apps.spreadsheet':
            return 'google_sheet'
        elif mime_type == 'application/vnd.google-apps.presentation':
            return 'google_slide'
        elif mime_type == 'application/vnd.google-apps.folder':
            return 'folder'
        elif mime_type == 'application/vnd.google-apps.form':
            return 'google_form'
        elif mime_type == 'application/vnd.google-apps.drawing':
            return 'google_drawing'
        
        # Office files
        elif mime_type.startswith('application/vnd.openxmlformats'):
            if 'wordprocessingml' in mime_type:
                return 'word_doc'
            elif 'spreadsheetml' in mime_type:
                return 'excel_sheet'
            elif 'presentationml' in mime_type:
                return 'powerpoint'
        
        # PDF
        elif mime_type == 'application/pdf':
            return 'pdf'
        
        # Images
        elif mime_type.startswith('image/'):
            return 'image'
        
        # Text files
        elif mime_type.startswith('text/'):
            return 'text_file'
        
        # Por defecto
        else:
            # Intentar inferir por extensión
            if file_name:
                ext = file_name.split('.')[-1].lower()
                if ext in ['doc', 'docx']:
                    return 'word_doc'
                elif ext in ['xls', 'xlsx']:
                    return 'excel_sheet'
                elif ext in ['ppt', 'pptx']:
                    return 'powerpoint'
                elif ext == 'pdf':
                    return 'pdf'
            
            return 'file'
    
    def _parse_iso_timestamp(self, timestamp: Optional[str]) -> Optional[str]:
        """Parsear timestamp de Google Drive a ISO8601."""
        if not timestamp:
            return None
        
        try:
            # Google Drive timestamps están en formato RFC3339
            dt = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
            return dt.isoformat()
        except Exception:
            return timestamp
    
    async def get_file_permissions(self, file_id: str) -> List[Dict[str, Any]]:
        """
        Obtener lista de permisos de un archivo.
        
        Args:
            file_id: ID del archivo
            
        Returns:
            Lista de permisos
        """
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                response = await client.get(
                    f'{self.api_base}/files/{file_id}/permissions',
                    headers=self.headers,
                    params={'fields': 'permissions(id,type,role,emailAddress,displayName)'}
                )
                response.raise_for_status()
                data = response.json()
                
                await asyncio.sleep(self.rate_limit_delay)
                return data.get('permissions', [])
                
            except Exception as e:
                logger.warning(f"[METADATA ENRICHER] No se pudieron obtener permisos de {file_id}: {e}")
                return []

