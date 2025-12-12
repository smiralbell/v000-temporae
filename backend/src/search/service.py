"""Search service - Improved RAG with hybrid search (vector + BM25)."""
from typing import List, Dict, Any, Optional
import re

from backend.src.embeddings.service import EmbeddingService
from backend.src.vector.qdrant_service import QdrantVectorService
from backend.src.search.bm25_service import BM25Service
from backend.src.config import settings
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


class SearchService:
    """Service for vector search with ACL filtering."""
    
    def __init__(self, tenant_id: str):
        self.tenant_id = tenant_id
        self.embedding_service = EmbeddingService(tenant_id)
        self.vector_service = QdrantVectorService()
        self.bm25_service = BM25Service()
    
    async def search(
        self,
        query: str,
        user_id: str,
        top_k: int = 10,
        score_threshold: Optional[float] = None,
        filters: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Búsqueda inteligente con expansión de términos.
        
        Si la query contiene múltiples conceptos (ej: "precio de temporae"),
        busca primero el concepto principal y luego filtra/expande por el secundario.
        """
        """
        Search with ACL filtering.
        
        Args:
            query: Search query text
            user_id: User ID for ACL filtering
            top_k: Number of results to return
            score_threshold: Minimum similarity score
            filters: Additional metadata filters
        
        Returns:
            List of search results with chunks and metadata
        """
        # Initialize embedding service
        await self.embedding_service.initialize()
        
        # BÚSQUEDA INTELIGENTE: Si la query tiene múltiples conceptos, hacer búsqueda en dos pasos
        # Ejemplo: "precio de temporae" -> buscar "temporae" primero, luego filtrar por "precio"
        query_lower = query.lower()
        
        # Detectar si hay un concepto principal y uno secundario
        # Patrones: "X de Y", "Y es X", "cuanto X Y", etc.
        main_concept = None
        secondary_concept = None
        
        # Palabras que indican relación
        relation_words = ['de', 'del', 'sobre', 'acerca', 'es', 'son', 'cuanto', 'cuesta', 'precio', 'coste', 'costo']
        
        # Intentar extraer conceptos principales
        words = query_lower.split()
        if len(words) >= 2:
            # Si hay "de" o similar, el concepto después es el principal
            if 'de' in words or 'del' in words:
                de_index = words.index('de') if 'de' in words else words.index('del')
                if de_index > 0 and de_index < len(words) - 1:
                    secondary_concept = words[de_index - 1]  # "precio"
                    main_concept = ' '.join(words[de_index + 1:])  # "temporae"
            # Si hay "cuanto cuesta X" o "X es Y"
            elif 'cuanto' in words or 'cuesta' in words:
                main_concept = words[-1] if words[-1] not in relation_words else words[-2]
                secondary_concept = 'precio'  # Implícito
            elif 'es' in words and ('gratis' in words or 'gratuito' in words):
                main_concept = words[0] if words[0] != 'es' else words[1]
                secondary_concept = 'precio'
        
        # Si no se detectó, usar la query completa
        if not main_concept:
            main_concept = query_lower
        
        print(f"   🧠 Búsqueda inteligente: concepto principal='{main_concept}', secundario='{secondary_concept}'")
        
        # Generate query embedding (usar concepto principal)
        try:
            query_embeddings = await self.embedding_service.generate([main_concept])
            query_embedding = query_embeddings[0]
        except Exception as e:
            print(f"Error generando embedding: {e}")
            raise Exception(f"No se pudo generar el embedding para la búsqueda: {str(e)}")
        
        # Build ACL filters
        # Por ahora, permitir acceso si el usuario está en acl_users
        # TODO: Implementar grupos y roles desde la base de datos
        acl_filters = {
            "tenant_id": str(self.tenant_id),
            "acl_users": str(user_id),
            "acl_groups": [],  # TODO: Obtener de la base de datos
            "acl_roles": []   # TODO: Obtener de la base de datos
        }
        
        print(f"🔍 Búsqueda RAG - Tenant: {self.tenant_id}, User: {user_id}")
        
        # Merge with additional filters
        if filters:
            acl_filters.update(filters)
        
        # OPTIMIZACIÓN: Búsqueda vectorial simplificada (más rápida)
        # En lugar de múltiples búsquedas, hacer una sola búsqueda optimizada
        try:
            # OPTIMIZACIÓN: Obtener solo top_k * 2 en lugar de top_k * 3
            # Esto reduce el tiempo de búsqueda sin perder calidad significativa
            initial_results = await self.vector_service.search(
                tenant_id=self.tenant_id,
                query_vector=query_embedding,
                top_k=top_k * 2,  # Reducido de 3x a 2x para más velocidad
                filters=acl_filters
            )
            
            # OPTIMIZACIÓN: Solo expandir si realmente es necesario (score muy bajo)
            if initial_results:
                max_score = max([r.get('score', 0) for r in initial_results])
                # Umbral más bajo para activar expansión (solo si es realmente necesario)
                if max_score < 0.25:  # Reducido de 0.3 a 0.25
                    print(f"   🔄 Score muy bajo ({max_score:.3f}), expandiendo búsqueda...")
                    expanded_results = await self.vector_service.search(
                        tenant_id=self.tenant_id,
                        query_vector=query_embedding,
                        top_k=top_k * 4,  # Reducido de 5x a 4x
                        filters=acl_filters
                    )
                    if expanded_results:
                        seen_ids = {r.get('chunk_id') for r in initial_results}
                        for er in expanded_results:
                            if er.get('chunk_id') not in seen_ids:
                                initial_results.append(er)
                                seen_ids.add(er.get('chunk_id'))
                        print(f"   ✅ Búsqueda expandida: {len(initial_results)} resultados totales")
            
            results = initial_results
        except Exception as e:
            print(f"Error en búsqueda vectorial: {e}")
            # Si Qdrant no está disponible, devolver lista vacía
            if "not available" in str(e).lower() or "connection" in str(e).lower():
                print("⚠️  Qdrant no disponible, devolviendo resultados vacíos")
                return []
            raise
        
        # Verificar scores de los resultados
        if results:
            scores = [r.get('score', 0) for r in results]
            max_score = max(scores) if scores else 0
            print(f"   📊 Scores: min={min(scores):.3f}, max={max_score:.3f}, avg={sum(scores)/len(scores):.3f}")
        
        # BÚSQUEDA HÍBRIDA: Expandir términos de búsqueda para encontrar información relacionada
        query_lower = query.lower()
        query_words = [w for w in re.findall(r'\b\w+\b', query_lower) if len(w) > 2]  # Palabras de más de 2 caracteres
        
        # EXPANSIÓN DE TÉRMINOS: Agregar sinónimos y términos relacionados - MEJORADO
        term_expansions = {
            'precio': ['precio', 'coste', 'costo', 'tarifa', 'pago', 'factura', 'valor'],
            'cuesta': ['precio', 'coste', 'costo', 'tarifa', 'pago', 'valor'],
            'gratis': ['gratis', 'gratuito', 'free', 'precio', 'coste', 'costo', 'tarifa'],
            'suscripcion': ['suscripcion', 'suscripción', 'precio', 'tarifa', 'pago', 'factura'],
            'fundadores': ['fundadores', 'creadores', 'founders', 'equipo', 'quien creo', 'quien fundo', 'fundador', 'creador'],
            'fundador': ['fundador', 'fundadores', 'creador', 'creadores', 'founder', 'founders', 'equipo'],
            'quienes': ['quienes', 'quien', 'quienes son', 'quien es'],
            'temporae': ['temporae']  # Mantener el término original
        }
        
        # Expandir palabras clave
        expanded_words = set(query_words)
        for word in query_words:
            if word in term_expansions:
                expanded_words.update(term_expansions[word])
        
        query_words = list(expanded_words)
        if len(query_words) > len([w for w in re.findall(r'\b\w+\b', query_lower) if len(w) > 2]):
            print(f"   🔄 Términos expandidos: {query_words}")
        
        # Si los scores son bajos O no hay resultados, buscar por palabras clave
        # Umbral más alto para activar búsqueda por palabras clave (0.3 en lugar de 0.25)
        should_use_keyword_search = False
        if results:
            max_score = max([r.get('score', 0) for r in results])
            if max_score < 0.3:  # Umbral más alto para ser más agresivo
                print(f"   ⚠️  Scores bajos ({max_score:.3f}), activando búsqueda por palabras clave")
                should_use_keyword_search = True
        else:
            should_use_keyword_search = True
        
        # OPTIMIZACIÓN: Búsqueda BM25 simplificada (más rápida)
        # Solo usar BM25 si realmente es necesario (scores muy bajos)
        keyword_results = []
        if should_use_keyword_search and query_words and len(results) < top_k:
            # OPTIMIZACIÓN: Solo usar BM25 si hay muy pocos resultados o scores muy bajos
            max_score = max([r.get('score', 0) for r in results]) if results else 0
            if max_score < 0.25:  # Solo si scores son muy bajos
                logger.info(f"   [INFO] Búsqueda BM25 (híbrida): {query_words}")
                try:
                    # Obtener documentos de Qdrant para BM25
                    from qdrant_client import QdrantClient
                    from backend.src.config import settings
                    
                    keyword_client = QdrantClient(url=settings.qdrant_url)
                    collection_name = f"tenant_{self.tenant_id}_chunks"
                    
                    # Construir filtro para scroll usando el método del vector_service
                    qdrant_filter = None
                    if acl_filters:
                        qdrant_filter = self.vector_service._build_qdrant_filter(acl_filters)
                    
                    # OPTIMIZACIÓN: Reducir límite de scroll (500 en lugar de 1000)
                    # El método scroll de Qdrant acepta query_filter, no scroll_filter
                    scroll_params = {
                        "collection_name": collection_name,
                        "limit": 500  # Reducido de 1000 a 500 para más velocidad
                    }
                    if qdrant_filter:
                        scroll_params["query_filter"] = qdrant_filter
                    
                    scroll_result = keyword_client.scroll(**scroll_params)
                    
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
                                'payload': payload if isinstance(payload, dict) else {},
                                'document_id': payload.get('document_id', '') if isinstance(payload, dict) else ''
                            })
                    
                    # Usar BM25 para buscar
                    if bm25_documents:
                        bm25_results = self.bm25_service.search(
                            query=query,  # Usar query original, no solo palabras
                            documents=bm25_documents,
                            top_k=top_k * 2  # Obtener más resultados para combinar
                        )
                        
                        # Convertir resultados BM25 al formato esperado
                        for bm25_result in bm25_results:
                            # Normalizar score BM25 (típicamente 0-10, normalizar a 0-1)
                            bm25_score = bm25_result.get('bm25_score', 0)
                            normalized_score = min(bm25_score / 10.0, 1.0) if bm25_score > 0 else 0
                            
                            # Boost si contiene palabras importantes
                            content_lower = bm25_result.get('content', '').lower()
                            important_words = [w for w in query_words if w not in ['que', 'es', 'de', 'la', 'el', 'un', 'una', 'y', 'o', 'en', 'con', 'por', 'para', 'del', 'las', 'los']]
                            matches_important = sum(1 for word in important_words if word in content_lower)
                            
                            # Score combinado: BM25 + boost por palabras importantes
                            final_score = normalized_score * 0.7 + (matches_important / max(len(important_words), 1)) * 0.3
                            
                            keyword_results.append({
                                'chunk_id': bm25_result.get('chunk_id', ''),
                                'score': final_score,
                                'bm25_score': normalized_score,
                                'payload': bm25_result.get('payload', {}),
                                'keyword_matches': matches_important,
                                'important_words_found': [w for w in important_words if w in content_lower]
                            })
                        
                        # Ordenar por score
                        keyword_results.sort(key=lambda x: -x.get('score', 0))
                        keyword_results = keyword_results[:top_k]
                        
                        if keyword_results:
                            print(f"   ✅ BM25: {len(keyword_results)} resultados encontrados")
                            top_scores = [f'{r.get("bm25_score", 0):.3f}' for r in keyword_results[:3]]
                            print(f"   📊 Top BM25 scores: {top_scores}")
                        
                        # Combinar con resultados semánticos
                        if keyword_results:
                            existing_ids = {r.get('chunk_id') for r in results}
                            for kr in keyword_results:
                                chunk_id = kr.get('chunk_id')
                                if chunk_id not in existing_ids:
                                    results.append(kr)
                                else:
                                    # Si ya existe, combinar scores (promedio ponderado)
                                    for existing in results:
                                        if existing.get('chunk_id') == chunk_id:
                                            # Combinar: 60% vector, 40% BM25
                                            existing['score'] = existing.get('score', 0) * 0.6 + kr.get('score', 0) * 0.4
                                            existing['bm25_score'] = kr.get('bm25_score', 0)
                                            break
                            
                            # Reordenar por score combinado
                            results.sort(key=lambda x: -x.get('score', 0))
                            results = results[:top_k]
                            print(f"   ✅ Búsqueda híbrida (Vector + BM25): {len(results)} resultados combinados")
                            
                except Exception as e:
                    print(f"   ⚠️  Error en búsqueda BM25: {e}")
                    import traceback
                    traceback.print_exc()
        
        # FILTRADO INTELIGENTE: Si hay concepto secundario, priorizar resultados que lo contengan
        if secondary_concept and results:
            print(f"   🎯 Filtrando por concepto secundario: '{secondary_concept}'")
            secondary_words = [w for w in re.findall(r'\b\w+\b', secondary_concept.lower()) if len(w) > 2]
            
            # Separar resultados que tienen el concepto secundario
            results_with_secondary = []
            results_without_secondary = []
            
            for r in results:
                payload = r.get("payload", {}) if isinstance(r.get("payload"), dict) else {}
                content = payload.get("content", "").lower() if isinstance(payload, dict) else ""
                if not content:
                    content = r.get("content", "").lower()
                
                # Verificar si contiene el concepto secundario
                has_secondary = any(word in content for word in secondary_words)
                
                if has_secondary:
                    # Aumentar score artificialmente para priorizar
                    r['score'] = r.get('score', 0) + 0.3  # Boost de 0.3
                    results_with_secondary.append(r)
                else:
                    results_without_secondary.append(r)
            
            # Priorizar resultados con concepto secundario
            if results_with_secondary:
                logger.debug(f"{len(results_with_secondary)} resultados contienen '{secondary_concept}' (priorizados)")
                results = results_with_secondary + results_without_secondary
            else:
                logger.warning(f"Ningún resultado contiene '{secondary_concept}', usando todos los resultados")
        
        # Filter by score threshold
        if score_threshold:
            results = [r for r in results if r.get('score', 0) >= score_threshold]
        
        # RE-RANKING AVANZADO: Combinar múltiples señales (vector score, BM25, keyword density, etc.)
        if results and query_words:
            print(f"   🔄 Re-ranking avanzado: {len(results)} resultados...")
            
            # Filtrar palabras importantes (no comunes)
            important_words = [w.lower() for w in query_words if w.lower() not in ['que', 'es', 'de', 'la', 'el', 'un', 'una', 'y', 'o', 'en', 'con', 'por', 'para', 'del', 'las', 'los', 'un', 'una']]
            if not important_words:
                important_words = [w.lower() for w in query_words]
            
            for r in results:
                payload = r.get("payload", {}) if isinstance(r.get("payload"), dict) else {}
                content = payload.get("content", "").lower() if isinstance(payload, dict) else ""
                if not content:
                    content = r.get("content", "").lower()
                
                # 1. Score base (vector similarity o BM25)
                base_score = r.get('score', 0)
                
                # 2. Boost por BM25 score (si existe)
                bm25_boost = r.get('bm25_score', 0) * 0.2  # 20% del score final puede venir de BM25
                
                # 3. Boost por keyword matches
                keyword_boost = r.get('keyword_matches', 0) * 0.1
                
                # 4. Boost por densidad de palabras IMPORTANTES
                if important_words:
                    important_matches = sum(1 for word in important_words if word in content)
                    important_density = important_matches / max(len(important_words), 1)
                    density_boost = important_density * 0.25  # 25% boost por densidad
                else:
                    density_boost = 0
                
                # 5. Boost por frecuencia de palabras importantes (TF - Term Frequency)
                if important_words:
                    important_frequency = sum(content.count(word) for word in important_words)
                    # Normalizar frecuencia (log scale para evitar dominancia)
                    import math
                    tf_boost = min(math.log1p(important_frequency) * 0.1, 0.15)  # Máximo 0.15
                else:
                    tf_boost = 0
                
                # 6. Boost por posición de palabras importantes (más cerca del inicio = más relevante)
                position_boost = 0
                if important_words and content:
                    for word in important_words:
                        pos = content.find(word)
                        if pos >= 0:
                            # Palabras al inicio tienen más peso
                            position_boost += max(0, (1 - pos / len(content)) * 0.05)
                    position_boost = min(position_boost, 0.1)  # Máximo 0.1
                
                # 7. Boost por longitud del contenido (más contexto = mejor, pero con límite)
                content_length = len(content)
                if 200 <= content_length <= 2000:  # Rango óptimo
                    length_boost = 0.1
                elif content_length < 200:
                    length_boost = content_length / 2000  # Penalizar contenido muy corto
                else:
                    length_boost = 0.05  # Penalizar contenido muy largo
                
                # 8. Boost si contiene el concepto secundario (para queries complejas)
                secondary_boost = 0
                if secondary_concept:
                    secondary_words = [w.lower() for w in re.findall(r'\b\w+\b', secondary_concept.lower()) if len(w) > 2]
                    if any(word in content for word in secondary_words):
                        secondary_boost = 0.15  # Boost significativo
                
                # Score final combinado (normalizado a 0-1)
                final_score = (
                    base_score * 0.4 +  # 40% score base (vector/BM25)
                    bm25_boost +  # BM25 boost
                    keyword_boost +  # Keyword matches
                    density_boost +  # Densidad de palabras importantes
                    tf_boost +  # Term frequency
                    position_boost +  # Posición
                    length_boost +  # Longitud óptima
                    secondary_boost  # Concepto secundario
                )
                
                # Normalizar a 0-1
                final_score = min(final_score, 1.0)
                
                r['final_score'] = final_score
                r['score'] = final_score  # Actualizar score original
                r['important_words_found'] = [w for w in important_words if w in content]
                r['rerank_components'] = {
                    'base': base_score,
                    'bm25': r.get('bm25_score', 0),
                    'density': density_boost,
                    'tf': tf_boost,
                    'position': position_boost,
                    'length': length_boost,
                    'secondary': secondary_boost
                }
            
            # Reordenar por score final, priorizando chunks con palabras importantes
            results.sort(key=lambda x: (
                -len(x.get('important_words_found', [])),  # Primero: más palabras importantes
                -x.get('final_score', x.get('score', 0))  # Luego: score final
            ))
            
            # Filtrar resultados: si hay palabras importantes, priorizar chunks que las contengan
            if important_words and len(important_words) > 0:
                filtered_results = [r for r in results if len(r.get('important_words_found', [])) > 0]
                if filtered_results:
                    print(f"   🎯 {len(filtered_results)} resultados con palabras importantes (de {len(results)} totales)")
                    # Mantener algunos sin palabras importantes por si acaso (10%)
                    keep_without = max(1, int(len(filtered_results) * 0.1))
                    results_without = [r for r in results if r not in filtered_results][:keep_without]
                    results = filtered_results + results_without
                    results = results[:top_k]
            
            # Mostrar top 3 scores para debug
            if len(results) >= 3:
                top_scores = [f'{r.get("final_score", 0):.3f}' for r in results[:3]]
                top_words = [r.get('important_words_found', []) for r in results[:3]]
                print(f"   📊 Top 3 scores finales: {top_scores}")
                print(f"   📊 Palabras importantes: {top_words}")
        
        # Limit to top_k
        results = results[:top_k]
        
        # Format results
        formatted_results = []
        for r in results:
            try:
                payload = r.get("payload", {}) if isinstance(r.get("payload"), dict) else {}
                content = payload.get("content", "")
                
                # Si no hay content en payload, intentar obtenerlo de otra forma
                if not content:
                    print(f"⚠️  Resultado sin contenido: {r}")
                
                formatted_results.append({
                    "chunk_id": str(r.get("chunk_id", "")),
                    "document_id": str(payload.get("document_id", "")),
                    "content": content,
                    "score": r.get("score", 0.0),
                    "metadata": payload.get("metadata", {}),
                    "document_metadata": {}  # TODO: Load from database
                })
            except Exception as e:
                print(f"❌ Error formateando resultado: {e}")
                print(f"   Resultado problemático: {r}")
                import traceback
                traceback.print_exc()
                continue
        
        print(f"📋 Resultados formateados: {len(formatted_results)} chunks con contenido")
        
        return formatted_results

