"""
Tenant validation utilities.

Funciones auxiliares para validar y garantizar la propagación correcta de tenant_id
en todo el sistema RAG e ingesta.
"""
from typing import Dict, Any, Optional, List
import uuid
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


def validate_tenant_id(tenant_id: Any, field_name: str = "tenant_id") -> uuid.UUID:
    """
    Validate and convert tenant_id to UUID.
    
    Args:
        tenant_id: Tenant ID (str or UUID)
        field_name: Name of the field (for error messages)
    
    Returns:
        UUID tenant_id
    
    Raises:
        ValueError: If tenant_id is invalid
    
    Example:
        >>> tenant_uuid = validate_tenant_id("550e8400-e29b-41d4-a716-446655440000")
        >>> print(tenant_uuid)
        550e8400-e29b-41d4-a716-446655440000
    """
    if not tenant_id:
        raise ValueError(f"{field_name} cannot be None or empty")
    
    if isinstance(tenant_id, uuid.UUID):
        return tenant_id
    
    try:
        return uuid.UUID(str(tenant_id))
    except (ValueError, AttributeError) as e:
        raise ValueError(f"Invalid {field_name}: {tenant_id}") from e


def ensure_tenant_id_in_metadata(
    metadata: Dict[str, Any],
    tenant_id: uuid.UUID,
    override: bool = False
) -> Dict[str, Any]:
    """
    Ensure tenant_id is present in metadata.
    
    Args:
        metadata: Metadata dict
        tenant_id: Tenant ID to add/verify
        override: If True, override existing tenant_id
    
    Returns:
        Updated metadata dict (new dict, doesn't modify original)
    
    Raises:
        ValueError: If tenant_id mismatch and override=False
    
    Example:
        >>> metadata = {'document_title': 'Test'}
        >>> tenant_id = uuid.UUID("550e8400-e29b-41d4-a716-446655440000")
        >>> updated = ensure_tenant_id_in_metadata(metadata, tenant_id)
        >>> print(updated['tenant_id'])
        550e8400-e29b-41d4-a716-446655440000
    """
    if not metadata:
        metadata = {}
    
    # Crear copia para no mutar el original
    metadata_copy = {**metadata}
    
    existing_tenant_id = metadata_copy.get('tenant_id')
    
    if existing_tenant_id:
        try:
            existing_uuid = uuid.UUID(str(existing_tenant_id))
        except (ValueError, AttributeError) as e:
            # Si el existing_tenant_id no es un UUID válido, tratarlo como inválido
            logger.warning(f"Invalid existing tenant_id in metadata: {existing_tenant_id}, error: {e}")
            # Sobrescribir con el tenant_id correcto
        else:
            # existing_tenant_id es un UUID válido, verificar si coincide
            if existing_uuid != tenant_id:
                if not override:
                    raise ValueError(
                        f"tenant_id mismatch: existing={existing_uuid}, provided={tenant_id}"
                    )
                else:
                    logger.warning(
                        f"Overriding tenant_id in metadata: {existing_uuid} → {tenant_id}"
                    )
    
    metadata_copy['tenant_id'] = str(tenant_id)
    return metadata_copy


def validate_chunk_has_tenant_id(chunk: Dict[str, Any]) -> None:
    """
    Validate that a chunk has tenant_id in metadata.
    
    Args:
        chunk: Chunk dict with 'metadata' key
    
    Raises:
        ValueError: If tenant_id is missing or invalid
    
    Example:
        >>> chunk = {
        ...     'chunk_id': 'abc123',
        ...     'metadata': {'tenant_id': '550e8400-e29b-41d4-a716-446655440000'}
        ... }
        >>> validate_chunk_has_tenant_id(chunk)  # No error
    """
    metadata = chunk.get('metadata', {})
    tenant_id = metadata.get('tenant_id')
    
    if not tenant_id:
        chunk_id = chunk.get('chunk_id', chunk.get('id', 'unknown'))
        raise ValueError(
            f"Chunk {chunk_id} is missing tenant_id in metadata"
        )
    
    # Validate format
    try:
        uuid.UUID(str(tenant_id))
    except (ValueError, AttributeError) as e:
        chunk_id = chunk.get('chunk_id', chunk.get('id', 'unknown'))
        raise ValueError(
            f"Chunk {chunk_id} has invalid tenant_id: {tenant_id}"
        ) from e


def validate_chunks_batch_have_tenant_id(chunks: List[Dict[str, Any]]) -> None:
    """
    Validate that all chunks in a batch have tenant_id in metadata.
    
    Args:
        chunks: List of chunk dicts
    
    Raises:
        ValueError: If any chunk is missing tenant_id or has invalid format
    
    Example:
        >>> chunks = [
        ...     {'chunk_id': '1', 'metadata': {'tenant_id': '550e8400-e29b-41d4-a716-446655440000'}},
        ...     {'chunk_id': '2', 'metadata': {'tenant_id': '550e8400-e29b-41d4-a716-446655440000'}}
        ... ]
        >>> validate_chunks_batch_have_tenant_id(chunks)  # No error
    """
    if not chunks:
        return
    
    errors = []
    for i, chunk in enumerate(chunks):
        try:
            validate_chunk_has_tenant_id(chunk)
        except ValueError as e:
            errors.append(f"Chunk {i}: {str(e)}")
    
    if errors:
        raise ValueError(
            f"{len(errors)}/{len(chunks)} chunks have invalid/missing tenant_id:\n" +
            "\n".join(errors[:5]) +
            (f"\n... and {len(errors) - 5} more" if len(errors) > 5 else "")
        )


