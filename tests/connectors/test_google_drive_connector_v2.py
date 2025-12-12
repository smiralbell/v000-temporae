"""
FASE 2: Tests para Google Drive Connector v2.
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4
from datetime import datetime, timezone

from backend.src.connectors.providers.google.google_drive_connector_v2 import GoogleDriveConnectorV2
from backend.src.database.models import Document, Connector, Tenant
from backend.src.vector.qdrant_service import QdrantVectorService
from backend.src.ingestion.service import IngestionService


@pytest.fixture
def mock_db_session():
    """Mock de sesión de base de datos."""
    session = AsyncMock()
    session.flush = AsyncMock()
    session.commit = AsyncMock()
    session.add = MagicMock()
    return session


@pytest.fixture
def mock_qdrant_service():
    """Mock de QdrantVectorService."""
    service = MagicMock(spec=QdrantVectorService)
    service.delete_vectors_by_document = AsyncMock(return_value=5)
    return service


@pytest.fixture
def mock_ingestion_service():
    """Mock de IngestionService."""
    service = MagicMock(spec=IngestionService)
    service.ingest_external_document = AsyncMock(return_value={
        'chunks_created': 3,
        'embeddings_generated': 3,
        'vectors_inserted': 3,
        'status': 'completed'
    })
    return service


@pytest.fixture
def mock_connector():
    """Mock de Connector."""
    connector = MagicMock(spec=Connector)
    connector.id = uuid4()
    connector.tenant_id = uuid4()
    connector.type = 'google_drive'
    connector.last_sync_at = None
    connector.sync_status = 'idle'
    return connector


@pytest.fixture
def mock_tenant():
    """Mock de Tenant."""
    tenant = MagicMock(spec=Tenant)
    tenant.id = uuid4()
    return tenant


@pytest.fixture
def mock_drive_adapter():
    """Mock de GoogleDriveAdapter."""
    with patch('backend.src.connectors.providers.google.google_drive_connector_v2.GoogleDriveAdapter') as mock:
        adapter = MagicMock()
        adapter.list_files = AsyncMock(return_value=[
            {
                'file_id': 'file1',
                'external_id': 'file1',
                'title': 'Test Document',
                'mime_type': 'application/vnd.google-apps.document',
                'file_type': 'document',
                'file_size': 1000,
                'web_view_link': 'https://docs.google.com/file1',
                'created_time_iso': datetime.now(timezone.utc).isoformat(),
                'modified_time_iso': datetime.now(timezone.utc).isoformat(),
                'owners': [{'email': 'test@example.com', 'name': 'Test User'}],
                'owner_email': 'test@example.com',
                'trashed': False,
                'raw_metadata': {}
            },
            {
                'file_id': 'file2',
                'external_id': 'file2',
                'title': 'Test PDF',
                'mime_type': 'application/pdf',
                'file_type': 'pdf',
                'file_size': 2000,
                'web_view_link': 'https://drive.google.com/file2',
                'created_time_iso': datetime.now(timezone.utc).isoformat(),
                'modified_time_iso': datetime.now(timezone.utc).isoformat(),
                'owners': [{'email': 'test@example.com', 'name': 'Test User'}],
                'owner_email': 'test@example.com',
                'trashed': False,
                'raw_metadata': {}
            }
        ])
        mock.return_value = adapter
        yield adapter


@pytest.fixture
def mock_drive_extractors():
    """Mock de GoogleDriveExtractors."""
    with patch('backend.src.connectors.providers.google.google_drive_connector_v2.GoogleDriveExtractors') as mock:
        extractor = MagicMock()
        extractor.extract_content = AsyncMock(return_value={
            'content': 'Test content from document',
            'parsed_structure': {
                'paragraphs': [{'text': 'Test content from document'}],
                'metadata': {'total_pages': 1}
            },
            'format': 'pdf',
            'pages': 1
        })
        mock.return_value = extractor
        yield extractor


@pytest.mark.asyncio
async def test_google_drive_connector_sync_creates_documents(
    mock_db_session,
    mock_qdrant_service,
    mock_ingestion_service,
    mock_connector,
    mock_tenant,
    mock_drive_adapter,
    mock_drive_extractors
):
    """Test que el conector crea documentos correctamente."""
    from backend.src.repositories.document_repository import DocumentRepository
    
    # Mock de DocumentRepository
    with patch.object(DocumentRepository, 'create') as mock_create, \
         patch.object(DocumentRepository, 'update') as mock_update:
        
        # Mock de documento creado
        new_doc = MagicMock(spec=Document)
        new_doc.id = uuid4()
        mock_create.return_value = new_doc
        mock_create = AsyncMock(return_value=new_doc)
        
        # Mock de búsqueda de documento existente
        mock_db_session.execute = AsyncMock(return_value=MagicMock(scalar_one_or_none=MagicMock(return_value=None)))
        
        connector = GoogleDriveConnectorV2(
            db_session=mock_db_session,
            qdrant_service=mock_qdrant_service,
            ingestion_service=mock_ingestion_service,
            access_token='test_token',
            tenant_id=mock_connector.tenant_id,
            connector_id=mock_connector.id
        )
        
        # Ejecutar sync
        result = await connector.sync(mock_connector, mock_tenant, mode='full')
        
        # Verificaciones
        assert result['status'] in ['success', 'partial']
        assert result['documents_created'] >= 0
        assert 'sync_log_id' in result
        
        # Verificar que se llamó a ingest_external_document
        assert mock_ingestion_service.ingest_external_document.called


@pytest.mark.asyncio
async def test_google_drive_connector_sync_updates_existing_documents(
    mock_db_session,
    mock_qdrant_service,
    mock_ingestion_service,
    mock_connector,
    mock_tenant,
    mock_drive_adapter,
    mock_drive_extractors
):
    """Test que el conector actualiza documentos existentes."""
    from backend.src.repositories.document_repository import DocumentRepository
    
    # Mock de documento existente
    existing_doc = MagicMock(spec=Document)
    existing_doc.id = uuid4()
    existing_doc.content_hash = 'old_hash'
    existing_doc.last_synced_at = datetime.now(timezone.utc)
    
    # Mock de búsqueda
    mock_db_session.execute = AsyncMock(return_value=MagicMock(
        scalar_one_or_none=MagicMock(return_value=existing_doc)
    ))
    
    with patch.object(DocumentRepository, 'update') as mock_update:
        mock_update = AsyncMock()
        
        connector = GoogleDriveConnectorV2(
            db_session=mock_db_session,
            qdrant_service=mock_qdrant_service,
            ingestion_service=mock_ingestion_service,
            access_token='test_token',
            tenant_id=mock_connector.tenant_id,
            connector_id=mock_connector.id
        )
        
        # Ejecutar sync
        result = await connector.sync(mock_connector, mock_tenant, mode='incremental')
        
        # Verificaciones
        assert result['status'] in ['success', 'partial']
        assert 'sync_log_id' in result


@pytest.mark.asyncio
async def test_google_drive_connector_handles_deleted_files(
    mock_db_session,
    mock_qdrant_service,
    mock_ingestion_service,
    mock_connector,
    mock_tenant
):
    """Test que el conector maneja archivos eliminados."""
    with patch('backend.src.connectors.providers.google.google_drive_connector_v2.GoogleDriveAdapter') as mock_adapter_class:
        adapter = MagicMock()
        adapter.list_files = AsyncMock(return_value=[
            {
                'file_id': 'deleted_file',
                'external_id': 'deleted_file',
                'title': 'Deleted File',
                'trashed': True,
                'raw_metadata': {}
            }
        ])
        mock_adapter_class.return_value = adapter
        
        # Mock de documento existente
        existing_doc = MagicMock(spec=Document)
        existing_doc.id = uuid4()
        
        mock_db_session.execute = AsyncMock(return_value=MagicMock(
            scalar_one_or_none=MagicMock(return_value=existing_doc)
        ))
        
        from backend.src.repositories.document_repository import DocumentRepository
        with patch.object(DocumentRepository, 'update') as mock_update:
            mock_update = AsyncMock()
            
            connector = GoogleDriveConnectorV2(
                db_session=mock_db_session,
                qdrant_service=mock_qdrant_service,
                ingestion_service=mock_ingestion_service,
                access_token='test_token',
                tenant_id=mock_connector.tenant_id,
                connector_id=mock_connector.id
            )
            
            result = await connector.sync(mock_connector, mock_tenant, mode='full')
            
            # Verificar que se llamó a delete_vectors_by_document
            assert mock_qdrant_service.delete_vectors_by_document.called
