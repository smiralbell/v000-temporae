"""
Tests for embedding service.
"""
import pytest
import asyncio
from backend.src.embeddings.service import EmbeddingService


@pytest.mark.asyncio
async def test_validate_texts_empty():
    """Test that empty texts list raises error."""
    service = EmbeddingService("test-tenant")
    
    with pytest.raises(ValueError, match="Texts list cannot be empty"):
        service._validate_texts([])


@pytest.mark.asyncio
async def test_validate_texts_too_short():
    """Test that texts below minimum length raise error."""
    service = EmbeddingService("test-tenant")
    
    # Empty string should fail
    with pytest.raises(ValueError, match="too short"):
        service._validate_texts([""])


@pytest.mark.asyncio
async def test_validate_texts_too_long():
    """Test that texts above maximum length are truncated."""
    service = EmbeddingService("test-tenant")
    from backend.src.utils.constants import EMBEDDING_MAX_TEXT_LENGTH
    
    # Create text longer than max
    long_text = "Word " * (EMBEDDING_MAX_TEXT_LENGTH // 5 + 100)
    texts = [long_text]
    
    # Should not raise, but truncate
    service._validate_texts(texts)
    
    # Text should be truncated
    assert len(texts[0]) <= EMBEDDING_MAX_TEXT_LENGTH


@pytest.mark.asyncio
async def test_validate_texts_valid():
    """Test that valid texts pass validation."""
    service = EmbeddingService("test-tenant")
    texts = [
        "This is a valid text for embedding.",
        "Another valid text here.",
        "Short text."
    ]
    
    # Should not raise
    service._validate_texts(texts)
    
    # Texts should remain unchanged (if within limits)
    assert len(texts) == 3


@pytest.mark.asyncio
async def test_normalize_vector():
    """Test vector normalization."""
    service = EmbeddingService("test-tenant")
    
    # Test vector
    vector = [1.0, 2.0, 3.0, 4.0]
    normalized = service._normalize(vector)
    
    # Should have same length
    assert len(normalized) == len(vector)
    
    # Should be normalized (L2 norm = 1)
    import math
    norm = math.sqrt(sum(x * x for x in normalized))
    assert abs(norm - 1.0) < 0.0001  # Allow small floating point error


@pytest.mark.asyncio
async def test_normalize_zero_vector():
    """Test normalization of zero vector."""
    service = EmbeddingService("test-tenant")
    
    # Zero vector
    vector = [0.0, 0.0, 0.0]
    normalized = service._normalize(vector)
    
    # Should return original (can't normalize zero vector)
    assert normalized == vector


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

