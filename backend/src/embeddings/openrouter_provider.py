"""OpenRouter embedding provider."""
from typing import List
import httpx
import asyncio

from backend.src.embeddings.providers import BaseEmbeddingProvider
from backend.src.config import settings


class OpenRouterProvider(BaseEmbeddingProvider):
    """OpenRouter embedding provider."""
    
    def __init__(self, api_key: str, model: str = "openai/text-embedding-3-small"):
        self.api_key = api_key
        self.model = model
        self.dimensions = self._get_dimensions(model)
        self.base_url = "https://openrouter.ai/api/v1"
    
    async def embed(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings using OpenRouter (optimizado con batches)."""
        if not self.api_key:
            raise ValueError("OpenRouter API key is required")
        
        # Procesar en batches para optimizar (OpenRouter puede manejar hasta 2048 tokens)
        batch_size = 100
        all_embeddings = []
        
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            try:
                # OPTIMIZACIÓN: Timeout más corto (30s) con retry rápido
                async with httpx.AsyncClient(timeout=30.0) as client:
                    response = await client.post(
                        f"{self.base_url}/embeddings",
                        headers={
                            "Authorization": f"Bearer {self.api_key}",
                            "Content-Type": "application/json",
                            "HTTP-Referer": "https://github.com/pipeshub-lite",
                            "X-Title": "PipesHub-Lite"
                        },
                        json={
                            "model": self.model,
                            "input": batch
                        }
                    )
                    response.raise_for_status()
                    data = response.json()
                    batch_embeddings = [item["embedding"] for item in data["data"]]
                    all_embeddings.extend(batch_embeddings)
            except httpx.TimeoutException:
                print(f"⚠️  Timeout en batch {i//batch_size + 1}, reintentando...")
                # Retry una vez con timeout más largo
                try:
                    async with httpx.AsyncClient(timeout=60.0) as client:
                        response = await client.post(
                            f"{self.base_url}/embeddings",
                            headers={
                                "Authorization": f"Bearer {self.api_key}",
                                "Content-Type": "application/json",
                                "HTTP-Referer": "https://github.com/pipeshub-lite",
                                "X-Title": "PipesHub-Lite"
                            },
                            json={
                                "model": self.model,
                                "input": batch
                            }
                        )
                        response.raise_for_status()
                        data = response.json()
                        batch_embeddings = [item["embedding"] for item in data["data"]]
                        all_embeddings.extend(batch_embeddings)
                        print(f"  ✓ Batch {i//batch_size + 1} completado en retry ({len(batch)} textos)")
                except Exception as retry_error:
                    print(f"⚠️  Error en retry del batch {i//batch_size + 1}: {retry_error}")
                    # Generar embeddings mock para este batch
                    mock_embeddings = [[0.0] * self.dimensions for _ in batch]
                    all_embeddings.extend(mock_embeddings)
            except Exception as e:
                print(f"⚠️  Error con OpenRouter embeddings (batch {i//batch_size + 1}): {e}")
                # Generar embeddings mock para este batch
                mock_embeddings = [[0.0] * self.dimensions for _ in batch]
                all_embeddings.extend(mock_embeddings)
        
        return all_embeddings
    
    def get_dimensions(self) -> int:
        return self.dimensions
    
    @staticmethod
    def _get_dimensions(model: str) -> int:
        """Get dimensions for model."""
        dimensions_map = {
            "openai/text-embedding-3-small": 1536,
            "openai/text-embedding-3-large": 3072,
            "openai/text-embedding-ada-002": 1536,
            "baai/bge-large-en-v1.5": 1024,
            "baai/bge-base-en-v1.5": 768,
            "baai/bge-small-en-v1.5": 384,
        }
        
        # Extraer modelo base si está en formato provider/model
        model_key = model.split("/")[-1] if "/" in model else model
        
        # Buscar en el mapa
        for key, dims in dimensions_map.items():
            if key.endswith(model_key) or model_key in key:
                return dims
        
        # Default
        return 1536

