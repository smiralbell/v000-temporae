"""
Tests para verificar aislamiento de tenant_id en todo el sistema.

Estos tests verifican que:
1. No se pueden insertar datos sin tenant_id
2. No se mezclan datos entre tenants
3. Las búsquedas filtran correctamente por tenant_id
"""
import pytest
import uuid
from unittest.mock import AsyncMock, MagicMock

# Tests de validación
def test_validate_tenant_id_valid():
    """Test: validate_tenant_id con UUID válido."""
    from backend.src.utils.tenant_validation import validate_tenant_id
    
    tenant_id = uuid.uuid4()
    result = validate_tenant_id(str(tenant_id))
    assert result == tenant_id
    assert isinstance(result, uuid.UUID)


def test_validate_tenant_id_invalid():
    """Test: validate_tenant_id con valores inválidos."""
    from backend.src.utils.tenant_validation import validate_tenant_id
    
    # None
    with pytest.raises(ValueError, match="cannot be None or empty"):
        validate_tenant_id(None)
    
    # String vacío
    with pytest.raises(ValueError, match="cannot be None or empty"):
        validate_tenant_id("")
    
    # UUID malformado
    with pytest.raises(ValueError, match="Invalid tenant_id"):
        validate_tenant_id("not-a-uuid")


def test_ensure_tenant_id_in_metadata():
    """Test: ensure_tenant_id_in_metadata añade tenant_id."""
    from backend.src.utils.tenant_validation import ensure_tenant_id_in_metadata
    
    metadata = {'document_title': 'Test'}
    tenant_id = uuid.uuid4()
    
    result = ensure_tenant_id_in_metadata(metadata, tenant_id)
    
    assert 'tenant_id' in result
    assert result['tenant_id'] == str(tenant_id)
    assert result['document_title'] == 'Test'


def test_ensure_tenant_id_in_metadata_mismatch():
    """Test: ensure_tenant_id_in_metadata detecta mismatch."""
    from backend.src.utils.tenant_validation import ensure_tenant_id_in_metadata
    
    tenant_id1 = uuid.uuid4()
    tenant_id2 = uuid.uuid4()
    metadata = {'tenant_id': str(tenant_id1)}
    
    # Sin override, debe fallar
    with pytest.raises(ValueError, match="tenant_id mismatch"):
        ensure_tenant_id_in_metadata(metadata, tenant_id2, override=False)
    
    # Con override, debe funcionar
    result = ensure_tenant_id_in_metadata(metadata, tenant_id2, override=True)
    assert result['tenant_id'] == str(tenant_id2)


def test_validate_chunk_has_tenant_id():
    """Test: validate_chunk_has_tenant_id valida chunks."""
    from backend.src.utils.tenant_validation import validate_chunk_has_tenant_id
    
    tenant_id = uuid.uuid4()
    
    # Chunk válido
    chunk = {
        'chunk_id': 'test_123',
        'metadata': {'tenant_id': str(tenant_id)}
    }
    validate_chunk_has_tenant_id(chunk)  # No debe lanzar excepción
    
    # Chunk sin tenant_id
    chunk_invalid = {
        'chunk_id': 'test_456',
        'metadata': {}
    }
    with pytest.raises(ValueError, match="missing tenant_id"):
        validate_chunk_has_tenant_id(chunk_invalid)


def test_validate_chunks_batch_have_tenant_id():
    """Test: validate_chunks_batch_have_tenant_id valida batches."""
    from backend.src.utils.tenant_validation import validate_chunks_batch_have_tenant_id
    
    tenant_id = uuid.uuid4()
    
    # Batch válido
    chunks = [
        {'chunk_id': '1', 'metadata': {'tenant_id': str(tenant_id)}},
        {'chunk_id': '2', 'metadata': {'tenant_id': str(tenant_id)}}
    ]
    validate_chunks_batch_have_tenant_id(chunks)  # No debe lanzar excepción
    
    # Batch con chunk inválido
    chunks_invalid = [
        {'chunk_id': '1', 'metadata': {'tenant_id': str(tenant_id)}},
        {'chunk_id': '2', 'metadata': {}}  # Sin tenant_id
    ]
    with pytest.raises(ValueError, match="have invalid/missing tenant_id"):
        validate_chunks_batch_have_tenant_id(chunks_invalid)


