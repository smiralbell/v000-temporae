"""
FASE 2: Validadores universales para documentos y chunks.

Valida payloads antes de ingestion para garantizar consistencia.
"""
from typing import Dict, Any, List, Optional
from backend.src.utils.logging import get_logger
from backend.src.utils.metadata_schemas import (
    validate_document_metadata,
    validate_chunk_metadata
)

logger = get_logger(__name__)


def validate_document_payload(document_payload: Dict[str, Any]) -> List[str]:
    """
    Valida payload de documento antes de ingestion.
    
    Campos obligatorios:
    - external_id: ID externo del documento
    - file_type: Tipo de archivo
    - tenant_id: ID del tenant
    - content: Contenido no vacío (o content_hash si no hay content)
    - metadata: Metadata válida contra schema
    - mime_type: MIME type presente
    
    Args:
        document_payload: Payload del documento a validar
    
    Returns:
        Lista de errores (vacía si es válido)
    """
    errors = []
    
    # external_id obligatorio
    if not document_payload.get('external_id'):
        errors.append("Missing required field: external_id")
    
    # file_type obligatorio
    if not document_payload.get('file_type'):
        errors.append("Missing required field: file_type")
    
    # tenant_id obligatorio
    if not document_payload.get('tenant_id'):
        errors.append("Missing required field: tenant_id")
    
    # content no vacío (o content_hash si no hay content)
    content = document_payload.get('content', '')
    content_hash = document_payload.get('content_hash', '')
    if not content and not content_hash:
        errors.append("Missing required field: content or content_hash")
    elif content and len(content.strip()) == 0:
        errors.append("Content cannot be empty")
    
    # mime_type presente
    if not document_payload.get('mime_type'):
        errors.append("Missing required field: mime_type")
    
    # metadata válida contra schema
    metadata = document_payload.get('metadata', {})
    if metadata:
        metadata_errors = validate_document_metadata(metadata)
        if metadata_errors:
            errors.extend([f"Metadata validation error: {e}" for e in metadata_errors])
    
    return errors


def validate_chunk_payloads(chunks: List[Dict[str, Any]]) -> List[str]:
    """
    Valida lista de chunks antes de ingestion.
    
    Validaciones:
    - No tamaño 0
    - Metadatos consistentes
    - Sin duplicados (mismo chunk_index)
    
    Args:
        chunks: Lista de chunks a validar
    
    Returns:
        Lista de errores (vacía si es válido)
    """
    errors = []
    
    # No tamaño 0
    if len(chunks) == 0:
        errors.append("Chunks list cannot be empty")
        return errors
    
    # Validar cada chunk
    chunk_indices = set()
    for idx, chunk in enumerate(chunks):
        # Validar contenido
        content = chunk.get('content', '')
        if not content or len(content.strip()) == 0:
            errors.append(f"Chunk {idx}: content cannot be empty")
        
        # Validar chunk_index
        chunk_index = chunk.get('chunk_index')
        if chunk_index is None:
            errors.append(f"Chunk {idx}: missing chunk_index")
        elif chunk_index in chunk_indices:
            errors.append(f"Chunk {idx}: duplicate chunk_index {chunk_index}")
        else:
            chunk_indices.add(chunk_index)
        
        # Validar metadata
        chunk_metadata = chunk.get('chunk_metadata', {})
        if chunk_metadata:
            metadata_errors = validate_chunk_metadata(chunk_metadata)
            if metadata_errors:
                errors.extend([f"Chunk {idx} metadata error: {e}" for e in metadata_errors])
    
    # Verificar que los índices son consecutivos (opcional pero recomendado)
    if chunk_indices:
        expected_indices = set(range(len(chunks)))
        if chunk_indices != expected_indices:
            missing = expected_indices - chunk_indices
            extra = chunk_indices - expected_indices
            if missing:
                errors.append(f"Missing chunk indices: {sorted(missing)}")
            if extra:
                errors.append(f"Extra chunk indices: {sorted(extra)}")
    
    return errors


def validate_before_ingestion(
    document_payload: Dict[str, Any],
    chunks: Optional[List[Dict[str, Any]]] = None
) -> List[str]:
    """
    Valida documento y chunks antes de ingestion.
    
    Args:
        document_payload: Payload del documento
        chunks: Lista de chunks (opcional)
    
    Returns:
        Lista de errores (vacía si es válido)
    """
    errors = []
    
    # Validar documento
    doc_errors = validate_document_payload(document_payload)
    errors.extend(doc_errors)
    
    # Validar chunks si se proporcionan
    if chunks is not None:
        chunk_errors = validate_chunk_payloads(chunks)
        errors.extend(chunk_errors)
    
    return errors
