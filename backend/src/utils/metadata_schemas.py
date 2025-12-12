"""
FASE 1: Schemas estandarizados para metadata de documentos y chunks.

Este módulo define los schemas JSON internos que deben seguir
document_metadata y chunk_metadata para garantizar consistencia.
"""
from typing import Dict, Any, Optional, List
from datetime import datetime
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


# ============================================================================
# DOCUMENT METADATA SCHEMA
# ============================================================================

def build_document_metadata(
    source_created_at: Optional[str] = None,
    source_last_modified_at: Optional[str] = None,
    source_created_by: Optional[str] = None,
    source_last_modified_by: Optional[str] = None,
    permissions: Optional[Dict[str, Any]] = None,
    owners: Optional[List[Dict[str, Any]]] = None,
    hierarchy: Optional[Dict[str, Any]] = None,
    connector_raw_metadata: Optional[Dict[str, Any]] = None,
    **additional_fields
) -> Dict[str, Any]:
    """
    Construye document_metadata según schema estandarizado.
    
    FASE 1: Schema unificado para todos los conectores.
    
    Campos obligatorios (siempre presentes, pueden ser None):
    - source_created_at: ISO8601 timestamp de creación en fuente
    - source_last_modified_at: ISO8601 timestamp de última modificación
    - source_created_by: ID/email del creador en fuente
    - source_last_modified_by: ID/email del último modificador
    - permissions: Dict con permisos (users, groups, roles)
    - owners: Lista de propietarios [{id, email, name}]
    - hierarchy: Dict con estructura jerárquica (folder_path, workspace_id, etc.)
    - connector_raw_metadata: Metadata cruda del conector (sin procesar)
    
    Args:
        source_created_at: Timestamp ISO8601
        source_last_modified_at: Timestamp ISO8601
        source_created_by: ID o email del creador
        source_last_modified_by: ID o email del último modificador
        permissions: {users: [], groups: [], roles: []}
        owners: [{id: str, email: str, name: str}]
        hierarchy: {folder_path: str, workspace_id: str, parents: []}
        connector_raw_metadata: Dict con metadata cruda del conector
        **additional_fields: Campos adicionales específicos del conector
    
    Returns:
        Dict con document_metadata estandarizado
    """
    metadata = {
        # Campos obligatorios (siempre presentes)
        "source_created_at": source_created_at,
        "source_last_modified_at": source_last_modified_at,
        "source_created_by": source_created_by,
        "source_last_modified_by": source_last_modified_by,
        "permissions": permissions or {"users": [], "groups": [], "roles": []},
        "owners": owners or [],
        "hierarchy": hierarchy or {},
        "connector_raw_metadata": connector_raw_metadata or {},
    }
    
    # Agregar campos adicionales
    metadata.update(additional_fields)
    
    return metadata


def validate_document_metadata(metadata: Dict[str, Any]) -> List[str]:
    """
    Valida que document_metadata tenga la estructura correcta.
    
    Returns:
        Lista de errores (vacía si es válido)
    """
    errors = []
    
    # Verificar que los campos obligatorios existen (pueden ser None)
    required_fields = [
        "source_created_at",
        "source_last_modified_at",
        "source_created_by",
        "source_last_modified_by",
        "permissions",
        "owners",
        "hierarchy",
        "connector_raw_metadata"
    ]
    
    for field in required_fields:
        if field not in metadata:
            errors.append(f"Missing required field: {field}")
    
    # Validar tipos
    if "permissions" in metadata and not isinstance(metadata["permissions"], dict):
        errors.append("permissions must be a dict")
    
    if "owners" in metadata and not isinstance(metadata["owners"], list):
        errors.append("owners must be a list")
    
    if "hierarchy" in metadata and not isinstance(metadata["hierarchy"], dict):
        errors.append("hierarchy must be a dict")
    
    if "connector_raw_metadata" in metadata and not isinstance(metadata["connector_raw_metadata"], dict):
        errors.append("connector_raw_metadata must be a dict")
    
    return errors


# ============================================================================
# CHUNK METADATA SCHEMA
# ============================================================================

def build_chunk_metadata(
    page_number: Optional[int] = None,
    heading: Optional[str] = None,
    heading_level: Optional[int] = None,
    section: Optional[str] = None,
    source: str = "unknown",
    has_text: bool = True,
    has_ocr: bool = False,
    position: Optional[Dict[str, int]] = None,
    **additional_fields
) -> Dict[str, Any]:
    """
    Construye chunk_metadata según schema estandarizado.
    
    FASE 1: Schema unificado para todos los chunks.
    
    Campos obligatorios:
    - page_number: Número de página (puede ser None)
    - heading: Heading más cercano (puede ser None)
    - heading_level: Nivel del heading 1-6 (puede ser None)
    - section: Sección del documento (puede ser None)
    - source: 'pdf-text', 'pdf-ocr', 'pdf-hybrid', 'docx', 'xlsx', etc.
    - has_text: Si tiene texto nativo
    - has_ocr: Si tiene OCR
    - position: {start_char: int, end_char: int}
    
    Args:
        page_number: Número de página/sheet/slide
        heading: Texto del heading más cercano
        heading_level: Nivel 1-6
        section: Nombre de la sección
        source: Fuente del contenido
        has_text: Si tiene texto nativo
        has_ocr: Si tiene OCR
        position: Posición en el documento
        **additional_fields: Campos adicionales específicos
    
    Returns:
        Dict con chunk_metadata estandarizado
    """
    metadata = {
        # Campos obligatorios
        "page_number": page_number,
        "heading": heading,
        "heading_level": heading_level,
        "section": section,
        "source": source,
        "has_text": has_text,
        "has_ocr": has_ocr,
        "position": position or {},
    }
    
    # Agregar campos adicionales
    metadata.update(additional_fields)
    
    return metadata


