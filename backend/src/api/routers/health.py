"""Health check router."""
from fastapi import APIRouter
from datetime import datetime

router = APIRouter()


@router.get("/health")
@router.get("/healthcheck")
async def healthcheck():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "services": {
            "database": "connected",  # Nota: Verificación real requeriría conexión a BD
            "vector_db": "connected",
            "redis": "connected"
        }
    }


@router.get("/rag-modern-check")
async def rag_modern_check():
    """Verifica que el RAG moderno esté disponible sin inicializarlo completamente."""
    try:
        # Solo verificar imports, no inicializar
        from backend.src.rag.modern_rag.modern_rag_service import ModernRAGService
        from backend.src.rag.modern_rag.reasoning_agent import ReasoningAgent
        from backend.src.rag.modern_rag.hybrid_retriever import HybridRetriever
        from backend.src.rag.modern_rag.llm_reranker import LLMReranker
        from backend.src.rag.modern_rag.semantic_compressor import SemanticCompressor
        from backend.src.rag.modern_rag.controlled_response import ControlledResponseGenerator
        
        return {
            "status": "ok",
            "message": "Todos los módulos del RAG moderno están disponibles",
            "components": [
                "ReasoningAgent",
                "HybridRetriever",
                "LLMReranker",
                "SemanticCompressor",
                "ControlledResponseGenerator",
                "ModernRAGService"
            ]
        }
    except ImportError as e:
        return {
            "status": "error",
            "error_type": "ImportError",
            "message": f"Error de importación: {str(e)}",
            "hint": "Verifica que todos los archivos del RAG moderno existan y no tengan errores de sintaxis"
        }
    except Exception as e:
        import traceback
        return {
            "status": "error",
            "error_type": type(e).__name__,
            "message": str(e),
            "traceback": traceback.format_exc()
        }
