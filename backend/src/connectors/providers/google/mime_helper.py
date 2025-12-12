"""
FASE 2: Helper para manejo de MIME types y tipos de archivo Google.

Convierte MIME types de Google a tipos estándar y extensiones.
"""
from typing import Dict, Optional, Tuple
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


# Mapeo de MIME types de Google a tipos de archivo y extensiones
GOOGLE_MIME_TYPES = {
    # Google Docs
    'application/vnd.google-apps.document': {
        'file_type': 'document',
        'extension': 'docx',
        'export_mime': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    },
    # Google Sheets
    'application/vnd.google-apps.spreadsheet': {
        'file_type': 'spreadsheet',
        'extension': 'xlsx',
        'export_mime': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    },
    # Google Slides
    'application/vnd.google-apps.presentation': {
        'file_type': 'presentation',
        'extension': 'pptx',
        'export_mime': 'application/vnd.openxmlformats-officedocument.presentationml.presentation'
    },
    # Google Forms
    'application/vnd.google-apps.form': {
        'file_type': 'form',
        'extension': 'html',
        'export_mime': 'text/html'
    },
    # Google Drawings
    'application/vnd.google-apps.drawing': {
        'file_type': 'drawing',
        'extension': 'png',
        'export_mime': 'image/png'
    },
    # Google Sites
    'application/vnd.google-apps.site': {
        'file_type': 'site',
        'extension': 'html',
        'export_mime': 'text/html'
    },
    # Google Scripts
    'application/vnd.google-apps.script': {
        'file_type': 'script',
        'extension': 'json',
        'export_mime': 'application/vnd.google-apps.script+json'
    },
    # PDFs
    'application/pdf': {
        'file_type': 'pdf',
        'extension': 'pdf',
        'export_mime': 'application/pdf'
    },
    # Microsoft Word
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document': {
        'file_type': 'document',
        'extension': 'docx',
        'export_mime': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    },
    # Microsoft Excel
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': {
        'file_type': 'spreadsheet',
        'extension': 'xlsx',
        'export_mime': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    },
    # Microsoft PowerPoint
    'application/vnd.openxmlformats-officedocument.presentationml.presentation': {
        'file_type': 'presentation',
        'extension': 'pptx',
        'export_mime': 'application/vnd.openxmlformats-officedocument.presentationml.presentation'
    },
    # Texto plano
    'text/plain': {
        'file_type': 'text',
        'extension': 'txt',
        'export_mime': 'text/plain'
    },
    # HTML
    'text/html': {
        'file_type': 'html',
        'extension': 'html',
        'export_mime': 'text/html'
    },
    # CSV
    'text/csv': {
        'file_type': 'spreadsheet',
        'extension': 'csv',
        'export_mime': 'text/csv'
    },
    # Imágenes
    'image/jpeg': {
        'file_type': 'image',
        'extension': 'jpg',
        'export_mime': 'image/jpeg'
    },
    'image/png': {
        'file_type': 'image',
        'extension': 'png',
        'export_mime': 'image/png'
    },
    'image/gif': {
        'file_type': 'image',
        'extension': 'gif',
        'export_mime': 'image/gif'
    },
}


def get_file_info_from_mime(mime_type: str) -> Dict[str, str]:
    """
    Obtiene información de archivo desde MIME type.
    
    Args:
        mime_type: MIME type del archivo
    
    Returns:
        Dict con file_type, extension, export_mime
    """
    if not mime_type:
        return {
            'file_type': 'unknown',
            'extension': 'bin',
            'export_mime': 'application/octet-stream'
        }
    
    info = GOOGLE_MIME_TYPES.get(mime_type)
    if info:
        return info
    
    # Fallback: intentar inferir desde el MIME type
    if 'document' in mime_type.lower():
        return {
            'file_type': 'document',
            'extension': 'docx',
            'export_mime': mime_type
        }
    elif 'spreadsheet' in mime_type.lower() or 'excel' in mime_type.lower():
        return {
            'file_type': 'spreadsheet',
            'extension': 'xlsx',
            'export_mime': mime_type
        }
    elif 'presentation' in mime_type.lower() or 'powerpoint' in mime_type.lower():
        return {
            'file_type': 'presentation',
            'extension': 'pptx',
            'export_mime': mime_type
        }
    elif 'image' in mime_type.lower():
        return {
            'file_type': 'image',
            'extension': mime_type.split('/')[-1],
            'export_mime': mime_type
        }
    else:
        return {
            'file_type': 'unknown',
            'extension': 'bin',
            'export_mime': mime_type
        }


def get_file_type_from_mime(mime_type: str) -> str:
    """Obtiene el tipo de archivo desde MIME type."""
    return get_file_info_from_mime(mime_type)['file_type']


def get_extension_from_mime(mime_type: str) -> str:
    """Obtiene la extensión desde MIME type."""
    return get_file_info_from_mime(mime_type)['extension']


def get_export_mime(mime_type: str) -> str:
    """Obtiene el MIME type para exportación desde MIME type original."""
    return get_file_info_from_mime(mime_type)['export_mime']


def is_google_native_file(mime_type: str) -> bool:
    """Verifica si es un archivo nativo de Google (Docs, Sheets, Slides)."""
    return mime_type and 'google-apps' in mime_type


def needs_export(mime_type: str) -> bool:
    """Verifica si el archivo necesita exportación (archivos nativos de Google)."""
    return is_google_native_file(mime_type)
