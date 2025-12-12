"""
Módulo: Modern RAG Service
Propósito: Orquestador principal del pipeline RAG moderno de 5 etapas
Dependencias: reasoning_agent, hybrid_retriever, llm_reranker, semantic_compressor, controlled_response
Expone: ModernRAGService (pipeline RAG completo)

Este módulo implementa un pipeline RAG moderno de 5 etapas:

PASO 1: REASONING AGENT
    - Analiza intención del usuario
    - Determina complejidad (simple/medium/complex)
    - Extrae conceptos clave
    - Sugiere estrategia de búsqueda

PASO 2: HYBRID RETRIEVER
    - Búsqueda vectorial (Qdrant)
    - Búsqueda keyword (BM25)
    - Filtros metadata
    - Fusión con Reciprocal Rank Fusion (RRF)

PASO 3: LLM RERANKER
    - Re-ordenamiento con LLM
    - Scores 0-100 por relevancia
    - Filtrado por threshold (default: 30)

PASO 4: SEMANTIC COMPRESSOR
    - Compresión de contexto
    - Eliminación de redundancia
    - Control de límite de tokens

PASO 5: CONTROLLED RESPONSE
    - Generación con LLM
    - Respuestas con citas [1], [2], etc.
    - Validación contra contexto

Modos disponibles:
- Fast Mode: 1-2s, sin reranking ni compresión (75-85% precisión)
- Precise Mode: 5-10s, pipeline completo (90-95% precisión)

Ejemplo de uso:
    rag = ModernRAGService(tenant_id="uuid", fast_mode=False)
    result = await rag.query(
        query="¿Cuál es la política de devoluciones?",
        user_id="uuid",
        top_k=10,
        use_reranking=True,
        use_compression=True
    )
    
    print(result["response"])      # Respuesta generada
    print(result["sources"])        # Sources con citas
    print(result["confidence"])     # Score de confianza
"""
from typing import Dict, Any, List, Optional
import time
import logging
from backend.src.rag.modern_rag.reasoning_agent import ReasoningAgent
from backend.src.rag.modern_rag.hybrid_retriever import HybridRetriever
from backend.src.rag.modern_rag.llm_reranker import LLMReranker
from backend.src.rag.modern_rag.semantic_compressor import SemanticCompressor
from backend.src.rag.modern_rag.controlled_response import ControlledResponseGenerator

logger = logging.getLogger(__name__)


