"""
Tests for chunking service.
"""
import pytest
import asyncio
from backend.src.chunking.chunker import ChunkerService, Chunk


@pytest.mark.asyncio
async def test_chunk_simple_document():
    """Test chunking a simple document."""
    chunker = ChunkerService("test-tenant")
    parsed_doc = {
        "headings": [],
        "paragraphs": [
            {"text": "This is the first paragraph. It has some content."},
            {"text": "This is the second paragraph. It also has content."},
            {"text": "This is the third paragraph. More content here."}
        ],
        "tables": [],
        "lists": []
    }
    
    chunks = await chunker.chunk(parsed_doc)
    
    assert chunks is not None
    assert isinstance(chunks, list)
    assert len(chunks) > 0
    
    # All chunks should have content
    for chunk in chunks:
        assert isinstance(chunk, Chunk)
        assert chunk.content is not None
        assert len(chunk.content.strip()) > 0
        assert chunk.chunk_index >= 0


@pytest.mark.asyncio
async def test_chunk_no_empty_chunks():
    """Test that chunker doesn't create empty chunks."""
    chunker = ChunkerService("test-tenant")
    parsed_doc = {
        "headings": [],
        "paragraphs": [
            {"text": "Valid paragraph with content"},
            {"text": ""},  # Empty paragraph
            {"text": "   "},  # Whitespace only
            {"text": "Another valid paragraph"}
        ],
        "tables": [],
        "lists": []
    }
    
    chunks = await chunker.chunk(parsed_doc)
    
    # Should filter out empty chunks
    for chunk in chunks:
        assert len(chunk.content.strip()) >= chunker.config["min_chunk_size"]


@pytest.mark.asyncio
async def test_chunk_respects_max_size():
    """Test that chunks respect maximum size."""
    chunker = ChunkerService("test-tenant")
    # Create a very long paragraph
    long_text = "Word " * 1000  # ~5000 characters
    parsed_doc = {
        "headings": [],
        "paragraphs": [{"text": long_text}],
        "tables": [],
        "lists": []
    }
    
    chunks = await chunker.chunk(parsed_doc)
    
    # All chunks should be within max size (with some tolerance for overlap)
    max_size = chunker.config["max_chunk_size"]
    for chunk in chunks:
        assert len(chunk.content) <= max_size * 1.5  # Allow some tolerance


@pytest.mark.asyncio
async def test_chunk_respects_max_chunks_limit():
    """Test that chunker respects maximum chunks per document."""
    chunker = ChunkerService("test-tenant")
    # Create many small paragraphs to trigger limit
    many_paragraphs = [{"text": f"Paragraph {i}"} for i in range(10000)]
    parsed_doc = {
        "headings": [],
        "paragraphs": many_paragraphs,
        "tables": [],
        "lists": []
    }
    
    chunks = await chunker.chunk(parsed_doc)
    
    # Should not exceed MAX_CHUNKS_PER_DOCUMENT
    max_chunks = chunker.config["max_chunks_per_document"]
    assert len(chunks) <= max_chunks


@pytest.mark.asyncio
async def test_chunk_empty_document():
    """Test chunking an empty document."""
    chunker = ChunkerService("test-tenant")
    parsed_doc = {
        "headings": [],
        "paragraphs": [],
        "tables": [],
        "lists": []
    }
    
    chunks = await chunker.chunk(parsed_doc)
    
    # Should return empty list, not None
    assert chunks is not None
    assert isinstance(chunks, list)
    assert len(chunks) == 0


@pytest.mark.asyncio
async def test_chunk_with_headings():
    """Test chunking a document with headings."""
    chunker = ChunkerService("test-tenant")
    parsed_doc = {
        "headings": [
            {"text": "Section 1", "level": 1},
            {"text": "Section 2", "level": 1}
        ],
        "paragraphs": [
            {"text": "Content for section 1"},
            {"text": "More content for section 1"},
            {"text": "Content for section 2"},
            {"text": "More content for section 2"}
        ],
        "tables": [],
        "lists": []
    }
    
    chunks = await chunker.chunk(parsed_doc)
    
    assert len(chunks) > 0
    # Chunks should preserve heading information in metadata
    for chunk in chunks:
        assert chunk.metadata is not None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

