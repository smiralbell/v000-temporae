"""
Tests de integración para el pipeline completo de ingesta.
"""
import pytest
import asyncio
from backend.src.ingestion.service import IngestionService
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


@pytest.mark.asyncio
async def test_pipeline_texto_simple():
    """Test del pipeline completo con un texto simple."""
    service = IngestionService("test-tenant")
    
    # Crear contenido de prueba
    content = b"""
    Este es un documento de prueba.
    
    Tiene múltiples párrafos.
    
    Y también tiene headings.
    
    Sección 1
    
    Contenido de la sección 1.
    
    Sección 2
    
    Contenido de la sección 2.
    """
    
    metadata = {
        "file_name": "test.txt",
        "tenant_id": "test-tenant",
        "uploaded_by": "test-user"
    }
    
    result = await service.ingest_document(
        document_id="test-doc-1",
        file_content=content,
        mime_type="text/plain",
        metadata=metadata
    )
    
    assert result is not None
    assert result['status'] == 'completed'
    assert result['chunks_created'] > 0
    assert result['embeddings_generated'] > 0
    # CRÍTICO: Verificar sincronización
    assert result['chunks_created'] == result['embeddings_generated'], \
        f"Mismatch: {result['chunks_created']} chunks vs {result['embeddings_generated']} embeddings"


@pytest.mark.asyncio
async def test_pipeline_preserva_metadata_paginas():
    """Test que verifica que la metadata de páginas se preserva."""
    service = IngestionService("test-tenant")
    
    # Simular parsing con metadata de páginas
    from backend.src.parsers.universal_parser import UniversalParser
    from backend.src.chunking.chunker import ChunkerService
    
    parser = UniversalParser()
    chunker = ChunkerService("test-tenant")
    
    # Crear documento parseado con metadata de páginas
    parsed = {
        "headings": [],
        "paragraphs": [
            {"text": "Contenido página 1", "page": 1, "source": "pdf-text"},
            {"text": "Contenido página 2", "page": 2, "source": "pdf-text"},
            {"text": "Contenido página 3", "page": 3, "source": "pdf-ocr", "has_ocr": True}
        ],
        "tables": [],
        "lists": []
    }
    
    chunks = await chunker.chunk(parsed)
    
    # Verificar que los chunks tienen metadata de páginas
    chunks_with_page = [c for c in chunks if c.metadata and c.metadata.get('page')]
    assert len(chunks_with_page) > 0, "No se preservó metadata de páginas en chunks"
    
    # Verificar que el source se preserva
    chunks_with_source = [c for c in chunks if c.metadata and c.metadata.get('source')]
    assert len(chunks_with_source) > 0, "No se preservó metadata de source en chunks"


@pytest.mark.asyncio
async def test_pipeline_sincronizacion_chunks_embeddings():
    """Test crítico: verificar que chunks y embeddings están sincronizados."""
    service = IngestionService("test-tenant")
    
    # Crear contenido que genere múltiples chunks
    content = b"\n\n".join([
        f"Párrafo {i}. " * 50  # Párrafos largos para generar múltiples chunks
        for i in range(10)
    ])
    
    metadata = {
        "file_name": "test_sync.txt",
        "tenant_id": "test-tenant",
        "uploaded_by": "test-user"
    }
    
    result = await service.ingest_document(
        document_id="test-doc-sync",
        file_content=content,
        mime_type="text/plain",
        metadata=metadata
    )
    
    # CRÍTICO: Verificar sincronización
    assert result['chunks_created'] == result['embeddings_generated'], \
        f"CRITICAL MISMATCH: {result['chunks_created']} chunks vs {result['embeddings_generated']} embeddings"
    
    assert result['chunks_created'] > 0, "Debe haber al menos un chunk"
    assert result['embeddings_generated'] > 0, "Debe haber al menos un embedding"


@pytest.mark.asyncio
async def test_pipeline_documento_largo():
    """Test con documento largo (simulando 200+ páginas)."""
    service = IngestionService("test-tenant")
    
    # Crear contenido largo (simulando documento grande)
    paragraphs = []
    for page in range(1, 201):  # 200 páginas
        paragraphs.append(f"Página {page}. Contenido de la página {page}. " * 20)
    
    content = "\n\n".join(paragraphs).encode('utf-8')
    
    metadata = {
        "file_name": "test_largo.txt",
        "tenant_id": "test-tenant",
        "uploaded_by": "test-user"
    }
    
    result = await service.ingest_document(
        document_id="test-doc-largo",
        file_content=content,
        mime_type="text/plain",
        metadata=metadata
    )
    
    # Verificar que se procesó todo
    assert result['status'] == 'completed'
    assert result['chunks_created'] > 0
    assert result['chunks_created'] == result['embeddings_generated']


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

