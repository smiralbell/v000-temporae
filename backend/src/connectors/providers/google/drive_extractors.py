"""
FASE 2: Extractores específicos para Google Drive (Docs, Sheets, Slides).

Encapsula la lógica de extracción de contenido de archivos nativos de Google.
"""
from typing import Dict, Any, Optional
import httpx
from backend.src.utils.logging import get_logger
from backend.src.connectors.providers.google.mime_helper import (
    is_google_native_file,
    get_export_mime
)

logger = get_logger(__name__)


class GoogleDriveExtractors:
    """
    Extractores para diferentes tipos de archivos de Google Drive.
    """
    
    def __init__(self, access_token: str):
        self.access_token = access_token
        self.api_base = 'https://www.googleapis.com/drive/v3'
        self.headers = {
            'Authorization': f'Bearer {access_token}',
            'Accept': 'application/json'
        }
    
    async def extract_google_doc(
        self,
        file_id: str,
        export_format: str = 'docx'
    ) -> Dict[str, Any]:
        """
        Extrae contenido de Google Docs.
        
        Args:
            file_id: ID del documento
            export_format: 'docx', 'pdf', o 'markdown' (default: 'docx')
        
        Returns:
            Dict con content, parsed_structure, metadata
        """
        try:
            # ⚡ Intentar exportar como Markdown primero (si está disponible)
            if export_format == 'markdown':
                try:
                    async with httpx.AsyncClient(timeout=120.0) as client:
                        # Google Drive API no soporta exportación directa a Markdown,
                        # pero intentamos con text/plain y luego convertimos
                        response = await client.get(
                            f'{self.api_base}/files/{file_id}/export',
                            headers=self.headers,
                            params={'mimeType': 'text/plain'}
                        )
                        response.raise_for_status()
                        content = response.text
                        
                        # Si obtenemos texto, ya está limpio (text/plain de Google Docs es más limpio)
                        return {
                            'content': content,
                            'raw_binary': None,
                            'parsed_structure': None,
                            'format': 'markdown',  # Marcar como markdown aunque venga de text/plain
                            'pages': 0
                        }
                except Exception as md_error:
                    logger.debug(f"Error exportando Google Doc {file_id} como markdown, usando fallback: {md_error}")
                    # Continuar con el método normal
            
            # Exportar como DOCX para preservar estructura
            export_mime = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
            if export_format == 'pdf':
                export_mime = 'application/pdf'
            
            async with httpx.AsyncClient(timeout=120.0) as client:
                response = await client.get(
                    f'{self.api_base}/files/{file_id}/export',
                    headers=self.headers,
                    params={'mimeType': export_mime}
                )
                response.raise_for_status()
                
                if export_format == 'pdf':
                    # Parsear PDF para obtener páginas
                    pdf_content = response.content
                    from backend.src.parsers.universal_parser import UniversalParser
                    parser = UniversalParser()
                    parsed = await parser.parse(pdf_content, mime_type='application/pdf')
                    
                    paragraphs = parsed.get('paragraphs', [])
                    content = '\n\n'.join([p.get('text', '') for p in paragraphs if p.get('text')])
                    
                    return {
                        'content': content,
                        'raw_binary': pdf_content,  # Incluir binario para hash
                        'parsed_structure': parsed,
                        'format': 'pdf',
                        'pages': parsed.get('metadata', {}).get('total_pages', 0)
                    }
                else:
                    # DOCX - parsear con UniversalParser
                    docx_content = response.content
                    from backend.src.parsers.universal_parser import UniversalParser
                    parser = UniversalParser()
                    parsed = await parser.parse_bytes(docx_content, mime_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document')
                    
                    paragraphs = parsed.get('paragraphs', [])
                    content = '\n\n'.join([p.get('text', '') for p in paragraphs if p.get('text')])
                    
                    return {
                        'content': content,
                        'raw_binary': docx_content,  # Incluir binario para hash
                        'parsed_structure': parsed,
                        'format': 'docx',
                        'pages': parsed.get('metadata', {}).get('total_pages', 0)
                    }
        except Exception as e:
            logger.error(f"Error extracting Google Doc {file_id}: {e}", exc_info=True)
            # Fallback: texto plano
            return await self._extract_as_text(file_id)
    
    async def extract_google_sheet(
        self,
        file_id: str,
        export_format: str = 'pdf'
    ) -> Dict[str, Any]:
        """
        Extrae contenido de Google Sheets.
        
        Args:
            file_id: ID de la hoja de cálculo
            export_format: 'pdf', 'xlsx', o 'csv' (default: 'pdf' para páginas)
        
        Returns:
            Dict con content, parsed_structure, metadata
        """
        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                if export_format == 'pdf':
                    # Exportar como PDF para obtener páginas (cada hoja = página)
                    response = await client.get(
                        f'{self.api_base}/files/{file_id}/export',
                        headers=self.headers,
                        params={'mimeType': 'application/pdf'}
                    )
                    response.raise_for_status()
                    pdf_content = response.content
                    
                    from backend.src.parsers.universal_parser import UniversalParser
                    parser = UniversalParser()
                    parsed = await parser.parse(pdf_content, mime_type='application/pdf')
                    
                    paragraphs = parsed.get('paragraphs', [])
                    content = '\n\n'.join([p.get('text', '') for p in paragraphs if p.get('text')])
                    
                    return {
                        'content': content,
                        'raw_binary': pdf_content,  # Incluir binario para hash
                        'parsed_structure': parsed,
                        'format': 'pdf',
                        'pages': parsed.get('metadata', {}).get('total_pages', 0)
                    }
                elif export_format == 'xlsx':
                    # Exportar como XLSX
                    response = await client.get(
                        f'{self.api_base}/files/{file_id}/export',
                        headers=self.headers,
                        params={'mimeType': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}
                    )
                    response.raise_for_status()
                    xlsx_content = response.content
                    
                    from backend.src.parsers.universal_parser import UniversalParser
                    parser = UniversalParser()
                    parsed = await parser.parse(xlsx_content, mime_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
                    
                    paragraphs = parsed.get('paragraphs', [])
                    content = '\n\n'.join([p.get('text', '') for p in paragraphs if p.get('text')])
                    
                    return {
                        'content': content,
                        'raw_binary': xlsx_content,  # Incluir binario para hash
                        'parsed_structure': parsed,
                        'format': 'xlsx',
                        'pages': parsed.get('metadata', {}).get('total_pages', 0)
                    }
                else:
                    # CSV como fallback
                    response = await client.get(
                        f'{self.api_base}/files/{file_id}/export',
                        headers=self.headers,
                        params={'mimeType': 'text/csv'}
                    )
                    response.raise_for_status()
                    content = response.text
                    
                    return {
                        'content': content,
                        'raw_binary': None,  # CSV es texto
                        'parsed_structure': None,
                        'format': 'csv',
                        'pages': 0
                    }
        except Exception as e:
            logger.error(f"Error extracting Google Sheet {file_id}: {e}", exc_info=True)
            return {
                'content': '',
                'raw_binary': None,
                'parsed_structure': None,
                'format': 'error',
                'pages': 0
            }
    
    async def extract_google_slide(
        self,
        file_id: str,
        export_format: str = 'pdf'
    ) -> Dict[str, Any]:
        """
        Extrae contenido de Google Slides.
        
        Args:
            file_id: ID de la presentación
            export_format: 'pdf' o 'text' (default: 'pdf' para páginas)
        
        Returns:
            Dict con content, parsed_structure, metadata
        """
        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                if export_format == 'pdf':
                    # Exportar como PDF para obtener páginas (cada slide = página)
                    response = await client.get(
                        f'{self.api_base}/files/{file_id}/export',
                        headers=self.headers,
                        params={'mimeType': 'application/pdf'}
                    )
                    response.raise_for_status()
                    pdf_content = response.content
                    
                    from backend.src.parsers.universal_parser import UniversalParser
                    parser = UniversalParser()
                    parsed = await parser.parse(pdf_content, mime_type='application/pdf')
                    
                    paragraphs = parsed.get('paragraphs', [])
                    content = '\n\n'.join([p.get('text', '') for p in paragraphs if p.get('text')])
                    
                    return {
                        'content': content,
                        'parsed_structure': parsed,
                        'format': 'pdf',
                        'pages': parsed.get('metadata', {}).get('total_pages', 0)
                    }
                else:
                    # Texto plano como fallback
                    return await self._extract_as_text(file_id)
        except Exception as e:
            logger.error(f"Error extracting Google Slide {file_id}: {e}", exc_info=True)
            return {
                'content': '',
                'parsed_structure': None,
                'format': 'error',
                'pages': 0
            }
    
    async def extract_pdf(
        self,
        file_id: str
    ) -> Dict[str, Any]:
        """
        Extrae contenido de PDF.
        
        Args:
            file_id: ID del archivo PDF
        
        Returns:
            Dict con content, parsed_structure, metadata, raw_binary
        """
        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                # Descargar PDF
                response = await client.get(
                    f'{self.api_base}/files/{file_id}',
                    headers=self.headers,
                    params={'alt': 'media'}
                )
                response.raise_for_status()
                pdf_content = response.content
                
                # Parsear PDF
                from backend.src.parsers.universal_parser import UniversalParser
                parser = UniversalParser()
                parsed = await parser.parse_bytes(pdf_content, mime_type='application/pdf')
                
                paragraphs = parsed.get('paragraphs', [])
                content = '\n\n'.join([p.get('text', '') for p in paragraphs if p.get('text')])
                
                return {
                    'content': content,
                    'raw_binary': pdf_content,  # Incluir binario para hash
                    'parsed_structure': parsed,
                    'format': 'pdf',
                    'pages': parsed.get('metadata', {}).get('total_pages', 0)
                }
        except Exception as e:
            logger.error(f"Error extracting PDF {file_id}: {e}", exc_info=True)
            return {
                'content': '',
                'raw_binary': None,
                'parsed_structure': None,
                'format': 'error',
                'pages': 0
            }
    
    async def _extract_as_text(self, file_id: str) -> Dict[str, Any]:
        """Fallback: extraer como texto plano."""
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.get(
                    f'{self.api_base}/files/{file_id}/export',
                    headers=self.headers,
                    params={'mimeType': 'text/plain'}
                )
                response.raise_for_status()
                content = response.text
                
                return {
                    'content': content,
                    'raw_binary': None,  # Texto plano no necesita binario
                    'parsed_structure': None,
                    'format': 'text',
                    'pages': 0
                }
        except Exception as e:
            logger.error(f"Error extracting as text {file_id}: {e}", exc_info=True)
            return {
                'content': '',
                'raw_binary': None,
                'parsed_structure': None,
                'format': 'error',
                'pages': 0
            }
    
    async def extract_content(
        self,
        file_id: str,
        mime_type: str
    ) -> Dict[str, Any]:
        """
        Extrae contenido según el tipo de archivo.
        
        Args:
            file_id: ID del archivo
            mime_type: MIME type del archivo
        
        Returns:
            Dict con content, parsed_structure, metadata
        """
        if mime_type == 'application/vnd.google-apps.document':
            return await self.extract_google_doc(file_id, export_format='pdf')
        elif mime_type == 'application/vnd.google-apps.spreadsheet':
            return await self.extract_google_sheet(file_id, export_format='pdf')
        elif mime_type == 'application/vnd.google-apps.presentation':
            return await self.extract_google_slide(file_id, export_format='pdf')
        elif mime_type == 'application/pdf':
            return await self.extract_pdf(file_id)
        else:
            # Fallback: intentar descargar directamente
            try:
                async with httpx.AsyncClient(timeout=60.0) as client:
                    response = await client.get(
                        f'{self.api_base}/files/{file_id}',
                        headers=self.headers,
                        params={'alt': 'media'}
                    )
                    response.raise_for_status()
                    
                    # Intentar extraer como texto si es texto
                    content_type = response.headers.get('content-type', '')
                    if content_type.startswith('text/'):
                        content = response.text
                        raw_binary = None
                    else:
                        # Archivo binario - guardar binario para hash pero no intentar extraer texto
                        raw_binary = response.content
                        content = ''  # No hay contenido de texto extraíble
                        logger.info(f"Archivo {file_id} es binario (tipo: {content_type}), no se extraerá texto")
                    
                    return {
                        'content': content,
                        'raw_binary': raw_binary,  # Incluir binario para calcular hash
                        'parsed_structure': None,
                        'format': 'raw',
                        'pages': 0
                    }
            except Exception as e:
                logger.error(f"Error extracting content {file_id}: {e}", exc_info=True)
                return {
                    'content': '',
                    'raw_binary': None,
                    'parsed_structure': None,
                    'format': 'error',
                    'pages': 0
                }
