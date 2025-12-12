"""Embedding cache for optimizing embedding generation."""
from typing import Dict, List, Optional
import hashlib
import logging

logger = logging.getLogger(__name__)


class EmbeddingCache:
    """Cache for embeddings to avoid regenerating them."""
    
    def __init__(self, tenant_id: str):
        """Initialize embedding cache."""
        self.tenant_id = tenant_id
        self._cache: Dict[str, List[float]] = {}
        logger.debug(f"EmbeddingCache initialized for tenant: {tenant_id}")
    
    def _get_key(self, text: str) -> str:
        """Generate cache key from text."""
        return hashlib.sha256(text.encode('utf-8')).hexdigest()
    
    def get(self, text: str) -> Optional[List[float]]:
        """Get embedding from cache if exists."""
        key = self._get_key(text)
        return self._cache.get(key)
    
    def set(self, text: str, embedding: List[float]):
        """Store embedding in cache."""
        key = self._get_key(text)
        self._cache[key] = embedding
        logger.debug(f"Cached embedding for text (key: {key[:16]}...)")
    
    def clear(self):
        """Clear all cached embeddings."""
        self._cache.clear()
        logger.debug("Embedding cache cleared")
    
    def size(self) -> int:
        """Get number of cached embeddings."""
        return len(self._cache)
    
    def store_embeddings_batch(self, texts: List[str], embeddings: List[List[float]]):
        """Store multiple embeddings in cache."""
        for text, embedding in zip(texts, embeddings):
            self.set(text, embedding)
        logger.debug(f"Stored {len(embeddings)} embeddings in cache")

