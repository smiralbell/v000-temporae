"""
Qdrant test endpoint for debugging.
This endpoint uses EXACTLY the same methods as the production pipeline.

⚠️ DEBUG ONLY - Only loaded in development environment.
"""
from fastapi import APIRouter, Depends, HTTPException, Header
from pydantic import BaseModel
from typing import Optional, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession

from backend.src.database.connection import get_db
from backend.src.auth.dependencies import get_current_user
from backend.src.database.models import User
from backend.src.vector.qdrant_service import QdrantVectorService
from backend.src.embeddings.service import EmbeddingService
from backend.src.utils.logging import get_logger
import uuid
import time

logger = get_logger(__name__)
router = APIRouter()


class QdrantTestRequest(BaseModel):
    """Request model for Qdrant test."""
    text: str


@router.post("/test")
async def test_qdrant_insert(
    request: QdrantTestRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Test endpoint to insert text directly into Qdrant.
    
    Uses EXACTLY the same methods as the production pipeline:
    - Same embedding generation
    - Same upsert_vectors method
    - Same collection structure
    """
    start_time = time.time()
    
    try:
        logger.info("=" * 70)
        logger.info("[QDRANT_TEST] Starting Qdrant test insertion")
        logger.info("=" * 70)
        logger.info(f"[QDRANT_TEST] Text received: {len(request.text)} characters")
        logger.info(f"[QDRANT_TEST] Text preview: {request.text[:100]}...")
        logger.info(f"[QDRANT_TEST] User ID: {current_user.id}")
        logger.info(f"[QDRANT_TEST] Tenant ID: {current_user.tenant_id}")
        
        # 1. Generar embedding usando EXACTAMENTE el mismo método que el pipeline
        logger.info("[QDRANT_TEST] [STEP 1] Generating embedding...")
        embedding_service = EmbeddingService(tenant_id=str(current_user.tenant_id))
        await embedding_service.initialize()
        
        embeddings = await embedding_service.generate([request.text])
        
        if not embeddings or len(embeddings) == 0:
            error_msg = "No se pudo generar embedding"
            logger.error(f"[QDRANT_TEST] [ERROR] {error_msg}")
            return {
                "success": False,
                "id": None,
                "vectorLength": None,
                "qdrantResponse": None,
                "verification": None,
                "errorMessage": error_msg
            }
        
        embedding = embeddings[0]
        dimensions = len(embedding)
        
        logger.info(f"[QDRANT_TEST] [STEP 1] Embedding generated: {dimensions} dimensions")
        logger.info(f"[QDRANT_TEST] [STEP 1] Embedding preview: {embedding[:5]}...")
        
        # 2. Preparar ID: "test_" + timestamp
        test_id = f"test_{int(time.time() * 1000)}"
        logger.info(f"[QDRANT_TEST] [STEP 2] Test ID generated: {test_id}")
        
        # 3. Preparar vector usando EXACTAMENTE el mismo formato que el pipeline real
        user_id = str(current_user.id)
        tenant_id = str(current_user.tenant_id)
        
        vector_data = {
            'chunk_id': test_id,  # Este ID se convertirá a UUID en upsert_vectors
            'document_id': f"test_doc_{int(time.time() * 1000)}",
            'embedding': embedding,  # Mismo embedding que genera el pipeline
            'content': request.text,  # Contenido del texto
            'chunk_index': 0,
            'chunk_type': 'paragraph',
            'metadata': {
                'test': True,
                'text': request.text,
                'source': 'qdrant_tester',
                'tenant_id': tenant_id
            },
            'acl_users': [user_id],  # Mismo formato ACL que el pipeline
            'acl_groups': [],
            'acl_roles': []
        }
        
        logger.info(f"[QDRANT_TEST] [STEP 3] Vector data prepared:")
        logger.info(f"   - chunk_id: {test_id}")
        logger.info(f"   - embedding length: {len(embedding)}")
        logger.info(f"   - content length: {len(request.text)}")
        logger.info(f"   - user_id: {user_id}")
        
        # 4. Asegurar que la colección existe
        logger.info(f"[QDRANT_TEST] [STEP 4] Ensuring collection exists...")
        vector_service = QdrantVectorService()
        
        if not vector_service.available:
            error_msg = "Qdrant no está disponible"
            logger.error(f"[QDRANT_TEST] [ERROR] {error_msg}")
            return {
                "success": False,
                "id": None,
                "vectorLength": None,
                "qdrantResponse": None,
                "verification": None,
                "errorMessage": error_msg
            }
        
        # ✅ Usar tenant_id del usuario autenticado (consistente con arquitectura)
        tenant_id = str(current_user.tenant_id)
        collection_name = f"tenant_{tenant_id}_chunks"
        logger.info(f"[QDRANT_TEST] [STEP 4] Collection name: {collection_name}")
        logger.info(f"[QDRANT_TEST] [STEP 4] Tenant ID: {tenant_id}")
        
        try:
            await vector_service.ensure_collection(tenant_id, dimensions)
            logger.info(f"[QDRANT_TEST] [STEP 4] Collection verified/created: {collection_name}")
        except Exception as coll_error:
            error_msg = f"Error creando/verificando colección: {str(coll_error)}"
            logger.error(f"[QDRANT_TEST] [ERROR] {error_msg}", exc_info=True)
            return {
                "success": False,
                "id": None,
                "vectorLength": None,
                "qdrantResponse": None,
                "verification": None,
                "errorMessage": error_msg
            }
        
        # 5. Insertar en Qdrant usando EXACTAMENTE el mismo método que el pipeline
        logger.info(f"[QDRANT_TEST] [STEP 5] Inserting into Qdrant using upsert_vectors...")
        logger.info(f"[QDRANT_TEST] [STEP 5] Using EXACT same method as production pipeline")
        
        try:
            await vector_service.upsert_vectors(tenant_id, [vector_data])
            logger.info(f"[QDRANT_TEST] [STEP 5] Upsert completed successfully")
            
            # Obtener el ID convertido (porque upsert_vectors convierte a UUID)
            # Necesitamos buscar el punto para obtener el ID real
            from qdrant_client import QdrantClient
            from backend.src.config import settings
            import uuid as uuid_lib
            
            # Convertir test_id a UUID (igual que hace upsert_vectors)
            try:
                point_id_uuid = uuid_lib.UUID(test_id)
                point_id_for_search = str(point_id_uuid)
            except (ValueError, AttributeError):
                namespace_uuid = uuid_lib.UUID('6ba7b810-9dad-11d1-80b4-00c04fd430c8')
                point_id_uuid = uuid_lib.uuid5(namespace_uuid, test_id)
                point_id_for_search = str(point_id_uuid)
            
            logger.info(f"[QDRANT_TEST] [STEP 5] Point ID (converted): {point_id_for_search}")
            
        except Exception as upsert_error:
            error_msg = f"Error en upsert_vectors: {str(upsert_error)}"
            logger.error(f"[QDRANT_TEST] [ERROR] {error_msg}", exc_info=True)
            return {
                "success": False,
                "id": test_id,
                "vectorLength": dimensions,
                "qdrantResponse": None,
                "verification": None,
                "errorMessage": error_msg
            }
        
        # 6. Verificar que se insertó correctamente
        logger.info(f"[QDRANT_TEST] [STEP 6] Verifying insertion...")
        verification_result = None
        
        try:
            client = QdrantClient(url=settings.qdrant_url)
            
            # Buscar el punto por ID
            try:
                point = client.retrieve(
                    collection_name=collection_name,
                    ids=[point_id_for_search]
                )
                
                if point and len(point) > 0:
                    retrieved_point = point[0]
                    logger.info(f"[QDRANT_TEST] [STEP 6] Point found in Qdrant!")
                    logger.info(f"   - ID: {retrieved_point.id}")
                    logger.info(f"   - Vector dimension: {len(retrieved_point.vector) if retrieved_point.vector else 'N/A'}")
                    logger.info(f"   - Payload keys: {list(retrieved_point.payload.keys()) if retrieved_point.payload else 'N/A'}")
                    
                    verification_result = {
                        "found": True,
                        "point_id": str(retrieved_point.id),
                        "vector_dimension": len(retrieved_point.vector) if retrieved_point.vector else None,
                        "payload_keys": list(retrieved_point.payload.keys()) if retrieved_point.payload else [],
                        "content_in_payload": retrieved_point.payload.get('content', '')[:100] if retrieved_point.payload else None
                    }
                else:
                    logger.warning(f"[QDRANT_TEST] [STEP 6] Point not found after insertion")
                    verification_result = {
                        "found": False,
                        "error": "Point not found after insertion"
                    }
            except Exception as retrieve_error:
                logger.error(f"[QDRANT_TEST] [STEP 6] Error retrieving point: {retrieve_error}")
                verification_result = {
                    "found": False,
                    "error": str(retrieve_error)
                }
            
            # También hacer una búsqueda vectorial simple para verificar
            logger.info(f"[QDRANT_TEST] [STEP 6] Performing vector search verification...")
            try:
                search_results = await vector_service.search(
                    tenant_id=tenant_id,
                    query_vector=embedding,  # Buscar con el mismo embedding
                    top_k=1
                )
                
                if search_results and len(search_results) > 0:
                    logger.info(f"[QDRANT_TEST] [STEP 6] Search found {len(search_results)} results")
                    verification_result["search_results"] = len(search_results)
                    verification_result["search_score"] = search_results[0].get('score', 0) if search_results else None
                else:
                    logger.warning(f"[QDRANT_TEST] [STEP 6] Search found no results")
                    verification_result["search_results"] = 0
            except Exception as search_error:
                logger.error(f"[QDRANT_TEST] [STEP 6] Error in search: {search_error}")
                verification_result["search_error"] = str(search_error)
                
        except Exception as verify_error:
            logger.error(f"[QDRANT_TEST] [STEP 6] Error in verification: {verify_error}", exc_info=True)
            verification_result = {
                "found": False,
                "error": str(verify_error)
            }
        
        elapsed_time = time.time() - start_time
        logger.info(f"[QDRANT_TEST] Test completed in {elapsed_time:.2f}s")
        logger.info("=" * 70)
        
        # 7. Preparar respuesta
        response = {
            "success": True,
            "id": point_id_for_search,
            "original_id": test_id,
            "vectorLength": dimensions,
            "qdrantResponse": {
                "collection": collection_name,
                "point_id": point_id_for_search,
                "inserted": True
            },
            "verification": verification_result,
            "errorMessage": None
        }
        
        logger.info(f"[QDRANT_TEST] Response prepared: success={response['success']}, id={response['id']}")
        
        return response
        
    except Exception as e:
        error_msg = f"Error general en test: {str(e)}"
        logger.error(f"[QDRANT_TEST] [ERROR] {error_msg}", exc_info=True)
        return {
            "success": False,
            "id": None,
            "vectorLength": None,
            "qdrantResponse": None,
            "verification": None,
            "errorMessage": error_msg
        }
