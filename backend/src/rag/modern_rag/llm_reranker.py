"""LLM Reranker - Re-ranking con LLM para evaluar relevancia real."""
from typing import List, Dict, Any
from backend.src.llm.openrouter_service import OpenRouterLLMService
from backend.src.config import settings
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


class LLMReranker:
    """
    Re-ranker que usa LLM para evaluar la relevancia real de cada candidato.
    
    Evalúa:
    - Relevancia real
    - Precisión
    - Redundancia
    - Coherencia
    """
    
    def __init__(self, tenant_id: str, fast_mode: bool = False):
        self.tenant_id = tenant_id
        self.llm_service = OpenRouterLLMService(fast_mode=fast_mode)
    
    async def rerank(
        self,
        query: str,
        candidates: List[Dict[str, Any]],
        top_k: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Re-ordena candidatos usando LLM para evaluar relevancia.
        
        Args:
            query: Query original
            candidates: Lista de candidatos con content y score
            top_k: Número de resultados finales
        
        Returns:
            Lista re-ordenada con scores de relevancia del LLM
        """
        if not candidates:
            return []
        
        # OPTIMIZACIÓN: Filtrar más agresivamente antes de reranking
        # Solo rerankear los mejores candidatos (top_k * 2 en lugar de top_k * 3)
        if len(candidates) > top_k * 2:
            candidates = sorted(candidates, key=lambda x: -x.get('score', 0))[:top_k * 2]
        
        # OPTIMIZACIÓN: Si hay pocos candidatos, usar método rápido sin LLM
        if len(candidates) <= top_k:
            # Ya tenemos suficientes, solo ordenar por score y eliminar redundancias
            candidates = sorted(candidates, key=lambda x: -x.get('score', 0))
            return self._remove_redundancies(candidates, query)[:top_k]
        
        # OPTIMIZACIÓN: Aumentar batch size para menos llamadas al LLM
        batch_size = 15  # Aumentado de 10 a 15 para menos llamadas
        reranked = []
        
        # OPTIMIZACIÓN: Paralelizar batches cuando es posible
        import asyncio
        batches = [candidates[i:i + batch_size] for i in range(0, len(candidates), batch_size)]
        
        # Procesar batches en paralelo (máximo 2 a la vez para no sobrecargar)
        if len(batches) > 1:
            semaphore = asyncio.Semaphore(2)  # Máximo 2 batches en paralelo
            
            async def process_batch_with_semaphore(batch):
                async with semaphore:
                    return await self._rerank_batch(query, batch)
            
            batch_results = await asyncio.gather(*[
                process_batch_with_semaphore(batch) for batch in batches
            ])
            
            for batch_result in batch_results:
                reranked.extend(batch_result)
        else:
            # Solo un batch, procesar directamente
            reranked = await self._rerank_batch(query, batches[0] if batches else candidates)
        
        # Ordenar por score de relevancia del LLM
        reranked.sort(key=lambda x: -x.get('llm_relevance_score', 0))
        
        # Eliminar redundancias
        reranked = self._remove_redundancies(reranked, query)
        
        return reranked[:top_k]
    
    async def _rerank_batch(
        self,
        query: str,
        candidates: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Re-ordena un lote de candidatos."""
        # Preparar prompt para el LLM
        candidates_text = ""
        for i, candidate in enumerate(candidates, 1):
            content = candidate.get('content', '')
            if not content and isinstance(candidate.get('payload'), dict):
                content = candidate['payload'].get('content', '')
            
            # OPTIMIZACIÓN: Truncar más agresivamente para prompts más cortos
            if len(content) > 300:  # Reducido de 500 a 300
                content = content[:300] + "..."
            
            candidates_text += f"\n--- Candidato {i} ---\n{content}\n"
        
        prompt = f"""Eres un experto en evaluación de relevancia de documentos para sistemas RAG.

TAREA: Evalúa la relevancia de cada fragmento para responder la pregunta del usuario.

PREGUNTA: "{query}"

FRAGMENTOS A EVALUAR:
{candidates_text}

CRITERIOS DE EVALUACIÓN (para cada fragmento):

1. RELEVANCIA (0-1): ¿Qué tan directamente responde el fragmento a la pregunta?
   - 0.9-1.0: Responde directamente y completamente
   - 0.7-0.8: Responde parcialmente o de forma indirecta
   - 0.5-0.6: Relacionado pero no directamente relevante
   - 0.0-0.4: No relevante o tangencial

2. PRECISIÓN (0-1): ¿La información es precisa, específica y útil?
   - 0.9-1.0: Información muy específica, datos concretos, números, fechas
   - 0.7-0.8: Información útil pero general
   - 0.5-0.6: Información vaga o poco específica
   - 0.0-0.4: Información imprecisa o no útil

3. COHERENCIA (0-1): ¿El fragmento está bien estructurado y es comprensible?
   - 0.9-1.0: Muy claro, bien estructurado, fácil de entender
   - 0.7-0.8: Comprensible pero podría ser más claro
   - 0.5-0.6: Confuso o mal estructurado
   - 0.0-0.4: Incomprensible o muy desordenado

INSTRUCCIONES:
- Evalúa TODOS los fragmentos
- Sé estricto: solo da scores altos (0.8+) a fragmentos realmente relevantes
- Prioriza fragmentos que contengan información específica (números, fechas, nombres)
- Penaliza fragmentos vagos o genéricos

FORMATO DE RESPUESTA:
Un array JSON donde cada elemento tiene:
{{
  "candidate_index": 1,
  "relevance": 0.85,
  "precision": 0.90,
  "coherence": 0.80,
  "reasoning": "Contiene información específica sobre el precio mencionado en la pregunta"
}}

Responde SOLO con el array JSON, sin markdown, sin texto adicional."""

        try:
            response = await self.llm_service.chat([
                {
                    "role": "system",
                    "content": "Eres un experto en evaluación de relevancia de documentos. Responde SOLO con JSON válido."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ], temperature=0.1, max_tokens=1500)  # OPTIMIZACIÓN: Reducir tokens (2000 -> 1500) para respuestas más rápidas
            
            # Parsear respuesta JSON
            import json
            response = response.strip()
            if response.startswith("```json"):
                response = response[7:]
            if response.startswith("```"):
                response = response[3:]
            if response.endswith("```"):
                response = response[:-3]
            response = response.strip()
            
            evaluations = json.loads(response)
            
            # Aplicar evaluaciones a los candidatos
            reranked = []
            for eval_item in evaluations:
                candidate_idx = eval_item.get('candidate_index', 1) - 1  # Convertir a 0-based
                if 0 <= candidate_idx < len(candidates):
                    candidate = candidates[candidate_idx].copy()
                    
                    # Calcular score combinado
                    relevance = eval_item.get('relevance', 0)
                    precision = eval_item.get('precision', 0)
                    coherence = eval_item.get('coherence', 0)
                    
                    # Score combinado: 50% relevancia, 30% precisión, 20% coherencia
                    llm_score = (
                        relevance * 0.5 +
                        precision * 0.3 +
                        coherence * 0.2
                    )
                    
                    candidate['llm_relevance_score'] = llm_score
                    candidate['llm_relevance'] = relevance
                    candidate['llm_precision'] = precision
                    candidate['llm_coherence'] = coherence
                    candidate['llm_reasoning'] = eval_item.get('reasoning', '')
                    
                    # Combinar con score original (70% LLM, 30% original)
                    original_score = candidate.get('score', 0)
                    candidate['final_score'] = (
                        llm_score * 0.7 +
                        original_score * 0.3
                    )
                    
                    reranked.append(candidate)
            
            # Si algún candidato no fue evaluado, agregarlo con score original
            evaluated_indices = {eval_item.get('candidate_index', 1) - 1 for eval_item in evaluations}
            for i, candidate in enumerate(candidates):
                if i not in evaluated_indices:
                    candidate_copy = candidate.copy()
                    candidate_copy['llm_relevance_score'] = candidate.get('score', 0) * 0.5  # Score conservador
                    candidate_copy['final_score'] = candidate.get('score', 0)
                    reranked.append(candidate_copy)
            
            return reranked
        except Exception as e:
            logger.warning(f"Error en re-ranking LLM: {e}")
            import traceback
            traceback.print_exc()
            # Fallback: retornar candidatos con score original
            return candidates
    
    def _remove_redundancies(
        self,
        candidates: List[Dict[str, Any]],
        query: str
    ) -> List[Dict[str, Any]]:
        """
        Elimina candidatos redundantes usando similitud semántica mejorada.
        
        Mantiene solo el más relevante de cada grupo similar.
        """
        if len(candidates) <= 1:
            return candidates
        
        # Extraer contenido de todos los candidatos
        candidate_contents = []
        for candidate in candidates:
            content = candidate.get('content', '')
            if not content and isinstance(candidate.get('payload'), dict):
                content = candidate['payload'].get('content', '')
            candidate_contents.append(content[:500] if content else '')  # Primeros 500 chars
        
        # Calcular similitud usando Jaccard mejorado + overlap de palabras clave
        filtered = []
        used_indices = set()
        
        for i, candidate in enumerate(candidates):
            if i in used_indices:
                continue
            
            content_i = candidate_contents[i]
            if not content_i:
                continue
            
            # Normalizar: palabras únicas, sin stop words
            import re
            words_i = set(re.findall(r'\b\w{3,}\b', content_i.lower()))
            stop_words = {'que', 'es', 'de', 'la', 'el', 'un', 'una', 'y', 'o', 'en', 'con', 'por', 'para', 'del', 'las', 'los'}
            words_i = {w for w in words_i if w not in stop_words}
            
            # Buscar candidatos similares
            similar_group = [i]
            for j in range(i + 1, len(candidates)):
                if j in used_indices:
                    continue
                
                content_j = candidate_contents[j]
                if not content_j:
                    continue
                
                words_j = set(re.findall(r'\b\w{3,}\b', content_j.lower()))
                words_j = {w for w in words_j if w not in stop_words}
                
                # Calcular similitud Jaccard
                intersection = len(words_i & words_j)
                union = len(words_i | words_j)
                similarity = intersection / union if union > 0 else 0
                
                # Umbral más estricto: 0.4 en lugar de 0.3
                if similarity > 0.4:
                    similar_group.append(j)
            
            # De los similares, mantener solo el más relevante
            if len(similar_group) > 1:
                # Ordenar por score y mantener el mejor
                similar_candidates = [(candidates[idx], idx) for idx in similar_group]
                similar_candidates.sort(
                    key=lambda x: -x[0].get('llm_relevance_score', x[0].get('score', 0))
                )
                # Mantener el mejor
                best_idx = similar_candidates[0][1]
                filtered.append(candidates[best_idx])
                used_indices.update(similar_group)
            else:
                filtered.append(candidate)
                used_indices.add(i)
        
        return filtered

