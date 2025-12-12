"""Hybrid Retriever - Recuperación híbrida mejorada."""
from typing import Dict, Any, List, Optional
import asyncio
import logging
from backend.src.embeddings.service import EmbeddingService
from backend.src.vector.qdrant_service import QdrantVectorService
from backend.src.search.bm25_service import BM25Service
from backend.src.config import settings

logger = logging.getLogger(__name__)


class HybridRetriever:
    """
    Recuperador híbrido que combina:
    - Vector search (Qdrant) para similitud semántica
    - Keyword/BM25 search para coincidencias literales exactas
    - Filtrado por metadata (documentos, secciones, fechas, tipos)
    - Web search profunda si la información no está localmente (opcional)
    """
    
    def __init__(self, tenant_id: str):
        self.tenant_id = tenant_id
        self.embedding_service = EmbeddingService(tenant_id)
        self.vector_service = QdrantVectorService()
        self.bm25_service = BM25Service()
    
    async def retrieve(
        self,
        query: str,
        user_id: str,
        search_strategy: str = "hybrid",
        top_k: int = 20,
        filters: Optional[Dict[str, Any]] = None,
        use_web_search: bool = False
    ) -> List[Dict[str, Any]]:
        """
        Recupera documentos usando estrategia híbrida.
        
        Args:
            query: Query de búsqueda
            user_id: ID del usuario para ACL
            search_strategy: "hybrid" | "vector" | "keyword" | "metadata"
            top_k: Número de resultados a obtener
            filters: Filtros adicionales de metadata
            use_web_search: Si True, busca en web si no hay resultados locales
        
        Returns:
            Lista de resultados con scores combinados
        """
        # Inicializar embedding service
        await self.embedding_service.initialize()
        
        # Construir filtros ACL
        acl_filters = {
            "tenant_id": str(self.tenant_id),
            "acl_users": str(user_id),
            "acl_groups": [],  # TODO: Obtener de la base de datos
            "acl_roles": []
        }
        
        if filters:
            acl_filters.update(filters)
        
        # Ejecutar búsquedas según estrategia - PARALELIZADO para mejor rendimiento
        results = []
        
        # Paralelizar búsquedas cuando es híbrido
        if search_strategy == "hybrid":
            import asyncio
            vector_task = self._vector_search(query, acl_filters, top_k * 2)
            keyword_task = self._keyword_search(query, acl_filters, top_k * 2)
            vector_results, keyword_results = await asyncio.gather(
                vector_task, keyword_task, return_exceptions=True
            )
            
            # Manejar errores
            if isinstance(vector_results, Exception):
                logger.warning(f"[WARNING] Error en búsqueda vectorial: {vector_results}")
                vector_results = []
            if isinstance(keyword_results, Exception):
                logger.warning(f"[WARNING] Error en búsqueda keyword: {keyword_results}")
                keyword_results = []
            
            results.extend(vector_results if isinstance(vector_results, list) else [])
            results.extend(keyword_results if isinstance(keyword_results, list) else [])
        elif search_strategy == "vector":
            vector_results = await self._vector_search(query, acl_filters, top_k * 2)
            results.extend(vector_results)
        elif search_strategy == "keyword":
            keyword_results = await self._keyword_search(query, acl_filters, top_k * 2)
            results.extend(keyword_results)
        
        if search_strategy == "metadata":
            metadata_results = await self._metadata_search(
                query, acl_filters, top_k
            )
            results.extend(metadata_results)
        
        # Combinar y deduplicar resultados
        combined = self._combine_results(results, top_k)
        
        # Si no hay resultados y web search está habilitado
        if not combined and use_web_search:
            web_results = await self._web_search(query, top_k)
            combined.extend(web_results)
        
        return combined
    
    async def _vector_search(
        self,
        query: str,
        filters: Dict[str, Any],
        top_k: int
    ) -> List[Dict[str, Any]]:
        """Búsqueda vectorial semántica."""
        try:
            logger.debug(f"   [DEBUG] Búsqueda vectorial: query='{query}', top_k={top_k}")
            # Generar embedding de la query
            query_embeddings = await self.embedding_service.generate([query])
            query_embedding = query_embeddings[0]
            
            # OPTIMIZACIÓN: Buscar con top_k más grande para tener más opciones
            search_top_k = top_k * 3  # Buscar 3x más para tener más opciones
            
            # ✅ Buscar en Qdrant (colección por tenant - multi-tenant isolation)
            # Usar tenant_id directamente (no user_id)
            tenant_id = str(self.tenant_id)
            
            # ✅ CRÍTICO: Asegurar que tenant_id está en los filtros para búsqueda
            filters_with_tenant = {**filters, 'tenant_id': tenant_id}
            
            results = await self.vector_service.search(
                tenant_id=tenant_id,
                query_vector=query_embedding,
                top_k=search_top_k,
                filters=filters_with_tenant
            )
            
            logger.debug(f"   [DEBUG] Vector search: {len(results)} resultados encontrados")
            if results:
                scores = [r.get('score', 0) for r in results]
                logger.debug(f"      Scores: min={min(scores):.3f}, max={max(scores):.3f}, avg={sum(scores)/len(scores):.3f}")
            
            # OPTIMIZACIÓN: Reducir umbral de score - aceptar resultados con scores más bajos
            # Filtrar solo resultados con score > 0.1 (antes era más estricto)
            filtered_results = [r for r in results if r.get('score', 0) > 0.1]
            
            if len(filtered_results) < top_k and len(results) > len(filtered_results):
                # Si hay pocos resultados filtrados, aceptar más con scores más bajos
                filtered_results = results[:top_k * 2]  # Tomar más resultados
            
            # Marcar como búsqueda vectorial
            for r in filtered_results:
                r['search_type'] = 'vector'
                r['vector_score'] = r.get('score', 0)
            
            logger.info(f"   [OK] Vector search final: {len(filtered_results)} resultados después de filtrar")
            return filtered_results
        except Exception as e:
            logger.warning(f"[WARNING] Error en búsqueda vectorial: {e}")
            import traceback
            traceback.print_exc()
            return []
    
    async def _keyword_search(
        self,
        query: str,
        filters: Dict[str, Any],
        top_k: int
    ) -> List[Dict[str, Any]]:
        """Búsqueda por palabras clave (BM25)."""
        try:
            from qdrant_client import QdrantClient
            
            keyword_client = QdrantClient(url=settings.qdrant_url)
            # Obtener user_id de filters
            # Use tenant_id for collection name (consistent with QdrantVectorService)
            tenant_id = filters.get('tenant_id') or str(self.tenant_id)
            collection_name = f"tenant_{tenant_id}_chunks"
            
            # Construir filtro para scroll
            scroll_filter = None
            if filters:
                scroll_filter = self.vector_service._build_qdrant_filter(filters)
            
            # Scroll para obtener documentos
            scroll_result = keyword_client.scroll(
                collection_name=collection_name,
                limit=1000,
                scroll_filter=scroll_filter
            )
            
            all_points = scroll_result[0] if scroll_result else []
            
            # Preparar documentos para BM25
            bm25_documents = []
            for point in all_points:
                payload = point.payload if point.payload else {}
                content = payload.get('content', '') if isinstance(payload, dict) else ''
                
                if content and content.strip():
                    bm25_documents.append({
                        'chunk_id': str(point.id),
                        'content': content,
                        'payload': payload if isinstance(payload, dict) else {}
                    })
            
            # Buscar con BM25
            if bm25_documents:
                logger.debug(f"   [DEBUG] Búsqueda keyword (BM25): {len(bm25_documents)} documentos disponibles")
                # OPTIMIZACIÓN: Buscar con top_k más grande
                bm25_results = self.bm25_service.search(
                    query=query,
                    documents=bm25_documents,
                    top_k=top_k * 3  # Buscar más resultados
                )
                logger.debug(f"   [DEBUG] BM25 search: {len(bm25_results)} resultados encontrados")
                
                # Convertir al formato esperado
                results = []
                for bm25_result in bm25_results:
                    # Normalizar score BM25 de forma más inteligente
                    bm25_score = bm25_result.get('bm25_score', 0)
                    # BM25 scores típicamente van de 0 a ~15, normalizar mejor
                    # Usar función logarítmica para mejor distribución
                    import math
                    if bm25_score > 0:
                        # Normalizar usando log scale para mejor distribución
                        normalized_score = min(math.log1p(bm25_score) / math.log1p(15), 1.0)
                    else:
                        normalized_score = 0
                    
                    results.append({
                        'chunk_id': bm25_result.get('chunk_id', ''),
                        'score': normalized_score,
                        'bm25_score': normalized_score,
                        'payload': bm25_result.get('payload', {}),
                        'search_type': 'keyword'
                    })
                
                return results
            
            return []
        except Exception as e:
            logger.warning(f"[WARNING] Error en búsqueda keyword: {e}")
            return []
    
    async def _metadata_search(
        self,
        query: str,
        filters: Dict[str, Any],
        top_k: int
    ) -> List[Dict[str, Any]]:
        """
        Búsqueda por metadata rica (empresa, documento, página, sección, etc.).
        
        Filtra documentos por:
        - company_name: Buscar solo en documentos de una empresa específica
        - document_id: Buscar solo en documentos específicos
        - document_title: Buscar por nombre de documento
        - page_number: Filtrar por página específica
        - section: Filtrar por sección
        - chunk_type: Tablas, listas, párrafos, secciones
        - heading: Filtrar por heading específico
        """
        try:
            from qdrant_client import QdrantClient
            from qdrant_client.models import Filter, FieldCondition, MatchValue, MatchAny, Range
            
            keyword_client = QdrantClient(url=settings.qdrant_url)
            collection_name = f"tenant_{self.tenant_id}_chunks"
            
            # Construir filtros de metadata específicos
            metadata_conditions = []
            
            # Filtro por tenant (obligatorio)
            if 'tenant_id' in filters:
                metadata_conditions.append(
                    FieldCondition(key="tenant_id", match=MatchValue(value=str(filters['tenant_id'])))
                )
            
            # Filtros de metadata rica
            if filters.get('company_name'):
                metadata_conditions.append(
                    FieldCondition(key="company_name", match=MatchValue(value=str(filters['company_name'])))
                )
            
            if filters.get('document_id'):
                metadata_conditions.append(
                    FieldCondition(key="document_id", match=MatchValue(value=str(filters['document_id'])))
                )
            
            if filters.get('document_title'):
                # Búsqueda parcial en título
                metadata_conditions.append(
                    FieldCondition(key="document_title", match=MatchValue(value=str(filters['document_title'])))
                )
            
            if filters.get('page_number'):
                metadata_conditions.append(
                    FieldCondition(key="page_number", match=MatchValue(value=int(filters['page_number'])))
                )
            
            if filters.get('section'):
                metadata_conditions.append(
                    FieldCondition(key="section", match=MatchValue(value=str(filters['section'])))
                )
            
            if filters.get('chunk_type'):
                metadata_conditions.append(
                    FieldCondition(key="chunk_type", match=MatchValue(value=str(filters['chunk_type'])))
                )
            
            if filters.get('heading'):
                metadata_conditions.append(
                    FieldCondition(key="heading", match=MatchValue(value=str(filters['heading'])))
                )
            
            # Construir filtro completo
            scroll_filter = None
            if metadata_conditions:
                scroll_filter = Filter(must=metadata_conditions)
            
            # ACL filters
            acl_filter = self.vector_service._build_qdrant_filter(filters)
            if acl_filter and scroll_filter:
                # Combinar filtros ACL con metadata
                if hasattr(acl_filter, 'must'):
                    scroll_filter.must.extend(acl_filter.must)
                else:
                    scroll_filter.must.append(acl_filter)
            elif acl_filter:
                scroll_filter = acl_filter
            
            # Scroll para obtener documentos que coincidan con los filtros de metadata
            scroll_result = keyword_client.scroll(
                collection_name=collection_name,
                limit=top_k * 3,  # Obtener más para luego filtrar por relevancia
                scroll_filter=scroll_filter
            )
            
            all_points = scroll_result[0] if scroll_result else []
            
            # Filtrar por relevancia a la query (búsqueda simple de palabras clave)
            query_words = set(query.lower().split())
            results = []
            
            for point in all_points:
                payload = point.payload if point.payload else {}
                content = payload.get('content', '') if isinstance(payload, dict) else ''
                
                if not content or not content.strip():
                    continue
                
                # Calcular relevancia simple (conteo de palabras clave)
                content_lower = content.lower()
                matches = sum(1 for word in query_words if word in content_lower and len(word) > 2)
                relevance = matches / max(len(query_words), 1)
                
                if relevance > 0.1:  # Al menos 10% de palabras coinciden
                    # Incluir metadata rica en el resultado
                    result = {
                        'chunk_id': str(point.id),
                        'score': relevance,
                        'payload': payload if isinstance(payload, dict) else {},
                        'search_type': 'metadata',
                        'metadata_score': relevance,
                        # Metadata rica extraída
                        'company_name': payload.get('company_name', ''),
                        'document_title': payload.get('document_title', ''),
                        'page_number': payload.get('page_number'),
                        'section': payload.get('section', ''),
                        'heading': payload.get('heading', ''),
                    }
                    results.append(result)
            
            # Ordenar por relevancia y retornar top_k
            results.sort(key=lambda x: -x.get('score', 0))
            return results[:top_k]
            
        except Exception as e:
            logger.warning(f"[WARNING] Error en búsqueda metadata: {e}")
            import traceback
            traceback.print_exc()
            return []
    
    async def _web_search(
        self,
        query: str,
        top_k: int
    ) -> List[Dict[str, Any]]:
        """
        Búsqueda en web si la información no está localmente.
        
        NOTA: Esto requiere una API de búsqueda web (Tavily, Serper, etc.)
        Por ahora, retornamos vacío como placeholder.
        """
        # TODO: Integrar con API de búsqueda web (Tavily, Serper, etc.)
        logger.info(f"[INFO] Web search no implementado aún para: {query}")
        return []
    
    def _combine_results(
        self,
        results: List[Dict[str, Any]],
        top_k: int
    ) -> List[Dict[str, Any]]:
        """
        Combina resultados de diferentes fuentes y deduplica.
        
        Combina scores de vector y keyword para resultados duplicados.
        """
        # Agrupar por chunk_id
        by_chunk_id = {}
        
        for result in results:
            chunk_id = result.get('chunk_id', '')
            if not chunk_id:
                continue
            
            if chunk_id not in by_chunk_id:
                by_chunk_id[chunk_id] = {
                    'chunk_id': chunk_id,
                    'payload': result.get('payload', {}),
                    'vector_score': 0,
                    'bm25_score': 0,
                    'search_types': []
                }
            
            # Acumular scores
            entry = by_chunk_id[chunk_id]
            search_type = result.get('search_type', 'unknown')
            entry['search_types'].append(search_type)
            
            if search_type == 'vector':
                entry['vector_score'] = max(entry['vector_score'], result.get('vector_score', 0))
            elif search_type == 'keyword':
                entry['bm25_score'] = max(entry['bm25_score'], result.get('bm25_score', 0))
        
        # Calcular score combinado ADAPTATIVO
        # Si un método tiene score muy alto, darle más peso
        combined = []
        for chunk_id, entry in by_chunk_id.items():
            vector_score = entry['vector_score']
            bm25_score = entry['bm25_score']
            
            # Pesos adaptativos basados en la calidad de cada score
            if vector_score > 0.7 and bm25_score < 0.3:
                # Vector es muy bueno, BM25 no tanto -> más peso a vector
                weight_vector = 0.75
                weight_bm25 = 0.25
            elif bm25_score > 0.7 and vector_score < 0.3:
                # BM25 es muy bueno, vector no tanto -> más peso a BM25
                weight_vector = 0.35
                weight_bm25 = 0.65
            elif vector_score > 0.5 and bm25_score > 0.5:
                # Ambos son buenos -> usar ambos equitativamente
                weight_vector = 0.55
                weight_bm25 = 0.45
            else:
                # Default: 60% vector, 40% BM25
                weight_vector = 0.6
                weight_bm25 = 0.4
            
            combined_score = (
                vector_score * weight_vector +
                bm25_score * weight_bm25
            )
            
            # Boost si ambos métodos encontraron el mismo resultado (consenso)
            if 'vector' in entry['search_types'] and 'keyword' in entry['search_types']:
                combined_score *= 1.15  # 15% boost por consenso
                combined_score = min(combined_score, 1.0)  # Cap a 1.0
            
            combined.append({
                'chunk_id': chunk_id,
                'score': combined_score,
                'vector_score': entry['vector_score'],
                'bm25_score': entry['bm25_score'],
                'payload': entry['payload'],
                'search_types': list(set(entry['search_types']))
            })
        
        # Ordenar por score combinado
        combined.sort(key=lambda x: -x.get('score', 0))
        
        return combined[:top_k]

