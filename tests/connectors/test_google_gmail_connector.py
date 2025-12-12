"""
FASE 2: Tests para Gmail Connector v1.
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4
from datetime import datetime, timezone

from backend.src.connectors.providers.google.google_gmail_connector import GoogleGmailConnector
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
    return service


@pytest.fixture
def mock_ingestion_service():
    """Mock de IngestionService."""
    service = MagicMock(spec=IngestionService)
    service.ingest_external_document = AsyncMock(return_value={
        'chunks_created': 2,
        'embeddings_generated': 2,
        'vectors_inserted': 2,
        'status': 'completed'
    })
    return service


@pytest.fixture
def mock_connector():
    """Mock de Connector."""
    connector = MagicMock(spec=Connector)
    connector.id = uuid4()
    connector.tenant_id = uuid4()
    connector.type = 'gmail'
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
def mock_gmail_adapter():
    """Mock de GmailAdapter."""
    with patch('backend.src.connectors.providers.google.google_gmail_connector.GmailAdapter') as mock:
        adapter = MagicMock()
        adapter.list_messages = AsyncMock(return_value=['msg1', 'msg2'])
        adapter.get_message = AsyncMock(return_value={
            'message_id': 'msg1',
            'external_id': 'msg1',
            'subject': 'Test Email',
            'from': 'sender@example.com',
            'to': 'recipient@example.com',
            'body_text': 'Email body content',
            'body_html': '<p>Email body content</p>',
            'date_iso': datetime.now(timezone.utc).isoformat(),
            'thread_id': 'thread1',
            'labels': ['INBOX'],
            'snippet': 'Email snippet',
            'attachments': []
        })
        mock.return_value = adapter
        yield adapter


@pytest.fixture
def mock_gmail_parser():
    """Mock de GmailParser."""
    with patch('backend.src.connectors.providers.google.google_gmail_connector.GmailParser') as mock:
        parser = MagicMock()
        parser.parse_email_content = MagicMock(return_value={
            'content': 'Subject: Test Email\nFrom: sender@example.com\n\nEmail body content',
            'parsed_structure': {
                'type': 'email',
                'subject': 'Test Email',
                'from': 'sender@example.com'
            },
            'metadata': {
                'email_type': 'email',
                'has_attachments': False
            }
        })
        mock.return_value = parser
        yield parser


@pytest.mark.asyncio
async def test_gmail_connector_sync_creates_email_documents(
    mock_db_session,
    mock_qdrant_service,
    mock_ingestion_service,
    mock_connector,
    mock_tenant,
    mock_gmail_adapter,
    mock_gmail_parser
):
    """Test que el conector crea documentos de tipo email."""
    from backend.src.repositories.document_repository import DocumentRepository
    
    # Mock de documento creado
    new_doc = MagicMock(spec=Document)
    new_doc.id = uuid4()
    
    with patch.object(DocumentRepository, 'create') as mock_create:
        mock_create = AsyncMock(return_value=new_doc)
        
        # Mock de búsqueda (no existe)
        mock_db_session.execute = AsyncMock(return_value=MagicMock(
            scalar_one_or_none=MagicMock(return_value=None)
        ))
        
        connector = GoogleGmailConnector(
            db_session=mock_db_session,
            qdrant_service=mock_qdrant_service,
            ingestion_service=mock_ingestion_service,
            access_token='test_token',
            tenant_id=mock_connector.tenant_id,
            connector_id=mock_connector.id
        )
        
        result = await connector.sync(mock_connector, mock_tenant, mode='full')
        
        # Verificaciones
        assert result['status'] in ['success', 'partial']
        assert result['documents_created'] >= 0
        assert 'sync_log_id' in result
        
        # Verificar que se llamó a ingest_external_document con connector_type='gmail'
        assert mock_ingestion_service.ingest_external_document.called
        call_args = mock_ingestion_service.ingest_external_document.call_args
        assert call_args.kwargs.get('connector_type') == 'gmail'


@pytest.mark.asyncio
async def test_gmail_connector_creates_document_with_email_type(
    mock_db_session,
    mock_qdrant_service,
    mock_ingestion_service,
    mock_connector,
    mock_tenant,
    mock_gmail_adapter,
    mock_gmail_parser
):
    """Test que los documentos creados tienen file_type='email'."""
    from backend.src.repositories.document_repository import DocumentRepository
    
    new_doc = MagicMock(spec=Document)
    new_doc.id = uuid4()
    
    with patch.object(DocumentRepository, 'create') as mock_create:
        mock_create = AsyncMock(return_value=new_doc)
        
        mock_db_session.execute = AsyncMock(return_value=MagicMock(
            scalar_one_or_none=MagicMock(return_value=None)
        ))
        
        connector = GoogleGmailConnector(
            db_session=mock_db_session,
            qdrant_service=mock_qdrant_service,
            ingestion_service=mock_ingestion_service,
            access_token='test_token',
            tenant_id=mock_connector.tenant_id,
            connector_id=mock_connector.id
        )
        
        await connector.sync(mock_connector, mock_tenant, mode='full')
        
        # Verificar que create fue llamado con file_type='email'
        assert mock_create.called
        call_kwargs = mock_create.call_args.kwargs
        assert call_kwargs.get('file_type') == 'email'
        assert call_kwargs.get('connector_type') == 'gmail'
        assert call_kwargs.get('external_id') is not None
