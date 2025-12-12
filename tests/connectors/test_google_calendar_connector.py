"""
FASE 2: Tests para Google Calendar Connector v1.
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4
from datetime import datetime, timezone

from backend.src.connectors.providers.google.google_calendar_connector import GoogleCalendarConnector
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
    connector.type = 'google_calendar'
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
def mock_calendar_adapter():
    """Mock de GoogleCalendarAdapter."""
    with patch('backend.src.connectors.providers.google.google_calendar_connector.GoogleCalendarAdapter') as mock:
        adapter = MagicMock()
        adapter.list_events = AsyncMock(return_value=[
            {
                'event_id': 'event1',
                'external_id': 'event1',
                'summary': 'Test Meeting',
                'description': 'Meeting description',
                'location': 'Conference Room',
                'start_datetime': datetime.now(timezone.utc).isoformat(),
                'end_datetime': (datetime.now(timezone.utc).replace(hour=2)).isoformat(),
                'start_datetime_iso': datetime.now(timezone.utc).isoformat(),
                'end_datetime_iso': (datetime.now(timezone.utc).replace(hour=2)).isoformat(),
                'organizer': {
                    'email': 'organizer@example.com',
                    'name': 'Organizer Name'
                },
                'attendees': [
                    {'email': 'attendee1@example.com', 'name': 'Attendee 1'},
                    {'email': 'attendee2@example.com', 'name': 'Attendee 2'}
                ],
                'all_day': False,
                'status': 'confirmed',
                'raw_metadata': {}
            },
            {
                'event_id': 'event2',
                'external_id': 'event2',
                'summary': 'Another Event',
                'description': 'Another description',
                'location': None,
                'start_datetime': datetime.now(timezone.utc).isoformat(),
                'end_datetime': (datetime.now(timezone.utc).replace(hour=1)).isoformat(),
                'start_datetime_iso': datetime.now(timezone.utc).isoformat(),
                'end_datetime_iso': (datetime.now(timezone.utc).replace(hour=1)).isoformat(),
                'organizer': {
                    'email': 'organizer2@example.com',
                    'name': 'Organizer 2'
                },
                'attendees': [],
                'all_day': False,
                'status': 'confirmed',
                'raw_metadata': {}
            }
        ])
        mock.return_value = adapter
        yield adapter


@pytest.fixture
def mock_calendar_parser():
    """Mock de GoogleCalendarParser."""
    with patch('backend.src.connectors.providers.google.google_calendar_connector.GoogleCalendarParser') as mock:
        parser = MagicMock()
        parser.parse_event_content = MagicMock(return_value={
            'content': 'Event: Test Meeting\nStart: 2024-01-01T10:00:00\nEnd: 2024-01-01T12:00:00\nLocation: Conference Room\n\nMeeting description',
            'parsed_structure': {
                'type': 'event',
                'summary': 'Test Meeting',
                'description': 'Meeting description'
            },
            'metadata': {
                'event_type': 'event',
                'attendees_count': 2,
                'all_day': False
            }
        })
        mock.return_value = parser
        yield parser


@pytest.mark.asyncio
async def test_calendar_connector_sync_creates_event_documents(
    mock_db_session,
    mock_qdrant_service,
    mock_ingestion_service,
    mock_connector,
    mock_tenant,
    mock_calendar_adapter,
    mock_calendar_parser
):
    """Test que el conector crea documentos de tipo event."""
    from backend.src.repositories.document_repository import DocumentRepository
    
    new_doc = MagicMock(spec=Document)
    new_doc.id = uuid4()
    
    with patch.object(DocumentRepository, 'create') as mock_create:
        mock_create = AsyncMock(return_value=new_doc)
        
        mock_db_session.execute = AsyncMock(return_value=MagicMock(
            scalar_one_or_none=MagicMock(return_value=None)
        ))
        
        connector = GoogleCalendarConnector(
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
        
        # Verificar que se llamó a ingest_external_document con connector_type='google_calendar'
        assert mock_ingestion_service.ingest_external_document.called
        call_args = mock_ingestion_service.ingest_external_document.call_args
        assert call_args.kwargs.get('connector_type') == 'google_calendar'


@pytest.mark.asyncio
async def test_calendar_connector_creates_document_with_event_type(
    mock_db_session,
    mock_qdrant_service,
    mock_ingestion_service,
    mock_connector,
    mock_tenant,
    mock_calendar_adapter,
    mock_calendar_parser
):
    """Test que los documentos creados tienen file_type='event' y external_id correcto."""
    from backend.src.repositories.document_repository import DocumentRepository
    
    new_doc = MagicMock(spec=Document)
    new_doc.id = uuid4()
    
    with patch.object(DocumentRepository, 'create') as mock_create:
        mock_create = AsyncMock(return_value=new_doc)
        
        mock_db_session.execute = AsyncMock(return_value=MagicMock(
            scalar_one_or_none=MagicMock(return_value=None)
        ))
        
        connector = GoogleCalendarConnector(
            db_session=mock_db_session,
            qdrant_service=mock_qdrant_service,
            ingestion_service=mock_ingestion_service,
            access_token='test_token',
            tenant_id=mock_connector.tenant_id,
            connector_id=mock_connector.id
        )
        
        await connector.sync(mock_connector, mock_tenant, mode='full')
        
        # Verificar que create fue llamado con file_type='event'
        assert mock_create.called
        call_kwargs = mock_create.call_args.kwargs
        assert call_kwargs.get('file_type') == 'event'
        assert call_kwargs.get('connector_type') == 'google_calendar'
        assert call_kwargs.get('external_id') is not None
        assert call_kwargs.get('external_id') == 'event1'  # Primer evento del mock