def validate_chunk_metadata(metadata: Dict[str, Any]) -> List[str]:
    """
    Valida que chunk_metadata tenga la estructura correcta.
    
    Returns:
        Lista de errores (vacía si es válido)
    """
    errors = []
    
    # Verificar campos obligatorios
    required_fields = [
        "source",
        "has_text",
        "has_ocr"
    ]
    
    for field in required_fields:
        if field not in metadata:
            errors.append(f"Missing required field: {field}")
    
    # Validar tipos
    if "has_text" in metadata and not isinstance(metadata["has_text"], bool):
        errors.append("has_text must be a boolean")
    
    if "has_ocr" in metadata and not isinstance(metadata["has_ocr"], bool):
        errors.append("has_ocr must be a boolean")
    
    if "source" in metadata and not isinstance(metadata["source"], str):
        errors.append("source must be a string")
    
    if "position" in metadata and not isinstance(metadata["position"], dict):
        errors.append("position must be a dict")
    
    return errors


# ============================================================================
# HELPERS PARA CONVERSIÓN
# ============================================================================

def normalize_document_metadata_from_connector(
    connector_type: str,
    raw_metadata: Dict[str, Any],
    enriched_metadata: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Normaliza metadata de un conector al schema estandarizado.
    
    Args:
        connector_type: 'google_drive', 'notion', 'slack', etc.
        raw_metadata: Metadata cruda del conector
        enriched_metadata: Metadata enriquecida (opcional)
    
    Returns:
        Dict con document_metadata estandarizado
    """
    enriched = enriched_metadata or {}
    
    # Extraer timestamps
    timestamps = enriched.get('timestamps', {}) or raw_metadata.get('timestamps', {})
    source_created_at = (
        timestamps.get('created_at_iso') or 
        timestamps.get('created_at') or
        raw_metadata.get('created_time')
    )
    source_last_modified_at = (
        timestamps.get('modified_at_iso') or 
        timestamps.get('modified_at') or
        raw_metadata.get('modified_time')
    )
    
    # Extraer creador y modificador
    owners = enriched.get('owners', []) or raw_metadata.get('owners', [])
    last_modifying_user = enriched.get('last_modifying_user', {}) or raw_metadata.get('last_modifying_user', {})
    
    source_created_by = None
    if owners:
        first_owner = owners[0]
        source_created_by = first_owner.get('email') or first_owner.get('emailAddress') or first_owner.get('id')
    
    source_last_modified_by = None
    if last_modifying_user:
        source_last_modified_by = (
            last_modifying_user.get('email') or 
            last_modifying_user.get('emailAddress') or 
            last_modifying_user.get('id')
        )
    
    # Extraer permisos
    permissions = {
        "users": raw_metadata.get('acl', {}).get('users', []) or [],
        "groups": raw_metadata.get('acl', {}).get('groups', []) or [],
        "roles": raw_metadata.get('acl', {}).get('roles', []) or []
    }
    
    # Extraer jerarquía
    hierarchy = enriched.get('hierarchy', {}) or raw_metadata.get('hierarchy', {})
    
    return build_document_metadata(
        source_created_at=source_created_at,
        source_last_modified_at=source_last_modified_at,
        source_created_by=source_created_by,
        source_last_modified_by=source_last_modified_by,
        permissions=permissions,
        owners=owners,
        hierarchy=hierarchy,
        connector_raw_metadata=raw_metadata
    )


def normalize_chunk_metadata_from_parser(
    parsed_metadata: Dict[str, Any],
    chunk_type: str = "paragraph"
) -> Dict[str, Any]:
    """
    Normaliza metadata de un parser al schema estandarizado.
    
    Args:
        parsed_metadata: Metadata del parser
        chunk_type: Tipo de chunk ('paragraph', 'heading', 'table', 'list')
    
    Returns:
        Dict con chunk_metadata estandarizado
    """
    # Extraer page_number de diferentes fuentes
    page_number = (
        parsed_metadata.get('page') or
        parsed_metadata.get('page_number') or
        parsed_metadata.get('sheet_number') or
        parsed_metadata.get('slide')
    )
    
    return build_chunk_metadata(
        page_number=page_number,
        heading=parsed_metadata.get('heading'),
        heading_level=parsed_metadata.get('heading_level'),
        section=parsed_metadata.get('section'),
        source=parsed_metadata.get('source', 'unknown'),
        has_text=parsed_metadata.get('has_text', True),
        has_ocr=parsed_metadata.get('has_ocr', False),
        position=parsed_metadata.get('position', {})
    )