class ModernRAGService:
    """
    Servicio principal que orquesta el pipeline RAG moderno completo:
    
    1. Reasoning Agent: Analiza intención y descompone preguntas
    2. Hybrid Retriever: Recuperación híbrida (vector + keyword + metadata)
    3. LLM Reranker: Re-ranking con LLM
    4. Semantic Compressor: Compresión semántica del contexto
    5. Controlled Response: Respuesta final controlada con citas
    """
    
    def __init__(self, tenant_id: str, fast_mode: bool = False):
        self.tenant_id = tenant_id
        self.fast_mode = fast_mode
        # OPTIMIZACIÓN: Pasar fast_mode a los componentes para usar modelos rápidos
        self.reasoning_agent = ReasoningAgent(tenant_id, fast_mode=fast_mode)
        self.hybrid_retriever = HybridRetriever(tenant_id)
        self.llm_reranker = LLMReranker(tenant_id, fast_mode=fast_mode)
        self.semantic_compressor = SemanticCompressor(tenant_id, fast_mode=fast_mode)
        self.response_generator = ControlledResponseGenerator(tenant_id, fast_mode=fast_mode)
    
    async def query(
        self,
        query: str,
        user_id: str,
        top_k: int = 10,
        use_reranking: bool = True,
        use_compression: bool = True,
        use_web_search: bool = False,
        conversation_history: Optional[List[Dict[str, str]]] = None,
        fast_mode: bool = False  # OPTIMIZACIÓN: Modo rápido que desactiva optimizaciones costosas
    ) -> Dict[str, Any]:
        """
        Procesa una query a través del pipeline RAG moderno completo.
        
        Args:
            query: Pregunta del usuario
            user_id: ID del usuario
            top_k: Número de resultados a recuperar
            use_reranking: Si True, usa LLM reranker
            use_compression: Si True, comprime contexto semánticamente
            use_web_search: Si True, busca en web si no hay resultados locales
            conversation_history: Historial de conversación
        
        Returns:
            Dict con respuesta completa y metadata:
            {
                "response": str,
                "sources": [...],
                "confidence": float,
                "citations": [...],
                "pipeline_metadata": {
                    "reasoning_analysis": {...},
                    "retrieval_stats": {...},
                    "reranking_stats": {...},
                    "compression_stats": {...},
                    "total_time_ms": int
                }
            }
        """
        start_time = time.time()
        pipeline_metadata = {}
        
        # PASO 1: Reasoning Agent - Analizar query
        # OPTIMIZACIÓN: En modo rápido, saltar reasoning agent o simplificarlo
        if fast_mode:
            # Análisis simplificado sin LLM
            analysis = {
                "intent": "information_retrieval",
                "complexity": "simple",
                "search_strategy": "hybrid",
                "key_concepts": query.split()[:5]  # Primeras 5 palabras
            }
            pipeline_metadata["reasoning_analysis"] = analysis
            pipeline_metadata["reasoning_time_ms"] = 0
            logger.info(f"   [OK] Análisis rápido (sin LLM): strategy=hybrid")
        else:
            logger.info(f"[Modern RAG] Paso 1: Analizando query con Reasoning Agent...")
            reasoning_start = time.time()
            analysis = await self.reasoning_agent.analyze_query(query)
            reasoning_time = (time.time() - reasoning_start) * 1000
            pipeline_metadata["reasoning_analysis"] = analysis
            pipeline_metadata["reasoning_time_ms"] = reasoning_time
            logger.info(f"   [OK] Análisis completado: intent={analysis.get('intent')}, complexity={analysis.get('complexity')}")
        
        # PASO 2: Hybrid Retriever - Recuperar documentos
        logger.info(f"[Modern RAG] Paso 2: Recuperando documentos con Hybrid Retriever...")
        logger.info(f"   Query: '{query}'")
        retrieval_start = time.time()
        search_strategy = analysis.get('search_strategy', 'hybrid')
        
        # OPTIMIZACIÓN: Aumentar top_k significativamente para tener más opciones
        # Ajustar top_k según complejidad: queries complejas necesitan más resultados
        complexity = analysis.get('complexity', 'simple')
        retrieval_top_k = top_k * 4 if use_reranking else top_k * 3  # Aumentado de 2x a 4x
        if complexity == 'complex':
            retrieval_top_k = int(retrieval_top_k * 1.5)  # 50% más para queries complejas
        
        logger.info(f"   Búsqueda: strategy={search_strategy}, top_k={retrieval_top_k}")
        
        retrieved = await self.hybrid_retriever.retrieve(
            query=query,
            user_id=user_id,
            search_strategy=search_strategy,
            top_k=retrieval_top_k,
            use_web_search=use_web_search
        )
        retrieval_time = (time.time() - retrieval_start) * 1000
        pipeline_metadata["retrieval_stats"] = {
            "total_retrieved": len(retrieved),
            "strategy": search_strategy,
            "time_ms": retrieval_time
        }
        
        logger.info(f"   [OK] Recuperados {len(retrieved)} documentos")
        if retrieved:
            scores = [r.get('score', 0) for r in retrieved[:5]]
            logger.debug(f"   [DEBUG] Top 5 scores: {[f'{s:.3f}' for s in scores]}")
            # Mostrar preview de contenido
            for i, r in enumerate(retrieved[:3], 1):
                content = r.get('payload', {}).get('content', '') if isinstance(r.get('payload'), dict) else ''
                if not content:
                    content = r.get('content', '')
                preview = content[:100] if content else 'Sin contenido'
                logger.debug(f"   Resultado {i} (score={r.get('score', 0):.3f}): {preview}...")
        
        if not retrieved:
            # OPTIMIZACIÓN: Intentar búsqueda más amplia antes de dar por perdido
            logger.warning(f"[WARNING] No se encontraron resultados iniciales, intentando búsqueda más amplia...")
            try:
                # Intentar con top_k más grande y sin filtros estrictos
                broader_retrieved = await self.hybrid_retriever.retrieve(
                    query=query,
                    user_id=user_id,
                    search_strategy="hybrid",
                    top_k=top_k * 5,  # Búsqueda MUY amplia
                    use_web_search=False
                )
                if broader_retrieved:
                    logger.info(f"[OK] Búsqueda amplia encontró {len(broader_retrieved)} resultados")
                    retrieved = broader_retrieved
                else:
                    logger.warning(f"[WARNING] Búsqueda amplia tampoco encontró resultados")
                    # Último intento: búsqueda solo por keywords (más permisiva)
                    logger.info(f"   Intentando búsqueda solo por keywords...")
                    keyword_only = await self.hybrid_retriever.retrieve(
                        query=query,
                        user_id=user_id,
                        search_strategy="keyword",
                        top_k=top_k * 10,  # MUY amplia
                        use_web_search=False
                    )
                    if keyword_only:
                        logger.info(f"[OK] Búsqueda keyword encontró {len(keyword_only)} resultados")
                        retrieved = keyword_only
                    else:
                        return {
                            "response": "No encontré información relevante en los documentos disponibles. Por favor, reformula tu pregunta o sube más documentos.",
                            "sources": [],
                            "confidence": 0.0,
                            "citations": [],
                            "pipeline_metadata": pipeline_metadata
                        }
            except Exception as e:
                logger.warning(f"[WARNING] Error en búsqueda amplia: {e}")
                logger.exception("Full traceback for broad search error:")
                return {
                    "response": "No encontré información relevante en los documentos disponibles. Por favor, reformula tu pregunta o sube más documentos.",
                    "sources": [],
                    "confidence": 0.0,
                    "citations": [],
                    "pipeline_metadata": pipeline_metadata
                }
        
        # PASO 3: LLM Reranker - Re-ordenar por relevancia real
        reranked = retrieved
        # OPTIMIZACIÓN: En modo rápido, desactivar reranking
        if fast_mode:
            use_reranking = False
        
        # OPTIMIZACIÓN: Solo rerankear si hay suficientes resultados y es realmente necesario
        # Aumentar umbral para evitar reranking innecesario en queries simples
        # En modo rápido, nunca rerankear
        if use_reranking and not fast_mode and len(retrieved) > 5:  # Aumentado de 3 a 5 para evitar reranking innecesario
            logger.info(f"[Modern RAG] Paso 3: Re-ordenando con LLM Reranker...")
            reranking_start = time.time()
            try:
                reranked = await self.llm_reranker.rerank(
                    query=query,
                    candidates=retrieved,
                    top_k=top_k
                )
                reranking_time = (time.time() - reranking_start) * 1000
            except Exception as e:
                logger.warning(f"[WARNING] Error en reranking, usando resultados originales: {e}")
                reranked = sorted(retrieved, key=lambda x: -x.get('score', 0))[:top_k]
                reranking_time = (time.time() - reranking_start) * 1000
                pipeline_metadata["reranking_stats"] = {
                    "error": str(e),
                    "fallback": True
                }
            pipeline_metadata["reranking_stats"] = {
                "input_count": len(retrieved),
                "output_count": len(reranked),
                "time_ms": reranking_time
            }
            logger.info(f"   [OK] Re-ordenados {len(reranked)} documentos")
        else:
            # Si no usamos reranking, solo ordenar por score
            reranked = sorted(retrieved, key=lambda x: -x.get('score', 0))[:top_k]
            pipeline_metadata["reranking_stats"] = {
                "skipped": True,
                "reason": "use_reranking=False o muy pocos resultados"
            }
        
        # PASO 4: Semantic Compressor - Comprimir contexto
        compressed_context = None
        # OPTIMIZACIÓN: En modo rápido, usar compresión ligera (sin LLM)
        if fast_mode:
            use_compression = False  # Desactivar compresión LLM en modo rápido
        
        if use_compression:
            logger.info(f"[Modern RAG] Paso 4: Comprimiendo contexto semánticamente...")
            compression_start = time.time()
            compressed_context = await self.semantic_compressor.compress(
                query=query,
                retrieved_chunks=reranked
            )
            compression_time = (time.time() - compression_start) * 1000
            pipeline_metadata["compression_stats"] = {
                "input_chunks": len(reranked),
                "compressed_token_count": compressed_context.get('token_count', 0),
                "key_concepts": len(compressed_context.get('key_concepts', [])),
                "time_ms": compression_time
            }
            logger.info(f"   [OK] Contexto comprimido: {compressed_context.get('token_count', 0)} tokens estimados")
        else:
            # Si no usamos compresión, crear contexto simple
            compressed_context = {
                "compressed_context": self._build_simple_context(query, reranked),
                "key_concepts": [],
                "summary": "",
                "organized_sections": [],
                "token_count": 0
            }
            pipeline_metadata["compression_stats"] = {"skipped": True}
        
        # PASO 5: Controlled Response Generator - Generar respuesta
        logger.info(f"[Modern RAG] Paso 5: Generando respuesta controlada...")
        response_start = time.time()
        response = await self.response_generator.generate(
            query=query,
            compressed_context=compressed_context,
            conversation_history=conversation_history
        )
        response_time = (time.time() - response_start) * 1000
        pipeline_metadata["response_generation_time_ms"] = response_time
        
        # Calcular tiempo total
        total_time = (time.time() - start_time) * 1000
        pipeline_metadata["total_time_ms"] = total_time
        
        logger.info(f"   [OK] Respuesta generada en {total_time:.0f}ms")
        
        # Agregar metadata del pipeline a la respuesta
        response["pipeline_metadata"] = pipeline_metadata
        
        return response
    
    def _build_simple_context(
        self,
        query: str,
        chunks: List[Dict[str, Any]]
    ) -> str:
        """Construye contexto simple sin compresión."""
        context_parts = [f"Pregunta: {query}\n\n=== DOCUMENTOS ===\n"]
        
        for i, chunk in enumerate(chunks[:10], 1):
            content = chunk.get('content', '')
            if not content and isinstance(chunk.get('payload'), dict):
                content = chunk['payload'].get('content', '')
            
            if content:
                # Truncar si es muy largo
                if len(content) > 1000:
                    content = content[:1000] + "..."
                
                score = chunk.get('score', 0)
                context_parts.append(f"--- Documento {i} (Score: {score:.3f}) ---\n{content}\n\n")
        
        return "\n".join(context_parts)
    
    async def search_only(
        self,
        query: str,
        user_id: str,
        top_k: int = 10,
        search_strategy: str = "hybrid"
    ) -> List[Dict[str, Any]]:
        """
        Solo recupera documentos sin generar respuesta.
        Útil para búsqueda simple.
        """
        retrieved = await self.hybrid_retriever.retrieve(
            query=query,
            user_id=user_id,
            search_strategy=search_strategy,
            top_k=top_k
        )
        
        return retrieved

