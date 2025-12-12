"""Ingestion worker."""
import asyncio
from typing import Dict, Any

from backend.src.ingestion.service import IngestionService


async def process_ingestion_event(event: Dict[str, Any]):
    """Process a document ingestion event."""
    tenant_id = event.get('tenant_id')
    document_id = event.get('document_id')
    
    # TODO: Load document from database
    # TODO: Download file content
    # TODO: Call ingestion service
    
    ingestion_service = IngestionService(tenant_id)
    # result = await ingestion_service.ingest_document(...)
    
    return {'status': 'processed'}


async def main():
    """Main worker loop."""
    # TODO: Implement worker loop
    # Listen to events (Redis, RabbitMQ, or direct queue)
    # Process events asynchronously
    pass


if __name__ == "__main__":
    asyncio.run(main())

