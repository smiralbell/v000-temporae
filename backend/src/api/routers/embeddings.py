"""Embeddings router."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from typing import List, Optional

from backend.src.auth.jwt import get_current_user
from backend.src.database.models import User
from backend.src.embeddings.service import EmbeddingService

router = APIRouter()


class EmbeddingsRequest(BaseModel):
    texts: List[str]
    model: Optional[str] = None
    normalize: bool = True


class EmbeddingsResponse(BaseModel):
    embeddings: List[List[float]]
    model: str
    dimensions: int
    usage: dict


@router.post("/", response_model=EmbeddingsResponse)
async def generate_embeddings(
    request: EmbeddingsRequest,
    current_user: User = Depends(get_current_user)
):
    """Generate embeddings for texts."""
    embedding_service = EmbeddingService(str(current_user.tenant_id))
    await embedding_service.initialize()
    
    embeddings = await embedding_service.generate(
        texts=request.texts,
        normalize=request.normalize
    )
    
    from backend.src.config import settings
    return {
        "embeddings": embeddings,
        "model": settings.openrouter_embedding_model or "text-embedding-3-small",
        "dimensions": len(embeddings[0]) if embeddings else 0,
        "usage": {
            "total_tokens": sum(len(t.split()) for t in request.texts),
            "prompt_tokens": sum(len(t.split()) for t in request.texts)
        }
    }

