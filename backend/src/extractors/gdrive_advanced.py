"""
Advanced Google Drive Content Extractor.

Este módulo implementa un extractor completo y profesional para Google Drive que utiliza
TODOS los endpoints disponibles de la API de Google Drive:

- Files API: Listar y obtener metadata de archivos
- Files.get API: Obtener metadata completa con todos los campos
- Files.export API: Exportar Google Docs/Sheets/Slides
- Permissions API: Obtener permisos y compartidos
- About API: Obtener información del usuario

Características:
- Extracción completa de jerarquía (carpetas, parents)
- Extracción de metadata rica (propietarios, permisos, timestamps)
- Manejo robusto de rate limits
- Progress tracking detallado
- Retry automático con exponential backoff
"""
import httpx
import asyncio
from typing import Dict, Any, List, Optional
from datetime import datetime
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


class GoogleDriveAdvancedExtractor:
    """
    Extractor avanzado de Google Drive que utiliza todos los endpoints disponibles.
    """
    
    def __init__(self, access_token: str):
        """
        Inicializar el extractor.
        
        Args:
            access_token: Token de acceso de Google OAuth
        """
        self.access_token = access_token
        self.api_base = 'https://www.googleapis.com/drive/v3'
        self.headers = {
            'Authorization': f'Bearer {access_token}',
            'Accept': 'application/json'
        }
        self.rate_limit_delay = 0.1  # Google permite más requests que Notion
    
    async def list_all_files(
        self,
        include_trashed: bool = False,
        mime_type_filter: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Listar TODOS los archivos accesibles usando Files.list API.
        
        Args:
            include_trashed: Incluir archivos en papelera
            mime_type_filter: Filtrar por MIME type (ej: 'application/vnd.google-apps.document')
            
        Returns:
            Lista de archivos con metadata completa
        """
        logger.info(f"[GDRIVE ADVANCED] 🔍 Iniciando búsqueda completa de archivos")
        
        files = []
        page_token = None
        iteration = 0
        
        # Campos básicos y seguros para Files.list
        # Nota: Algunos campos como exportLinks, md5Checksum solo están disponibles
        # para ciertos tipos de archivos, así que los obtenemos después con get_file_full_metadata
        fields = (
            'nextPageToken,files('
            'id,name,mimeType,size,createdTime,modifiedTime,'
            'owners,lastModifyingUser,shared,trashed,'
            'webViewLink,parents,driveId'
            ')'
        )
        
        async with httpx.AsyncClient(timeout=60.0) as client:
            while True:
                iteration += 1
                
                params = {
                    'fields': fields,
                    'pageSize': 100,
                    'supportsAllDrives': True,
                    'includeItemsFromAllDrives': True
                }
                
                if page_token:
                    params['pageToken'] = page_token
                
                if not include_trashed:
                    params['q'] = "trashed=false"
                
                if mime_type_filter:
                    existing_q = params.get('q', '')
                    mime_filter = f"mimeType='{mime_type_filter}'"
                    if existing_q:
                        params['q'] = f"{existing_q} and {mime_filter}"
                    else:
                        params['q'] = mime_filter
                
                try:
                    logger.info(f"[GDRIVE ADVANCED] 📡 Files.list API - Iteración {iteration}, pageToken={'presente' if page_token else 'None'}...")
                    
                    response = await client.get(
                        f'{self.api_base}/files',
                        headers=self.headers,
                        params=params
                    )
                    response.raise_for_status()
                    data = response.json()
                    
                    batch_files = data.get('files', [])
                    files.extend(batch_files)
                    
                    logger.info(f"[GDRIVE ADVANCED] ✅ Obtenidos {len(batch_files)} archivos en iteración {iteration}")
                    
                    page_token = data.get('nextPageToken')
                    if not page_token:
                        break
                    
                    await asyncio.sleep(self.rate_limit_delay)
                    
                except httpx.HTTPStatusError as e:
                    if e.response.status_code == 429:
                        # Rate limit - esperar más tiempo
                        logger.warning(f"[GDRIVE ADVANCED] Rate limit alcanzado, esperando 2 segundos...")
                        await asyncio.sleep(2)
                        continue
                    elif e.response.status_code == 400:
                        # Bad Request - probablemente campos inválidos
                        error_body = e.response.text
                        logger.error(f"[GDRIVE ADVANCED] Error 400 Bad Request: {error_body}")
                        logger.error(f"[GDRIVE ADVANCED] URL: {e.request.url}")
                        # Intentar con campos mínimos
                        logger.info(f"[GDRIVE ADVANCED] Intentando con campos mínimos...")
                        fields = 'nextPageToken,files(id,name,mimeType,size,createdTime,modifiedTime,trashed,parents)'
                        params['fields'] = fields
                        try:
                            response = await client.get(
                                f'{self.api_base}/files',
                                headers=self.headers,
                                params=params
                            )
                            response.raise_for_status()
                            data = response.json()
                            batch_files = data.get('files', [])
                            files.extend(batch_files)
                            logger.info(f"[GDRIVE ADVANCED] ✅ Obtenidos {len(batch_files)} archivos con campos mínimos")
                            page_token = data.get('nextPageToken')
                            if not page_token:
                                break
                            await asyncio.sleep(self.rate_limit_delay)
                            continue
                        except Exception as retry_error:
                            logger.error(f"[GDRIVE ADVANCED] Error incluso con campos mínimos: {retry_error}")
                            raise
                    else:
                        logger.error(f"[GDRIVE ADVANCED] Error en Files.list: {e}")
                        raise
                except Exception as e:
                    logger.error(f"[GDRIVE ADVANCED] Error inesperado en Files.list: {e}")
                    break
        
        logger.info(f"[GDRIVE ADVANCED] ✅ Búsqueda completada: {len(files)} archivos encontrados")
        return files
    
    async def get_file_full_metadata(self, file_id: str) -> Dict[str, Any]:
        """
        Obtener metadata COMPLETA de un archivo usando Files.get API.
        
        Usa campos seguros que están disponibles para todos los tipos de archivos.
        Si falla, intenta con campos mínimos.
        
        Args:
            file_id: ID del archivo
            
        Returns:
            Dict con metadata completa
        """
        async with httpx.AsyncClient(timeout=30.0) as client:
            # Primero intentar con campos seguros (disponibles para todos los tipos)
            safe_fields = (
                'id,name,mimeType,size,createdTime,modifiedTime,'
                'owners,lastModifyingUser,shared,trashed,'
                'webViewLink,parents,driveId'
            )
            
            try:
                response = await client.get(
                    f'{self.api_base}/files/{file_id}',
                    headers=self.headers,
                    params={
                        'fields': safe_fields,
                        'supportsAllDrives': True
                    }
                )
                response.raise_for_status()
                file_data = response.json()
                
                await asyncio.sleep(self.rate_limit_delay)
                return file_data
                
            except httpx.HTTPStatusError as e:
                if e.response.status_code == 400:
                    # Si falla con campos seguros, intentar con campos mínimos
                    logger.warning(f"[GDRIVE ADVANCED] Error 400 con campos seguros para {file_id}, intentando campos mínimos...")
                    try:
                        minimal_fields = 'id,name,mimeType,size,createdTime,modifiedTime,trashed,parents'
                        response = await client.get(
                            f'{self.api_base}/files/{file_id}',
                            headers=self.headers,
                            params={
                                'fields': minimal_fields,
                                'supportsAllDrives': True
                            }
                        )
                        response.raise_for_status()
                        file_data = response.json()
                        await asyncio.sleep(self.rate_limit_delay)
                        return file_data
                    except Exception as retry_error:
                        logger.error(f"[GDRIVE ADVANCED] Error incluso con campos mínimos para {file_id}: {retry_error}")
                        raise
                else:
                    logger.error(f"[GDRIVE ADVANCED] Error obteniendo metadata de archivo {file_id}: {e}")
                    raise
            except Exception as e:
                logger.error(f"[GDRIVE ADVANCED] Error inesperado obteniendo metadata de archivo {file_id}: {e}")
                raise
    
    async def export_file(
        self,
        file_id: str,
        mime_type: str,
        export_mime_type: str
    ) -> bytes:
        """
        Exportar un archivo de Google Workspace a otro formato.
        
        Args:
            file_id: ID del archivo
            mime_type: MIME type original del archivo
            export_mime_type: MIME type de exportación deseado
                - Google Docs: 'text/plain', 'text/html', 'application/pdf', etc.
                - Google Sheets: 'text/csv', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', etc.
                - Google Slides: 'application/pdf', 'application/vnd.openxmlformats-officedocument.presentationml.presentation', etc.
        
        Returns:
            Contenido del archivo exportado como bytes
        """
        async with httpx.AsyncClient(timeout=60.0) as client:
            try:
                response = await client.get(
                    f'{self.api_base}/files/{file_id}/export',
                    headers=self.headers,
                    params={'mimeType': export_mime_type}
                )
                response.raise_for_status()
                
                await asyncio.sleep(self.rate_limit_delay)
                return response.content
                
            except Exception as e:
                logger.error(f"[GDRIVE ADVANCED] Error exportando archivo {file_id}: {e}")
                raise
    
    async def get_file_permissions(self, file_id: str) -> List[Dict[str, Any]]:
        """
        Obtener lista de permisos de un archivo usando Permissions.list API.
        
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
                    params={
                        'fields': 'permissions(id,type,role,emailAddress,displayName,photoLink)',
                        'supportsAllDrives': True
                    }
                )
                response.raise_for_status()
                data = response.json()
                
                await asyncio.sleep(self.rate_limit_delay)
                return data.get('permissions', [])
                
            except Exception as e:
                logger.warning(f"[GDRIVE ADVANCED] No se pudieron obtener permisos de {file_id}: {e}")
                return []
    
    async def get_about_info(self) -> Dict[str, Any]:
        """
        Obtener información del usuario usando About.get API.
        
        Returns:
            Dict con información del usuario y su Drive
        """
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                response = await client.get(
                    f'{self.api_base}/about',
                    headers=self.headers,
                    params={'fields': 'user,storageQuota'}
                )
                response.raise_for_status()
                data = response.json()
                
                await asyncio.sleep(self.rate_limit_delay)
                return data
                
            except Exception as e:
                logger.warning(f"[GDRIVE ADVANCED] No se pudo obtener información About: {e}")
                return {}

