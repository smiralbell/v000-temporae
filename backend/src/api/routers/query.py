"""Query router."""
from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
import logging
import time

from backend.src.auth.jwt import get_current_user
from backend.src.database.models import User
from backend.src.database.connection import get_db
from backend.src.search.service import SearchService
from sqlalchemy import select

router = APIRouter()
logger = logging.getLogger(__name__)


class QueryRequest(BaseModel):
    query: str
    top_k: int = 10
    score_threshold: Optional[float] = None
    filters: Optional[Dict[str, Any]] = None
    conversation_history: Optional[List[Dict[str, str]]] = None


class ModernChatRequest(BaseModel):
    query: str
    top_k: int = 10
    use_reranking: bool = True
    use_compression: bool = True
    use_web_search: bool = False
    conversation_history: Optional[List[Dict[str, str]]] = None
    fast_mode: bool = True  # OPTIMIZACIÓN: Modo rápido activado por defecto (desactiva optimizaciones costosas)
    intelligent_mode: bool = True  # NUEVO: Modo inteligente que detecta cuándo usar RAG


class QueryResponse(BaseModel):
    results: List[Dict[str, Any]]
    total: int
    query_time_ms: int


@router.post("/", response_model=QueryResponse)
async def query(
    request: QueryRequest,
    current_user: User = Depends(get_current_user)
):
    """Vector search with RAG."""
    start_time = time.time()
    search_service = SearchService(str(current_user.tenant_id))
    
    results = await search_service.search(
        query=request.query,
        user_id=str(current_user.id),
        top_k=request.top_k,
        score_threshold=request.score_threshold,
        filters=request.filters
    )
    
    return {
        "results": results,
        "total": len(results),
        "query_time_ms": round((time.time() - start_time) * 1000, 2)
    }