def validate_vector_has_tenant_id(vector: Dict[str, Any]) -> None:
    """
    Validate that a vector dict has tenant_id in metadata.
    
    Args:
        vector: Vector dict with 'metadata' key
    
    Raises:
        ValueError: If tenant_id is missing or invalid
    
    Example:
        >>> vector = {
        ...     'chunk_id': 'abc123',
        ...     'embedding': [0.1, 0.2, 0.3],
        ...     'metadata': {'tenant_id': '550e8400-e29b-41d4-a716-446655440000'}
        ... }
        >>> validate_vector_has_tenant_id(vector)  # No error
    """
    metadata = vector.get('metadata', {})
    tenant_id = metadata.get('tenant_id')
    
    if not tenant_id:
        chunk_id = vector.get('chunk_id', 'unknown')
        raise ValueError(
            f"Vector for chunk {chunk_id} is missing tenant_id in metadata"
        )
    
    # Validate format
    try:
        uuid.UUID(str(tenant_id))
    except (ValueError, AttributeError) as e:
        chunk_id = vector.get('chunk_id', 'unknown')
        raise ValueError(
            f"Vector for chunk {chunk_id} has invalid tenant_id: {tenant_id}"
        ) from e


def validate_vectors_batch_have_tenant_id(vectors: List[Dict[str, Any]]) -> None:
    """
    Validate that all vectors in a batch have tenant_id in metadata.
    
    Args:
        vectors: List of vector dicts
    
    Raises:
        ValueError: If any vector is missing tenant_id or has invalid format
    
    Example:
        >>> vectors = [
        ...     {'chunk_id': '1', 'embedding': [0.1], 'metadata': {'tenant_id': '550e8400...'}},
        ...     {'chunk_id': '2', 'embedding': [0.2], 'metadata': {'tenant_id': '550e8400...'}}
        ... ]
        >>> validate_vectors_batch_have_tenant_id(vectors)  # No error
    """
    if not vectors:
        return
    
    errors = []
    for i, vector in enumerate(vectors):
        try:
            validate_vector_has_tenant_id(vector)
        except ValueError as e:
            errors.append(f"Vector {i}: {str(e)}")
    
    if errors:
        raise ValueError(
            f"{len(errors)}/{len(vectors)} vectors have invalid/missing tenant_id:\n" +
            "\n".join(errors[:5]) +
            (f"\n... and {len(errors) - 5} more" if len(errors) > 5 else "")
        )


def ensure_all_same_tenant(items: List[Dict[str, Any]], item_type: str = "item") -> Optional[uuid.UUID]:
    """
    Ensure all items have the same tenant_id.
    
    Args:
        items: List of items (chunks, vectors, etc.) with metadata
        item_type: Type of item (for error messages)
    
    Returns:
        The common tenant_id if all items have the same one, None if list is empty
    
    Raises:
        ValueError: If items have different tenant_ids
    
    Example:
        >>> items = [
        ...     {'metadata': {'tenant_id': '550e8400-e29b-41d4-a716-446655440000'}},
        ...     {'metadata': {'tenant_id': '550e8400-e29b-41d4-a716-446655440000'}}
        ... ]
        >>> tenant_id = ensure_all_same_tenant(items, "chunk")
        >>> print(tenant_id)
        550e8400-e29b-41d4-a716-446655440000
    """
    if not items:
        return None
    
    tenant_ids = set()
    for i, item in enumerate(items):
        metadata = item.get('metadata', {})
        tenant_id = metadata.get('tenant_id')
        
        if not tenant_id:
            raise ValueError(f"{item_type} {i} is missing tenant_id")
        
        try:
            tenant_uuid = uuid.UUID(str(tenant_id))
            tenant_ids.add(tenant_uuid)
        except (ValueError, AttributeError) as e:
            raise ValueError(f"{item_type} {i} has invalid tenant_id: {tenant_id}") from e
    
    if len(tenant_ids) > 1:
        raise ValueError(
            f"Mixed tenant_ids found in {item_type} batch: {tenant_ids}"
        )
    
    return tenant_ids.pop()


def log_tenant_validation(
    operation: str,
    tenant_id: uuid.UUID,
    count: int = 1,
    extra_info: Optional[Dict[str, Any]] = None
):
    """
    Log tenant validation info (útil para debugging y auditoría).
    
    Args:
        operation: Operation name (e.g., "chunk_creation", "vector_upsert")
        tenant_id: Tenant ID
        count: Number of items processed
        extra_info: Additional info to log
    
    Example:
        >>> tenant_id = uuid.UUID("550e8400-e29b-41d4-a716-446655440000")
        >>> log_tenant_validation("chunk_creation", tenant_id, count=10)
    """
    log_data = {
        "operation": operation,
        "tenant_id": str(tenant_id),
        "count": count
    }
    
    if extra_info:
        log_data.update(extra_info)
    
    logger.info(
        f"[TENANT_VALIDATION] {operation}: {count} items for tenant {tenant_id}",
        extra=log_data
    )

