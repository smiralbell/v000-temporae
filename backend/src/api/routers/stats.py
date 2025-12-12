"""Stats router - Dashboard statistics."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from backend.src.auth.dependencies import get_current_user
from backend.src.database.connection import get_db
from backend.src.database.models import User, Tenant, Connector, Document, Chunk, Chat, ChatMessage

router = APIRouter()


class StatsResponse(BaseModel):
    tenant_name: str
    connections: int
    documents: int
    embeddings: int
    chunks: int
    chat_queries: int


@router.get("/", response_model=StatsResponse)
async def get_stats(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get dashboard statistics for the current tenant."""
    try:
        # Get tenant name
        tenant = await db.scalar(
            select(Tenant).where(Tenant.id == current_user.tenant_id)
        )
        tenant_name = tenant.name if tenant else "Mi Empresa"
        
        # Count connections (active connectors)
        connections_count = await db.scalar(
            select(func.count(Connector.id))
            .where(Connector.tenant_id == current_user.tenant_id)
            .where(Connector.is_active == True)
        ) or 0
        
        # Count documents
        documents_count = await db.scalar(
            select(func.count(Document.id))
            .where(Document.tenant_id == current_user.tenant_id)
        ) or 0
        
        # Count chunks
        chunks_count = await db.scalar(
            select(func.count(Chunk.id))
            .where(Chunk.tenant_id == current_user.tenant_id)
        ) or 0
        
        # Count embeddings (chunks with has_embedding = True)
        embeddings_count = await db.scalar(
            select(func.count(Chunk.id))
            .where(Chunk.tenant_id == current_user.tenant_id)
            .where(Chunk.has_embedding == True)
        ) or 0
        
        # Count chat queries (user messages in chats)
        chat_queries_count = await db.scalar(
            select(func.count(ChatMessage.id))
            .where(ChatMessage.tenant_id == current_user.tenant_id)
            .where(ChatMessage.role == 'user')
        ) or 0
        
        return {
            "tenant_name": tenant_name,
            "connections": connections_count,
            "documents": documents_count,
            "embeddings": embeddings_count,
            "chunks": chunks_count,
            "chat_queries": chat_queries_count
        }
    except Exception as e:
        # En caso de error, devolver valores por defecto
        from backend.src.utils.logging import get_logger
        logger = get_logger(__name__)
        logger.error(f"Error retrieving stats: {e}", exc_info=True)
        return {
            "tenant_name": "Mi Empresa",
            "connections": 0,
            "documents": 0,
            "embeddings": 0,
            "chunks": 0,
            "chat_queries": 0
        }

