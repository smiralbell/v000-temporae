"""Export endpoint for Eliseo signal generation."""
from fastapi import APIRouter, Depends, HTTPException
from typing import List, Dict, Any
from uuid import UUID

from backend.src.auth.dependencies import get_current_user
from backend.src.database.models import User
from backend.src.repositories.document_repository import DocumentRepository
from backend.src.vector.qdrant_service import QdrantVectorService
from backend.src.database.connection import get_db_session
from backend.src.utils.logging import get_logger

router = APIRouter(prefix="/export", tags=["Export"])
logger = get_logger(__name__)


@router.get("/tenant/{tenant_id}/document/{document_id}")
async def export_document_for_eliseo(
    tenant_id: str,
    document_id: str,
    current_user: User = Depends(get_current_user),
    db=Depends(get_db_session)
):
    """
    Export complete document with all chunks for Eliseo signal generation.
    
    Returns JSON with:
    - Document metadata
    - All chunks ordered by chunk_index
    - Complete payload for each chunk
    
    See: docs/EXPORT_ELISEO.md
    """
    # 1. Validate tenant access
    if str(current_user.tenant_id) != tenant_id:
        logger.warning(
            f"[EXPORT] Access denied: user tenant {current_user.tenant_id} != requested tenant {tenant_id}",
            extra={"user_id": str(current_user.id), "requested_tenant": tenant_id}
        )
        raise HTTPException(403, "Access denied: Tenant mismatch")
    
    # 2. Get document from Postgres
    try:
        doc = await DocumentRepository.get_by_id(db, UUID(document_id))
    except Exception as e:
        logger.error(f"[EXPORT] Error getting document from Postgres: {e}")
        raise HTTPException(500, f"Error retrieving document: {str(e)}")
    
    if not doc:
        raise HTTPException(404, "Document not found")
    
    if str(doc.tenant_id) != tenant_id:
        logger.warning(
            f"[EXPORT] Access denied: document tenant {doc.tenant_id} != requested tenant {tenant_id}",
            extra={"document_id": document_id, "requested_tenant": tenant_id}
        )
        raise HTTPException(403, "Access denied: Document does not belong to tenant")
    
    # 3. Retrieve all chunks from Qdrant
    qdrant_service = QdrantVectorService()
    
    if not qdrant_service.available:
        logger.error("[EXPORT] Qdrant not available")
        raise HTTPException(503, "Qdrant service not available")
    
    collection_name = f"tenant_{tenant_id}_chunks"
    
    try:
        logger.info(
            f"[EXPORT] Retrieving chunks for document {document_id} from Qdrant",
            extra={"tenant_id": tenant_id, "document_id": document_id, "collection": collection_name}
        )
        
        # Scroll all points for this document
        chunks = []
        offset = None
        scroll_count = 0
        
        while True:
            result = qdrant_service.client.scroll(
                collection_name=collection_name,
                scroll_filter={
                    "must": [
                        {"key": "tenant_id", "match": {"value": tenant_id}},
                        {"key": "document_id", "match": {"value": document_id}}
                    ]
                },
                limit=100,
                offset=offset,
                with_payload=True,
                with_vectors=False  # No need vectors for export
            )
            
            points, offset = result
            scroll_count += 1
            
            logger.debug(f"[EXPORT] Scroll iteration {scroll_count}: retrieved {len(points)} points, offset={offset}")
            
            if not points:
                break
            
            # Extract chunk data from payloads
            for point in points:
                payload = point.payload
                chunks.append({
                    "chunk_id": payload.get("chunk_id"),
                    "chunk_index": payload.get("chunk_index", 0),
                    "page_number": payload.get("page_number"),
                    "content": payload.get("content", ""),
                    "token_count": payload.get("token_count", 0),
                    "char_count": payload.get("char_count", 0),
                    "authors": payload.get("authors", []),
                    "embedding_model": payload.get("embedding_model", ""),
                    "connector_metadata": payload.get("connector_metadata", {})
                })
            
            if offset is None:
                break
        
        logger.info(
            f"[EXPORT] Retrieved {len(chunks)} chunks for document {document_id}",
            extra={"tenant_id": tenant_id, "document_id": document_id, "chunk_count": len(chunks)}
        )
        
        if not chunks:
            logger.warning(f"[EXPORT] No chunks found in Qdrant for document {document_id}")
            raise HTTPException(404, "No chunks found for this document in Qdrant")
        
        # 4. Sort chunks by chunk_index
        chunks.sort(key=lambda x: x["chunk_index"])
        
        # 5. Get document-level metadata from first chunk
        first_chunk_payload = qdrant_service.client.scroll(
            collection_name=collection_name,
            scroll_filter={
                "must": [
                    {"key": "document_id", "match": {"value": document_id}}
                ]
            },
            limit=1,
            with_payload=True,
            with_vectors=False
        )[0]
        
        first_payload = first_chunk_payload[0].payload if first_chunk_payload else None
        
        # 6. Assemble response
        response = {
            "tenant_id": tenant_id,
            "document_id": document_id,
            "document_title": first_payload.get("document_title") if first_payload else doc.title,
            "doc_type": first_payload.get("doc_type") if first_payload else "unknown",
            "source_id": first_payload.get("source_id") if first_payload else doc.source_id,
            "connector": first_payload.get("connector") if first_payload else "unknown",
            "workspace_id": first_payload.get("workspace_id") if first_payload else None,
            "folder_path": first_payload.get("folder_path") if first_payload else None,
            "last_updated_at": first_payload.get("last_updated_at") if first_payload else (doc.last_updated_at.isoformat() if doc.last_updated_at else None),
            "chunk_count": len(chunks),
            "chunks": chunks
        }
        
        logger.info(
            f"[EXPORT] Export successful for document {document_id}: {len(chunks)} chunks",
            extra={"tenant_id": tenant_id, "document_id": document_id, "chunk_count": len(chunks)}
        )
        
        return response
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[EXPORT] Error retrieving chunks from Qdrant: {e}", exc_info=True)
        raise HTTPException(500, f"Error retrieving chunks from Qdrant: {str(e)}")

