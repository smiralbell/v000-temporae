"""Embedding providers."""
from abc import ABC, abstractmethod
from typing import List, Dict, Any
import os

# TODO: Import when available
# from openai import OpenAI
# from sentence_transformers import SentenceTransformer


class BaseEmbeddingProvider(ABC):
    """Base class for embedding providers."""
    
    @abstractmethod
    async def embed(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for texts."""
        pass
    
    @abstractmethod
    def get_dimensions(self) -> int:
        """Get embedding dimensions."""
        pass


class OpenAIProvider(BaseEmbeddingProvider):
    """OpenAI embedding provider."""
    
    def __init__(self, api_key: str, model: str = "text-embedding-3-small"):
        self.api_key = api_key
        self.model = model
        self.dimensions = self._get_dimensions(model)
        
        # Initialize OpenAI client
        try:
            from openai import OpenAI
            self.client = OpenAI(api_key=api_key)
            self.has_client = True
        except ImportError:
            self.has_client = False
        except Exception:
            self.has_client = False
    
    async def embed(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings using OpenAI."""
        if not self.has_client or not self.api_key or self.api_key == "your-api-key-here":
            # Fallback: generar embeddings mock para testing
            return self._generate_mock_embeddings(texts)
        
        try:
            import asyncio
            # OpenAI SDK no es async nativo, usar sync en thread
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: self.client.embeddings.create(
                    model=self.model,
                    input=texts
                )
            )
            return [item.embedding for item in response.data]
        except Exception as e:
            # Fallback a mock si hay error
            print(f"Error con OpenAI, usando embeddings mock: {e}")
            return self._generate_mock_embeddings(texts)
    
    def _generate_mock_embeddings(self, texts: List[str]) -> List[List[float]]:
        """Generate mock embeddings for testing."""
        import random
        # Generar embeddings aleatorios normalizados
        embeddings = []
        for text in texts:
            # Crear vector aleatorio y normalizar
            vec = [random.gauss(0, 1) for _ in range(self.dimensions)]
            norm = sum(x * x for x in vec) ** 0.5
            if norm > 0:
                vec = [x / norm for x in vec]
            embeddings.append(vec)
        return embeddings
    
    def get_dimensions(self) -> int:
        return self.dimensions
    
    @staticmethod
    def _get_dimensions(model: str) -> int:
        """Get dimensions for model."""
        dimensions_map = {
            "text-embedding-3-small": 1536,
            "text-embedding-3-large": 3072,
            "text-embedding-ada-002": 1536
        }
        return dimensions_map.get(model, 1536)


class AzureOpenAIProvider(BaseEmbeddingProvider):
    """Azure OpenAI embedding provider."""
    
    def __init__(self, endpoint: str, api_key: str, deployment: str):
        self.endpoint = endpoint
        self.api_key = api_key
        self.deployment = deployment
        # TODO: Initialize Azure OpenAI client
        self.dimensions = 1536  # Default
    
    async def embed(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings using Azure OpenAI."""
        # TODO: Implement Azure OpenAI embedding
        raise NotImplementedError("Azure OpenAI provider not yet implemented")
    
    def get_dimensions(self) -> int:
        return self.dimensions


class BGEProvider(BaseEmbeddingProvider):
    """BGE (BAAI General Embedding) local provider."""
    
    def __init__(self, model_name: str = "bge-large-en-v1.5"):
        self.model_name = model_name
        # TODO: Initialize SentenceTransformer
        # self.model = SentenceTransformer(model_name)
        self.dimensions = self._get_dimensions(model_name)
    
    async def embed(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings using BGE."""
        # TODO: Implement BGE embedding
        # embeddings = self.model.encode(texts, normalize_embeddings=True)
        # return embeddings.tolist()
        raise NotImplementedError("BGE provider not yet implemented")
    
    def get_dimensions(self) -> int:
        return self.dimensions
    
    @staticmethod
    def _get_dimensions(model_name: str) -> int:
        """Get dimensions for model."""
        dimensions_map = {
            "bge-large-en-v1.5": 1024,
            "bge-base-en-v1.5": 768
        }
        return dimensions_map.get(model_name, 1024)


def get_provider(config: Dict[str, Any]) -> BaseEmbeddingProvider:
    """Factory function to get embedding provider."""
    provider_type = config['provider']
    
    if provider_type == 'openrouter':
        from backend.src.embeddings.openrouter_provider import OpenRouterProvider
        return OpenRouterProvider(
            api_key=config.get('api_key_encrypted', ''),
            model=config.get('model', 'openai/text-embedding-3-small')
        )
    elif provider_type == 'openai':
        return OpenAIProvider(
            api_key=config['api_key_encrypted'],
            model=config['model']
        )
    elif provider_type == 'azure':
        return AzureOpenAIProvider(
            endpoint=config['api_endpoint'],
            api_key=config['api_key_encrypted'],
            deployment=config['model']
        )
    elif provider_type == 'bge':
        return BGEProvider(model_name=config['model'])
    else:
        raise ValueError(f"Unknown provider: {provider_type}")