@router.post("/chat")
async def chat(
    request: QueryRequest,
    authorization: str = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """Chat with RAG (optional LLM)."""
    import traceback
    
    # Temporal: permitir sin autenticación para testing
    try:
        if authorization:
            current_user = await get_current_user(authorization, db)
        else:
            # Usuario de prueba temporal
            result = await db.execute(
                select(User).where(User.email == "test@example.com").limit(1)
            )
            current_user = result.scalar_one_or_none()
            if not current_user:
                raise HTTPException(status_code=401, detail="Please run seed_data.py first")
    except HTTPException:
        raise
    except Exception as e:
        # Fallback: usuario de prueba
        result = await db.execute(
            select(User).where(User.email == "test@example.com").limit(1)
        )
        current_user = result.scalar_one_or_none()
        if not current_user:
            raise HTTPException(status_code=401, detail="Please run seed_data.py first")
    
    # Buscar información relevante
    logger.info(f"[INFO] Iniciando búsqueda RAG para: '{request.query}'")
    logger.info(f"   Tenant: {current_user.tenant_id}, User: {current_user.id}")
    
    results = []
    try:
        search_service = SearchService(str(current_user.tenant_id))
        
        logger.debug("Calling search_service.search()...")
        # Búsqueda más agresiva: aumentar top_k para tener más contexto
        search_top_k = (request.top_k or 5) * 2  # Obtener el doble de resultados
        results = await search_service.search(
            query=request.query,
            user_id=str(current_user.id),
            top_k=search_top_k
        )
        
        # Si hay resultados pero son pocos, mantenerlos todos para el LLM
        # Si hay muchos, limitar a los mejores para no saturar el contexto
        if len(results) > 8:
            results = results[:8]  # Máximo 8 chunks para el LLM
        
        logger.info(
            f"Search completed: {len(results)} results found",
            extra={"results_count": len(results), "query": request.query}
        )
        
        if results:
            logger.debug(f"Found {len(results)} results")
            for i, r in enumerate(results[:3], 1):
                content_preview = r.get('content', '')[:100] if r.get('content') else 'No content'
                logger.debug(
                    f"Result {i}: score={r.get('score', 0):.3f}, content='{content_preview}...'"
                )
        else:
            logger.warning("No results found in Qdrant")
            logger.debug("Verifying Qdrant directly...")
            # Debug: verificar Qdrant directamente
            from backend.src.vector.qdrant_service import QdrantVectorService
            vector_service = QdrantVectorService()
            collection_name = f"tenant_{current_user.tenant_id}_chunks"
            if vector_service.available and vector_service.client:
                try:
                    info = vector_service.client.get_collection(collection_name)
                    logger.debug(
                        f"Collection exists: True, Points: {info.points_count if hasattr(info, 'points_count') else 'N/A'}"
                    )
                except Exception as e:
                    logger.debug(f"Collection exists: False ({e})")
            
    except Exception as e:
        logger.error(
            f"ERROR in search: {e}",
            exc_info=True,
            extra={"query": request.query, "user_id": str(current_user.id)}
        )
        # Si hay error en la búsqueda, devolver mensaje útil
        return {
            "response": f"Hubo un error al buscar en los documentos: {str(e)}. Por favor, asegúrate de que hay documentos subidos y procesados.",
            "chunks_used": [],
            "conversation_id": None,
            "total_chunks": 0,
            "error": str(e)
        }
    
    # Generar respuesta usando LLM con RAG
    if not results:
        return {
            "response": "No encontré información relevante en los documentos subidos. Por favor, asegúrate de que hay documentos procesados y que contienen información relacionada con tu pregunta.",
            "chunks_used": [],
            "conversation_id": None,
            "total_chunks": 0,
            "debug": {
                "tenant_id": str(current_user.tenant_id),
                "user_id": str(current_user.id),
                "query": request.query
            }
        }
    
    try:
        from backend.src.llm.openrouter_service import OpenRouterLLMService
        from backend.src.config import settings
        
        logger.info(f"Generating response with LLM using {len(results)} context chunks...")
        
        llm_service = OpenRouterLLMService(
            api_key=settings.openrouter_api_key,
            model=settings.openrouter_chat_model
        )
        
        # Generar respuesta usando LLM con contexto RAG
        response = await llm_service.chat_with_context(
            user_query=request.query,
            context_chunks=results,
            conversation_history=None  # TODO: Implementar historial de conversación
        )
        
        logger.info(f"Response generated: {len(response)} characters")
        
        return {
            "response": response,
            "chunks_used": results,
            "conversation_id": None,
            "total_chunks": len(results)
        }
    except Exception as e:
        logger.error(
            f"ERROR generating response with LLM: {e}",
            exc_info=True,
            extra={"query": request.query, "results_count": len(results)}
        )
        
        # Fallback: respuesta simple si falla el LLM
        if not results:
            response = "No encontré información relevante en los documentos subidos. ¿Puedes reformular tu pregunta o subir más documentos?"
        else:
            # Construir respuesta simple con los chunks encontrados
            response_parts = []
            response_parts.append(f"Encontré {len(results)} fragmento(s) relevante(s) en tus documentos:\n\n")
            
            for i, result in enumerate(results[:3], 1):
                content = result.get('content', '')
                if not content and isinstance(result, dict) and 'payload' in result:
                    content = result['payload'].get('content', '')
                
                if content:
                    if len(content) > 300:
                        content = content[:300] + "..."
                    response_parts.append(f"{i}. {content}\n\n")
            
            response = "".join(response_parts)
            response += "\n\n(Nota: El LLM no está disponible, mostrando resultados directos)"
        
        return {
            "response": response,
            "chunks_used": results,
            "conversation_id": None,
            "total_chunks": len(results),
            "llm_error": str(e)
        }


class AdvancedChatRequest(BaseModel):
    query: str
    top_k: int = 10
    conversation_history: Optional[List[Dict[str, str]]] = None
    use_planning: bool = True
    use_reflection: bool = True
    fast_mode: bool = False


@router.post("/chat/advanced")
async def chat_advanced(
    request: AdvancedChatRequest,
    authorization: str = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Chat con RAG Avanzado (Self-RAG + LightRAG + Agentic RAG).
    
    Combina:
    - Self-RAG: Decisiones reflexivas sobre recuperación y calidad
    - LightRAG: Recuperación dual optimizada (nodo + subgrafo)
    - Agentic RAG: Planificación para queries complejas
    """
    try:
        # Obtener usuario
        if authorization:
            current_user = await get_current_user(authorization, db)
        else:
            result = await db.execute(
                select(User).where(User.email == "test@example.com").limit(1)
            )
            current_user = result.scalar_one_or_none()
            if not current_user:
                raise HTTPException(status_code=401, detail="Please run seed_data.py first")
    except HTTPException:
        raise
    except Exception:
        result = await db.execute(
            select(User).where(User.email == "test@example.com").limit(1)
        )
        current_user = result.scalar_one_or_none()
        if not current_user:
            raise HTTPException(status_code=401, detail="Please run seed_data.py first")
    
    try:
        from backend.src.rag.advanced_rag.advanced_rag_service import AdvancedRAGService
        
        print(f"🚀 [Advanced RAG] Procesando query: '{request.query[:100]}...'")
        print(f"   Tenant: {current_user.tenant_id}, User: {current_user.id}")
        print(f"   Planning: {request.use_planning}, Reflection: {request.use_reflection}, Fast: {request.fast_mode}")
        
        service = AdvancedRAGService(
            tenant_id=str(current_user.tenant_id),
            fast_mode=request.fast_mode
        )
        
        result = await service.query(
            query=request.query,
            user_id=str(current_user.id),
            top_k=request.top_k,
            conversation_history=request.conversation_history,
            use_planning=request.use_planning,
            use_reflection=request.use_reflection
        )
        
        return {
            "response": result.get("response", ""),
            "sources": result.get("sources", []),
            "citations": result.get("citations", []),
            "confidence": result.get("confidence", 0.0),
            "key_concepts_used": result.get("key_concepts_used", []),
            "metadata": result.get("metadata", {}),
            "mode": "advanced_rag"
        }
        
    except Exception as e:
        import traceback
        error_trace = traceback.format_exc()
        print(f"❌ ERROR en Advanced RAG: {error_trace}")
        raise HTTPException(
            status_code=500,
            detail=f"Error en Advanced RAG: {str(e)}"
        )


@router.post("/chat/modern")
async def chat_modern(
    request: ModernChatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Chat inteligente que detecta cuándo usar RAG o modo conversacional:
    - Si es conversacional (saludos, preguntas generales): Solo LLM (como OpenAI)
    - Si requiere información: RAG moderno completo con Reasoning Agent
    """
    import traceback
    
    try:
        # Modo inteligente: detecta automáticamente si necesita RAG
        if request.intelligent_mode:
            try:
                from backend.src.rag.intelligent_chat_service import IntelligentChatService
            except ImportError as import_err:
                error_msg = f"Error importando IntelligentChatService: {str(import_err)}"
                logger.error(f"{error_msg}", exc_info=True)
                # Fallback a RAG directo
                request.intelligent_mode = False
            else:
                logger.info(f"[Intelligent Chat] Modo inteligente activado para: '{request.query}' (Tenant: {current_user.tenant_id}, User: {current_user.id})")
                
                try:
                    intelligent_chat = IntelligentChatService(
                        str(current_user.tenant_id),
                        fast_mode=request.fast_mode,
                        db=db
                    )
                except Exception as init_err:
                    error_msg = f"Error inicializando IntelligentChatService: {str(init_err)}"
                    logger.error(error_msg, exc_info=True)
                    # Fallback a RAG directo
                    request.intelligent_mode = False
                else:
                    try:
                        response = await intelligent_chat.chat(
                            query=request.query,
                            user_id=str(current_user.id),
                            conversation_history=request.conversation_history,
                            top_k=request.top_k,
                            use_reranking=request.use_reranking,
                            use_compression=request.use_compression
                        )
                        logger.info(f"[Intelligent Chat] Respuesta generada (modo: {response.get('mode')})")
                        
                        return {
                            "response": response.get("response", ""),
                            "sources": response.get("sources", []),
                            "confidence": response.get("confidence", 0.0),
                            "citations": response.get("citations", []),
                            "key_concepts_used": response.get("key_concepts_used", []),
                            "pipeline_metadata": response.get("metadata", {}),
                            "conversation_id": None,
                            "mode": response.get("mode", "rag"),
                            "reasoning": response.get("reasoning", {})
                        }
                    except Exception as chat_err:
                        error_msg = f"Error en chat inteligente: {str(chat_err)}"
                        logger.error(error_msg, exc_info=True)
                        # Fallback a RAG directo
                        request.intelligent_mode = False
        
        # Fallback: RAG directo (modo tradicional)
        if not request.intelligent_mode:
            logger.info(f"[Modern RAG] Modo RAG directo para: '{request.query}' (Tenant: {current_user.tenant_id}, User: {current_user.id})")
            
            try:
                from backend.src.rag.modern_rag.modern_rag_service import ModernRAGService
            except ImportError as import_err:
                error_msg = f"Error importando ModernRAGService: {str(import_err)}"
                logger.critical(error_msg, exc_info=True)
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Error de configuración del sistema RAG: {error_msg}. Verifica que todos los módulos estén instalados correctamente."
                )
            
            try:
                modern_rag = ModernRAGService(str(current_user.tenant_id), fast_mode=request.fast_mode)
            except Exception as init_err:
                error_msg = f"Error inicializando ModernRAGService: {str(init_err)}"
                logger.critical(error_msg, exc_info=True)
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Error inicializando el sistema RAG: {error_msg}"
                )
            
            logger.debug(f"Parámetros: top_k={request.top_k}, reranking={request.use_reranking}, compression={request.use_compression}")
            
            try:
                response = await modern_rag.query(
                    query=request.query,
                    user_id=str(current_user.id),
                    top_k=request.top_k,
                    use_reranking=request.use_reranking,
                    use_compression=request.use_compression,
                    use_web_search=request.use_web_search,
                    conversation_history=request.conversation_history,
                    fast_mode=request.fast_mode
                )
                logger.info("[Modern RAG] Respuesta generada exitosamente")
            except Exception as query_err:
                error_msg = f"Error ejecutando query: {str(query_err)}"
                print(f"❌ {error_msg}")
                import traceback
                traceback.print_exc()
                raise HTTPException(
                    status_code=500,
                    detail=f"Error procesando la consulta: {error_msg}. Revisa los logs del servidor para más detalles."
                )
            
            return {
                "response": response.get("response", ""),
                "sources": response.get("sources", []),
                "confidence": response.get("confidence", 0.0),
                "citations": response.get("citations", []),
                "key_concepts_used": response.get("key_concepts_used", []),
                "pipeline_metadata": response.get("pipeline_metadata", {}),
                "conversation_id": None,
                "mode": "rag"
            }
    except HTTPException:
        raise
    except Exception as e:
        error_trace = traceback.format_exc()
        error_type = type(e).__name__
        error_message = str(e)
        
        # Log completo del error
        logger.error(f"\n{'='*60}")
        logger.error(f"[ERROR] ERROR CRITICO en Modern RAG")
        logger.error(f"{'='*60}")
        logger.error(f"Tipo: {error_type}")
        logger.error(f"Mensaje: {error_message}")
        logger.error(f"\nTraceback completo:")
        logger.error(error_trace)
        logger.error(f"{'='*60}\n")
        
        # Determinar si es un error crítico del sistema
        critical_error_types = [
            "ImportError",
            "ModuleNotFoundError", 
            "AttributeError",
            "TypeError",
            "NameError",
            "SyntaxError"
        ]
        
        is_critical = error_type in critical_error_types or any(
            err in error_trace for err in critical_error_types
        )
        
        if is_critical:
            # Error crítico: devolver 500 con detalles
            raise HTTPException(
                status_code=500,
                detail={
                    "error": "Error interno del servidor",
                    "type": error_type,
                    "message": error_message,
                    "hint": "Este es un error de configuración del sistema. Revisa los logs del servidor para más detalles."
                }
            )
        
        # Error de negocio: devolver 200 con mensaje de error
        return {
            "response": f"Lo siento, hubo un error al procesar tu pregunta: {error_message}. Por favor, intenta de nuevo.",
            "sources": [],
            "confidence": 0.0,
            "citations": [],
            "error": error_message,
            "error_type": error_type,
            "conversation_id": None,
            "debug_info": {
                "hint": "Si este error persiste, contacta al soporte con el error_type y message"
            }
        }

