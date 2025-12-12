"""Semantic Compressor - Compresión semántica del contexto."""
from typing import List, Dict, Any, Optional
from backend.src.llm.openrouter_service import OpenRouterLLMService
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


class SemanticCompressor:
    """
    Compresor semántico que:
    - Crea resúmenes inteligentes
    - Extrae conceptos clave
    - Fusiona información similar
    - Organiza jerárquicamente antes de pasar al LLM
    """
    
    def __init__(self, tenant_id: str, fast_mode: bool = False):
        self.tenant_id = tenant_id
        self.llm_service = OpenRouterLLMService(fast_mode=fast_mode)
    
    async def compress(
        self,
        query: str,
        retrieved_chunks: List[Dict[str, Any]],
        max_tokens: int = 8000
    ) -> Dict[str, Any]:
        """
        Comprime y organiza el contexto recuperado.
        
        Args:
            query: Query original
            retrieved_chunks: Chunks recuperados
            max_tokens: Límite aproximado de tokens
        
        Returns:
            Dict con contexto comprimido y organizado:
            {
                "compressed_context": str,
                "key_concepts": [...],
                "summary": str,
                "organized_sections": [...],
                "token_count": int
            }
        """
        if not retrieved_chunks:
            return {
                "compressed_context": "",
                "key_concepts": [],
                "summary": "",
                "organized_sections": [],
                "token_count": 0
            }
        
        # 1. Extraer conceptos clave
        key_concepts = self._extract_key_concepts(query, retrieved_chunks)
        
        # 2. Agrupar chunks similares
        grouped = self._group_similar_chunks(retrieved_chunks)
        
        # 3. Crear resúmenes por grupo
        summarized_groups = await self._summarize_groups(query, grouped)
        
        # 4. Organizar jerárquicamente
        organized = self._organize_hierarchically(summarized_groups, key_concepts)
        
        # 5. Construir contexto final
        compressed_context = self._build_compressed_context(
            query, organized, key_concepts
        )
        
        # Estimar tokens (aproximado: 1 token ≈ 4 caracteres)
        estimated_tokens = len(compressed_context) // 4
        
        return {
            "compressed_context": compressed_context,
            "key_concepts": key_concepts,
            "summary": self._create_summary(organized),
            "organized_sections": organized,
            "token_count": estimated_tokens
        }
    
    def _extract_key_concepts(
        self,
        query: str,
        chunks: List[Dict[str, Any]]
    ) -> List[str]:
        """Extrae conceptos clave de la query y los chunks."""
        import re
        from collections import Counter
        
        # Conceptos de la query
        query_words = re.findall(r'\b\w+\b', query.lower())
        stop_words = {
            'que', 'es', 'de', 'la', 'el', 'un', 'una', 'y', 'o', 'en', 'con', 'por', 'para',
            'del', 'las', 'los', 'cuanto', 'cuesta', 'precio', 'cual', 'como'
        }
        query_concepts = [w for w in query_words if w not in stop_words and len(w) > 3]
        
        # Conceptos de los chunks
        all_words = []
        for chunk in chunks:
            content = chunk.get('content', '')
            if not content and isinstance(chunk.get('payload'), dict):
                content = chunk['payload'].get('content', '')
            
            words = re.findall(r'\b\w+\b', content.lower())
            all_words.extend([w for w in words if w not in stop_words and len(w) > 3])
        
        # Contar frecuencia
        word_freq = Counter(all_words)
        
        # Combinar conceptos de query con los más frecuentes de chunks
        key_concepts = list(set(query_concepts + [w for w, _ in word_freq.most_common(10)]))
        
        return key_concepts[:15]  # Top 15 conceptos
    
    def _group_similar_chunks(
        self,
        chunks: List[Dict[str, Any]]
    ) -> List[List[Dict[str, Any]]]:
        """Agrupa chunks similares basándose en contenido."""
        if not chunks:
            return []
        
        groups = []
        used_indices = set()
        
        for i, chunk in enumerate(chunks):
            if i in used_indices:
                continue
            
            group = [chunk]
            used_indices.add(i)
            
            # Buscar chunks similares
            content_i = chunk.get('content', '')
            if not content_i and isinstance(chunk.get('payload'), dict):
                content_i = chunk['payload'].get('content', '')
            
            words_i = set(content_i.lower().split()[:50])  # Primeras 50 palabras
            
            for j, other_chunk in enumerate(chunks[i+1:], i+1):
                if j in used_indices:
                    continue
                
                content_j = other_chunk.get('content', '')
                if not content_j and isinstance(other_chunk.get('payload'), dict):
                    content_j = other_chunk['payload'].get('content', '')
                
                words_j = set(content_j.lower().split()[:50])
                
                # Calcular similitud simple (Jaccard)
                intersection = len(words_i & words_j)
                union = len(words_i | words_j)
                similarity = intersection / union if union > 0 else 0
                
                # Si similitud > 0.3, agrupar
                if similarity > 0.3:
                    group.append(other_chunk)
                    used_indices.add(j)
            
            groups.append(group)
        
        return groups
    
    async def _summarize_groups(
        self,
        query: str,
        groups: List[List[Dict[str, Any]]]
    ) -> List[Dict[str, Any]]:
        """Crea resúmenes inteligentes para cada grupo usando LLM cuando es beneficioso."""
        summarized = []
        
        for group in groups:
            if len(group) == 1:
                # Si solo hay un chunk, usar directamente (pero truncar si es muy largo)
                content = group[0].get('content', '')
                if not content and isinstance(group[0].get('payload'), dict):
                    content = group[0]['payload'].get('content', '')
                
                # Truncar inteligentemente manteniendo contexto
                if len(content) > 1500:
                    # Mantener primeras 1200 chars y buscar último punto
                    truncated = content[:1200]
                    last_period = truncated.rfind('.')
                    if last_period > 1000:
                        content = truncated[:last_period + 1] + "..."
                    else:
                        content = truncated + "..."
                
                summarized.append({
                    'chunks': group,
                    'summary': content,
                    'relevance_score': group[0].get('score', 0),
                    'summary_method': 'direct'
                })
            else:
                # Múltiples chunks: crear resumen inteligente
                combined_content = "\n\n".join([
                    (chunk.get('content', '') or chunk.get('payload', {}).get('content', ''))[:800]
                    for chunk in sorted(group, key=lambda x: -x.get('score', 0))[:3]  # Top 3 chunks
                ])
                
                # OPTIMIZACIÓN: Solo usar LLM si realmente es necesario (más contenido y más grupos)
                # Aumentar umbral para evitar llamadas LLM innecesarias
                if len(combined_content) > 2500 and len(group) >= 3:  # Aumentado de 1500/2 a 2500/3
                    try:
                        summary = await self._llm_summarize(query, combined_content)
                        summarized.append({
                            'chunks': group,
                            'summary': summary,
                            'relevance_score': max(chunk.get('score', 0) for chunk in group),
                            'summary_method': 'llm'
                        })
                    except Exception as e:
                        logger.warning(f"Error en resumen LLM, usando método directo: {e}")
                        # Fallback: usar el chunk más relevante
                        group_sorted = sorted(group, key=lambda x: -x.get('score', 0))
                        summary = group_sorted[0].get('content', '')[:1000]
                        summarized.append({
                            'chunks': group,
                            'summary': summary + "..." if len(summary) == 1000 else summary,
                            'relevance_score': max(chunk.get('score', 0) for chunk in group),
                            'summary_method': 'fallback'
                        })
                else:
                    # Contenido no tan largo, usar directamente
                    summarized.append({
                        'chunks': group,
                        'summary': combined_content[:1500] + "..." if len(combined_content) > 1500 else combined_content,
                        'relevance_score': max(chunk.get('score', 0) for chunk in group),
                        'summary_method': 'combined'
                    })
        
        return summarized
    
    async def _llm_summarize(self, query: str, content: str) -> str:
        """Crea un resumen inteligente usando LLM."""
        prompt = f"""Crea un resumen conciso y relevante del siguiente contenido, enfocándote en información que responda a la pregunta del usuario.

PREGUNTA: {query}

CONTENIDO:
{content[:2000]}

INSTRUCCIONES:
- Resume solo la información MÁS RELEVANTE para responder la pregunta
- Mantén números, fechas, nombres y datos específicos
- Elimina información redundante o no relevante
- Máximo 300 palabras
- Sé conciso pero completo

RESUMEN:"""

        try:
            response = await self.llm_service.chat([
                {
                    "role": "system",
                    "content": "Eres un experto en crear resúmenes concisos y relevantes. Responde SOLO con el resumen, sin explicaciones adicionales."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ], temperature=0.3, max_tokens=300)  # OPTIMIZACIÓN: Reducir tokens (400 -> 300) para respuestas más rápidas
            
            return response.strip()
        except Exception as e:
            logger.warning(f"Error en resumen LLM: {e}")
            # Fallback: truncar inteligentemente
            if len(content) > 500:
                truncated = content[:500]
                last_period = truncated.rfind('.')
                if last_period > 400:
                    return truncated[:last_period + 1] + "..."
            return content[:500] + "..."
    
    def _organize_hierarchically(
        self,
        summarized_groups: List[Dict[str, Any]],
        key_concepts: List[str]
    ) -> List[Dict[str, Any]]:
        """Organiza grupos jerárquicamente por relevancia y conceptos."""
        # Ordenar por relevancia
        organized = sorted(
            summarized_groups,
            key=lambda x: -x.get('relevance_score', 0)
        )
        
        # Marcar grupos que contienen conceptos clave
        for group in organized:
            summary = group.get('summary', '').lower()
            concept_matches = sum(1 for concept in key_concepts if concept in summary)
            group['key_concept_matches'] = concept_matches
            group['has_key_concepts'] = concept_matches > 0
        
        # Re-ordenar: primero los que tienen conceptos clave
        organized.sort(
            key=lambda x: (
                -x.get('has_key_concepts', False),
                -x.get('key_concept_matches', 0),
                -x.get('relevance_score', 0)
            )
        )
        
        return organized
    
    def _build_compressed_context(
        self,
        query: str,
        organized: List[Dict[str, Any]],
        key_concepts: List[str]
    ) -> str:
        """Construye el contexto comprimido final."""
        context_parts = []
        
        # Encabezado
        context_parts.append("=== CONTEXTO COMPRIMIDO PARA RESPUESTA ===\n")
        context_parts.append(f"Pregunta: {query}\n")
        context_parts.append(f"Conceptos clave: {', '.join(key_concepts[:10])}\n\n")
        
        # Secciones organizadas
        for i, group in enumerate(organized[:10], 1):  # Máximo 10 grupos
            relevance_marker = "⭐" if group.get('has_key_concepts') else "•"
            context_parts.append(f"{relevance_marker} Sección {i} (Relevancia: {group.get('relevance_score', 0):.3f}):\n")
            context_parts.append(f"{group.get('summary', '')}\n\n")
        
        return "\n".join(context_parts)
    
    def _create_summary(
        self,
        organized: List[Dict[str, Any]]
    ) -> str:
        """Crea un resumen general del contexto."""
        if not organized:
            return ""
        
        # Resumen simple: contar grupos y conceptos
        total_groups = len(organized)
        high_relevance = sum(1 for g in organized if g.get('relevance_score', 0) > 0.5)
        with_key_concepts = sum(1 for g in organized if g.get('has_key_concepts', False))
        
        return f"Contexto comprimido: {total_groups} secciones, {high_relevance} altamente relevantes, {with_key_concepts} con conceptos clave."

