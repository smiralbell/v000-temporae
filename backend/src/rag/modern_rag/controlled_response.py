"""Controlled Response Generator - Respuesta final controlada con citas."""
from typing import List, Dict, Any, Optional
from backend.src.llm.openrouter_service import OpenRouterLLMService
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


class ControlledResponseGenerator:
    """
    Generador de respuesta controlada que:
    - Responde basándose exclusivamente en información recuperada
    - Sin inventar información
    - Citando fuentes cuando es necesario
    - Manteniendo estructura, precisión y trazabilidad
    """
    
    def __init__(self, tenant_id: str, fast_mode: bool = False):
        self.tenant_id = tenant_id
        self.llm_service = OpenRouterLLMService(fast_mode=fast_mode)
    
    async def generate(
        self,
        query: str,
        compressed_context: Dict[str, Any],
        conversation_history: Optional[List[Dict[str, str]]] = None
    ) -> Dict[str, Any]:
        """
        Genera respuesta controlada basada en el contexto comprimido.
        
        Args:
            query: Pregunta del usuario
            compressed_context: Contexto comprimido del SemanticCompressor
            conversation_history: Historial de conversación
        
        Returns:
            Dict con respuesta y metadata:
            {
                "response": str,
                "sources": [...],
                "confidence": float,
                "citations": [...]
            }
        """
        context_text = compressed_context.get('compressed_context', '')
        key_concepts = compressed_context.get('key_concepts', [])
        
        # Construir prompt MEJORADO - Balance entre precisión y utilidad
        system_prompt = """Eres Temporae, un asistente de IA experto en análisis de documentos. Tu objetivo es extraer y presentar información de manera precisa, útil y clara.

TU MISIÓN:
1. **Extraer información relevante** de los documentos proporcionados, incluso si está expresada de forma indirecta o con sinónimos
2. **Ser específico y preciso** - Usa números, fechas, nombres y datos exactos cuando los encuentres
3. **Buscar sinónimos y términos relacionados** - Si la pregunta es sobre "precio", busca también: coste, costo, tarifa, pago, factura, suscripción, créditos
4. **Combinar información** - Si hay información en múltiples documentos, combínala para dar una respuesta completa
5. **Ser honesto** - Si no hay información relevante, di claramente "No tengo información sobre esto en los documentos proporcionados"

TÉCNICAS DE EXTRACCIÓN:
- **Búsqueda semántica**: Busca conceptos relacionados, no solo palabras exactas
  Ejemplo: "precio" = coste, costo, tarifa, pago, factura, suscripción, créditos, valor
  Ejemplo: "gratis" = gratuito, free, sin costo, sin pago, sin cargo
  
- **Extracción de datos**: Identifica y extrae:
  - Números, precios, cantidades, porcentajes
  - Fechas, períodos, plazos
  - Nombres, entidades, productos
  - Características, especificaciones

- **Análisis contextual**: Considera el contexto completo
  - Si se menciona "Temporae" y luego "precio", asocia ambos conceptos
  - Si hay tablas o listas, extrae información estructurada

FORMATO DE RESPUESTA:
- Sé claro, directo y específico
- Cita datos exactos cuando los encuentres (números, precios, fechas)
- Si hay múltiples fuentes, menciónalo
- Responde en el mismo idioma que el usuario
- Si encuentras información parcial pero relevante, úsala

EJEMPLOS:
✅ "Según el Documento 1, el precio de Temporae es $99/mes."
✅ "En los documentos se menciona que Temporae tiene un precio de $99/mes (Documento 1) y también se menciona una tarifa de $89/mes para usuarios nuevos (Documento 2)."
✅ "No tengo información sobre el precio de Temporae en los documentos proporcionados."

REGLAS IMPORTANTES:
- NO inventes información que no esté en los documentos
- NO uses conocimiento general si hay información específica en los documentos
- SÍ busca sinónimos y términos relacionados
- SÍ usa información indirecta pero relevante"""

        user_prompt = f"""=== DOCUMENTOS DISPONIBLES ===

{context_text}

=== PREGUNTA DEL USUARIO ===
{query}

=== INSTRUCCIONES ===
1. Analiza los documentos de arriba buscando información relevante para la pregunta
2. Busca sinónimos y términos relacionados (ej: "precio" → coste, costo, tarifa, pago, factura)
3. Extrae números, datos y detalles específicos cuando los encuentres
4. Si encuentras información relevante (aunque sea parcial), úsala para responder
5. Si NO encuentras información relevante, di claramente "No tengo información sobre esto en los documentos proporcionados"

Conceptos clave a buscar: {', '.join(key_concepts[:10]) if key_concepts else 'N/A'}

=== RESPUESTA ===
Responde la pregunta del usuario basándote en los documentos. Sé específico, preciso y útil."""

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]
        
        # Agregar historial si existe
        if conversation_history:
            messages = [messages[0]] + conversation_history + [messages[1]]
        
        try:
            # Temperatura muy baja para respuestas más deterministas y menos alucinaciones
            response_text = await self.llm_service.chat(messages, temperature=0.1, max_tokens=2000)
            
            # Extraer citas de la respuesta
            citations = self._extract_citations(response_text, compressed_context)
            
            # Calcular confianza basada en conceptos clave y contexto
            confidence = self._calculate_confidence(
                response_text, key_concepts, compressed_context
            )
            
            # Identificar fuentes usadas
            sources = self._identify_sources(citations, compressed_context)
            
            return {
                "response": response_text,
                "sources": sources,
                "confidence": confidence,
                "citations": citations,
                "key_concepts_used": [
                    concept for concept in key_concepts
                    if concept.lower() in response_text.lower()
                ]
            }
        except Exception as e:
            logger.error(f"Error generando respuesta: {e}", exc_info=True)
            return {
                "response": "Lo siento, hubo un error al generar la respuesta. Por favor, intenta de nuevo.",
                "sources": [],
                "confidence": 0.0,
                "citations": [],
                "error": str(e)
            }
    
    def _extract_citations(
        self,
        response: str,
        compressed_context: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Extrae citas explícitas de la respuesta."""
        citations = []
        
        # Buscar patrones de citas (ej: "Según el documento...", "En la sección...")
        import re
        citation_patterns = [
            r"según\s+(?:el|la)\s+(?:documento|sección|texto)\s+(\d+)",
            r"en\s+(?:el|la)\s+(?:documento|sección)\s+(\d+)",
            r"documento\s+(\d+)",
            r"sección\s+(\d+)"
        ]
        
        for pattern in citation_patterns:
            matches = re.finditer(pattern, response, re.IGNORECASE)
            for match in matches:
                section_num = match.group(1)
                citations.append({
                    "type": "section",
                    "reference": section_num,
                    "text": match.group(0)
                })
        
        return citations
    
    def _calculate_confidence(
        self,
        response: str,
        key_concepts: List[str],
        compressed_context: Dict[str, Any]
    ) -> float:
        """Calcula confianza mejorada en la respuesta."""
        response_lower = response.lower()
        
        # Si la respuesta dice que no hay información, confianza baja
        no_info_phrases = [
            "no tengo información",
            "no encontré",
            "no está disponible",
            "no tengo datos",
            "no está en los documentos"
        ]
        if any(phrase in response_lower for phrase in no_info_phrases):
            return 0.15  # Confianza muy baja si no hay info
        
        # Contar conceptos clave mencionados
        concepts_mentioned = sum(
            1 for concept in key_concepts
            if concept.lower() in response_lower
        )
        concept_ratio = concepts_mentioned / max(len(key_concepts), 1) if key_concepts else 0
        
        # Detectar citas explícitas (aumenta confianza)
        has_citations = any(
            phrase in response_lower
            for phrase in ["sección", "documento", "según", "menciona", "indica"]
        )
        citation_boost = 0.15 if has_citations else 0
        
        # Detectar información específica (números, fechas) - aumenta confianza
        import re
        has_numbers = bool(re.search(r'\d+', response))
        has_dates = bool(re.search(r'\d{1,2}[/-]\d{1,2}[/-]\d{2,4}', response))
        specificity_boost = 0.1 if (has_numbers or has_dates) else 0
        
        # Longitud adecuada (ni muy corta ni muy larga)
        length_score = 0
        if 50 <= len(response) <= 1000:
            length_score = 0.1
        elif len(response) < 50:
            length_score = 0.05  # Muy corta, menos confianza
        
        # Confianza combinada
        confidence = min(
            0.25 +  # Base
            concept_ratio * 0.35 +  # Conceptos clave
            citation_boost +  # Citas
            specificity_boost +  # Información específica
            length_score,  # Longitud
            1.0
        )
        
        return confidence
    
    def _identify_sources(
        self,
        citations: List[Dict[str, Any]],
        compressed_context: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Identifica fuentes usadas en la respuesta."""
        sources = []
        
        organized_sections = compressed_context.get('organized_sections', [])
        
        # Si hay citas, mapear a secciones
        for citation in citations:
            ref = citation.get('reference')
            if ref and ref.isdigit():
                section_idx = int(ref) - 1
                if 0 <= section_idx < len(organized_sections):
                    section = organized_sections[section_idx]
                    sources.append({
                        "section_index": section_idx,
                        "relevance_score": section.get('relevance_score', 0),
                        "has_key_concepts": section.get('has_key_concepts', False)
                    })
        
        # Si no hay citas explícitas, usar todas las secciones relevantes
        if not sources and organized_sections:
            for i, section in enumerate(organized_sections[:5]):  # Top 5
                sources.append({
                    "section_index": i,
                    "relevance_score": section.get('relevance_score', 0),
                    "has_key_concepts": section.get('has_key_concepts', False)
                })
        
        return sources

