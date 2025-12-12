"""Embedding service."""
from typing import List, Dict
import math
import logging

from backend.src.embeddings.providers import BaseEmbeddingProvider, get_provider
from backend.src.utils.constants import (
    EMBEDDING_MAX_TEXT_LENGTH, EMBEDDING_MIN_TEXT_LENGTH
)
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


class EmbeddingService:
    """Service for generating embeddings."""
    
    def __init__(self, tenant_id: str):
        self.tenant_id = tenant_id
        self.provider: BaseEmbeddingProvider = None
        self.config = None
    
    async def initialize(self):
        """Initialize embedding provider for tenant."""
        from backend.src.config import settings
        
        # Prioridad: OpenRouter > OpenAI > Mock
        if settings.openrouter_api_key:
            from backend.src.embeddings.openrouter_provider import OpenRouterProvider
            self.provider = OpenRouterProvider(
                api_key=settings.openrouter_api_key,
                model=settings.openrouter_embedding_model
            )
            logger.info(f"Using OpenRouter with model: {settings.openrouter_embedding_model}")
        elif settings.openai_api_key:
            from backend.src.embeddings.providers import OpenAIProvider
            self.provider = OpenAIProvider(
                api_key=settings.openai_api_key,
                model="text-embedding-3-small"
            )
            logger.info("Using OpenAI directly")
        else:
            # Usar mock provider para testing
            from backend.src.embeddings.providers import OpenAIProvider
            self.provider = OpenAIProvider(api_key="", model="text-embedding-3-small")
            logger.warning("Using MOCK embeddings (testing only). Configure OPENROUTER_API_KEY in .env")
    
    async def generate(
        self,
        texts: List[str],
        normalize: bool = True
    ) -> List[List[float]]:
        """Generate embeddings for texts."""
        if not self.provider:
            await self.initialize()
        
        # Validate texts
        self._validate_texts(texts)
        
        # Generate embeddings
        embeddings = await self.provider.embed(texts)
        
        # Normalize if needed
        if normalize:
            embeddings = [self._normalize(emb) for emb in embeddings]
        
        return embeddings
    
    async def generate_batch(
        self,
        chunks: List[Dict],
        batch_size: int = 200  # OPTIMIZACIÓN: Aumentado de 100 a 200 para más velocidad
    ) -> Dict[str, List[float]]:
        """Generate embeddings for chunks in batches."""
        # Filter chunks that need embedding
        chunks_to_embed = [
            chunk for chunk in chunks
            if not chunk.get('has_embedding', False)
        ]
        
        if not chunks_to_embed:
            return {}
        
        # Generate embeddings in batches
        embeddings = {}
        for i in range(0, len(chunks_to_embed), batch_size):
            batch = chunks_to_embed[i:i + batch_size]
            texts = [chunk['content'] for chunk in batch]
            
            batch_embeddings = await self.generate(texts)
            
            for chunk, embedding in zip(batch, batch_embeddings):
                embeddings[chunk['id']] = embedding
        
        return embeddings
    
    def _validate_texts(self, texts: List[str]):
        """Validate texts before embedding."""
        if not texts:
            raise ValueError("Texts list cannot be empty")
        
        # Validar cada texto
        for i, text in enumerate(texts):
            if not text or not isinstance(text, str):
                raise ValueError(f"Text at index {i} is empty or not a string")
            
            text_len = len(text.strip())
            if text_len < EMBEDDING_MIN_TEXT_LENGTH:
                raise ValueError(
                    f"Text at index {i} is too short: {text_len} chars "
                    f"(minimum: {EMBEDDING_MIN_TEXT_LENGTH})"
                )
            
            if text_len > EMBEDDING_MAX_TEXT_LENGTH:
                logger.warning(
                    f"Text at index {i} is too long: {text_len} chars "
                    f"(maximum: {EMBEDDING_MAX_TEXT_LENGTH}), truncating"
                )
                texts[i] = text[:EMBEDDING_MAX_TEXT_LENGTH]
        
        # Check max tokens per provider
        # TODO: Implement validation based on provider limits
    
    @staticmethod
    def _normalize(vector: List[float]) -> List[float]:
        """Normalize vector to unit length (L2 norm)."""
        norm = math.sqrt(sum(x * x for x in vector))
        return [x / norm for x in vector] if norm > 0 else vector


        return [x / norm for x in vector] if norm > 0 else vector