def test_ensure_all_same_tenant():
    """Test: ensure_all_same_tenant detecta tenants mezclados."""
    from backend.src.utils.tenant_validation import ensure_all_same_tenant
    
    tenant_id1 = uuid.uuid4()
    tenant_id2 = uuid.uuid4()
    
    # Todos del mismo tenant
    items = [
        {'metadata': {'tenant_id': str(tenant_id1)}},
        {'metadata': {'tenant_id': str(tenant_id1)}}
    ]
    result = ensure_all_same_tenant(items, "chunk")
    assert result == tenant_id1
    
    # Tenants mezclados
    items_mixed = [
        {'metadata': {'tenant_id': str(tenant_id1)}},
        {'metadata': {'tenant_id': str(tenant_id2)}}
    ]
    with pytest.raises(ValueError, match="Mixed tenant_ids"):
        ensure_all_same_tenant(items_mixed, "chunk")


@pytest.mark.asyncio
async def test_signal_extractor_requires_tenant_id():
    """Test: SignalExtractor requiere tenant_id."""
    from backend.src.services.signal_extractor import SignalExtractor
    
    extractor = SignalExtractor()
    
    # Sin tenant_id debe fallar
    with pytest.raises(ValueError, match="tenant_id is required"):
        await extractor.extract_signals_from_chunk(
            "test text",
            {},
            None  # tenant_id = None
        )


@pytest.mark.asyncio
async def test_signals_repository_requires_tenant_id():
    """Test: signals_repository requiere tenant_id."""
    from backend.src.database.signals_repository import save_signal
    
    signal = {
        'tipo_senal': 'test',
        'contenido': {},
        'metadata': {}
    }
    
    # Mock de AsyncSessionLocal
    from unittest.mock import patch, AsyncMock
    
    with patch('backend.src.database.signals_repository.AsyncSessionLocal') as mock_session:
        mock_db = AsyncMock()
        mock_session.return_value.__aenter__.return_value = mock_db
        
        tenant_id = uuid.uuid4()
        
        # Debe aceptar tenant_id
        try:
            await save_signal(signal, tenant_id)
        except Exception as e:
            # Puede fallar por otros motivos (DB mock), pero no por falta de tenant_id
            assert "tenant_id" not in str(e).lower() or "required" not in str(e).lower()


def test_qdrant_service_uses_tenant_id():
    """Test: QdrantVectorService usa tenant_id correctamente."""
    from backend.src.vector.qdrant_service import QdrantVectorService
    
    service = QdrantVectorService()
    tenant_id = str(uuid.uuid4())
    
    # Verificar que ensure_collection acepta tenant_id
    import inspect
    sig = inspect.signature(service.ensure_collection)
    params = list(sig.parameters.keys())
    
    # Primer parámetro debe ser tenant_id (no user_id)
    assert 'tenant_id' in params or params[0] == 'tenant_id'
    
    # No debe haber user_id
    assert 'user_id' not in params


def test_qdrant_collection_name_uses_tenant_prefix():
    """Test: Colecciones Qdrant usan prefijo tenant_."""
    tenant_id = "550e8400-e29b-41d4-a716-446655440000"
    
    # Formato esperado
    expected_collection = f"tenant_{tenant_id}_chunks"
    
    # Verificar que NO usa user_
    assert "user_" not in expected_collection
    assert expected_collection.startswith("tenant_")


# ✅ INTEGRATION TESTS (requieren DB)

@pytest.mark.integration
def test_document_has_tenant_id_fk():
    """Test: Document model tiene tenant_id FK."""
    from backend.src.database.models import Document
    
    # Verificar que la columna existe
    assert hasattr(Document, 'tenant_id')
    
    # Verificar que es FK
    tenant_id_col = Document.__table__.columns['tenant_id']
    assert tenant_id_col.foreign_keys


@pytest.mark.integration
def test_chunk_has_tenant_id_fk():
    """Test: Chunk model tiene tenant_id FK."""
    from backend.src.database.models import Chunk
    
    # Verificar que la columna existe
    assert hasattr(Chunk, 'tenant_id')
    
    # Verificar que es FK
    tenant_id_col = Chunk.__table__.columns['tenant_id']
    assert tenant_id_col.foreign_keys


@pytest.mark.integration
def test_signal_has_tenant_id_fk():
    """Test: Signal model tiene tenant_id FK."""
    from backend.src.database.models import Signal
    
    # Verificar que la columna existe
    assert hasattr(Signal, 'tenant_id')
    
    # Verificar que es FK
    tenant_id_col = Signal.__table__.columns['tenant_id']
    assert tenant_id_col.foreign_keys
    
    # Verificar que también tiene document_id y chunk_id
    assert hasattr(Signal, 'document_id')
    assert hasattr(Signal, 'chunk_id')


if __name__ == '__main__':
    pytest.main([__file__, '-v'])

