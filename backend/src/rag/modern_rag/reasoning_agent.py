"""Reasoning Agent - Analiza intención, descompone preguntas, decide fuentes."""
from typing import Dict, Any, List, Optional
import re
from backend.src.llm.openrouter_service import OpenRouterLLMService
from backend.src.config import settings


class ReasoningAgent:
    """
    Agente de razonamiento que analiza la intención del usuario,
    descompone preguntas complejas y decide qué fuentes y herramientas utilizar.
    """
    
    def __init__(self, tenant_id: str, fast_mode: bool = False):
        self.tenant_id = tenant_id
        self.llm_service = OpenRouterLLMService(fast_mode=fast_mode)
    
    async def analyze_query(
        self,
        query: str,
        context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Analiza la query del usuario y determina:
        - Intención principal
        - Subpasos si es necesario
        - Fuentes y herramientas a utilizar
        - Tipo de búsqueda requerida
        
        Args:
            query: Pregunta del usuario
            context: Contexto adicional (historial, metadata, etc.)
        
        Returns:
            Dict con análisis estructurado:
            {
                "intent": "informational" | "comparative" | "factual" | "analytical",
                "main_concepts": [...],
                "sub_queries": [...],
                "search_strategy": "hybrid" | "vector" | "keyword" | "metadata",
                "required_sources": [...],
                "tools_needed": [...],
                "complexity": "simple" | "moderate" | "complex"
            }
        """
        # Análisis rápido con reglas (sin LLM para velocidad)
        quick_analysis = self._quick_analysis(query)
        
        # Si es compleja, usar LLM para análisis profundo
        if quick_analysis["complexity"] in ["moderate", "complex"]:
            llm_analysis = await self._llm_analysis(query, context)
            # Combinar análisis rápido con LLM
            return {
                **quick_analysis,
                **llm_analysis,
                "analysis_method": "hybrid"
            }
        
        return {**quick_analysis, "analysis_method": "rule_based"}
    
    def _quick_analysis(self, query: str) -> Dict[str, Any]:
        """Análisis rápido basado en reglas."""
        query_lower = query.lower()
        
        # Detectar intención
        intent = "informational"
        if any(word in query_lower for word in ["comparar", "diferencia", "vs", "versus", "mejor"]):
            intent = "comparative"
        elif any(word in query_lower for word in ["cuanto", "precio", "cuesta", "coste", "costo"]):
            intent = "factual"
        elif any(word in query_lower for word in ["analizar", "explicar", "por que", "causa"]):
            intent = "analytical"
        
        # Extraer conceptos principales
        words = re.findall(r'\b\w+\b', query_lower)
        stop_words = {
            'que', 'es', 'de', 'la', 'el', 'un', 'una', 'y', 'o', 'en', 'con', 'por', 'para',
            'del', 'las', 'los', 'un', 'una', 'cuanto', 'cuesta', 'precio', 'cual', 'como'
        }
        main_concepts = [w for w in words if w not in stop_words and len(w) > 2]
        
        # Detectar sub-queries implícitas
        sub_queries = []
        if " y " in query_lower or "ademas" in query_lower:
            # Posible pregunta compuesta
            parts = re.split(r'\s+y\s+|\s+ademas\s+', query_lower)
            if len(parts) > 1:
                sub_queries = [p.strip() for p in parts if p.strip()]
        
        # Determinar estrategia de búsqueda
        search_strategy = "hybrid"
        if any(word in query_lower for word in ["precio", "cuesta", "numero", "fecha", "cuando"]):
            search_strategy = "hybrid"  # Necesita keyword + vector
        elif len(main_concepts) == 1:
            search_strategy = "vector"  # Concepto único, mejor semántica
        elif len(main_concepts) > 3:
            search_strategy = "hybrid"  # Múltiples conceptos, necesita ambos
        
        # Determinar complejidad
        complexity = "simple"
        if len(sub_queries) > 0 or len(main_concepts) > 3:
            complexity = "moderate"
        if "analizar" in query_lower or "explicar" in query_lower or len(sub_queries) > 1:
            complexity = "complex"
        
        return {
            "intent": intent,
            "main_concepts": main_concepts[:5],  # Top 5 conceptos
            "sub_queries": sub_queries,
            "search_strategy": search_strategy,
            "required_sources": ["documents"],  # Por defecto documentos locales
            "tools_needed": [],
            "complexity": complexity
        }
    
    async def _llm_analysis(
        self,
        query: str,
        context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Análisis profundo usando LLM con prompt optimizado."""
        # Prompt mejorado con ejemplos y estructura más clara
        prompt = f"""Eres un experto en análisis de intenciones de usuarios y optimización de búsquedas.

TAREA: Analiza la siguiente pregunta y proporciona un análisis estructurado en JSON.

PREGUNTA: "{query}"

INSTRUCCIONES:
Analiza la pregunta y proporciona un objeto JSON con los siguientes campos:

1. "intent": Tipo de intención (informational, comparative, factual, analytical, procedural)
   - informational: Buscar información general
   - comparative: Comparar opciones o conceptos
   - factual: Buscar datos específicos (precios, fechas, números)
   - analytical: Requiere análisis o explicación profunda
   - procedural: Cómo hacer algo, pasos, procesos

2. "main_concepts": Array de conceptos clave extraídos (máximo 5, ordenados por importancia)

3. "sub_queries": Array de sub-preguntas si la pregunta es compuesta, vacío [] si no

4. "search_strategy": Estrategia óptima (hybrid, vector, keyword, metadata)
   - hybrid: Para preguntas complejas que necesitan semántica + keywords
   - vector: Para conceptos únicos o búsqueda semántica pura
   - keyword: Para términos exactos, nombres propios, códigos
   - metadata: Para filtrar por fechas, tipos, categorías

5. "required_sources": Array de fuentes necesarias (documents, web, knowledge_graph)

6. "tools_needed": Array de herramientas (calculator, date_parser, table_parser, etc.)

7. "complexity": Nivel de complejidad (simple, moderate, complex)
   - simple: Pregunta directa, un concepto
   - moderate: Múltiples conceptos o requiere síntesis
   - complex: Requiere razonamiento, análisis profundo, múltiples pasos

EJEMPLO DE RESPUESTA:
{{
  "intent": "factual",
  "main_concepts": ["precio", "temporae", "suscripción"],
  "sub_queries": [],
  "search_strategy": "hybrid",
  "required_sources": ["documents"],
  "tools_needed": [],
  "complexity": "simple"
}}

Responde SOLO con el objeto JSON, sin markdown, sin texto adicional."""

        try:
            response = await self.llm_service.chat([
                {
                    "role": "system",
                    "content": "Eres un experto en análisis de intenciones y optimización de búsquedas. Tu respuesta debe ser SOLO JSON válido, sin markdown, sin explicaciones adicionales."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ], temperature=0.2, max_tokens=500)  # Reducir temperatura y limitar tokens
            
            # Parsear respuesta JSON
            import json
            # Limpiar respuesta (puede tener markdown)
            response = response.strip()
            if response.startswith("```json"):
                response = response[7:]
            if response.startswith("```"):
                response = response[3:]
            if response.endswith("```"):
                response = response[:-3]
            response = response.strip()
            
            analysis = json.loads(response)
            return analysis
        except Exception as e:
            logger.warning(f"Error en análisis LLM: {e}")
            # Fallback a análisis rápido
            return {}
    
    def decompose_query(self, query: str, analysis: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Descompone una query compleja en sub-queries más simples.
        
        Returns:
            Lista de sub-queries con su estrategia de búsqueda
        """
        sub_queries = analysis.get("sub_queries", [])
        
        if not sub_queries:
            # Si no hay sub-queries explícitas, crear una sola
            return [{
                "query": query,
                "strategy": analysis.get("search_strategy", "hybrid"),
                "concepts": analysis.get("main_concepts", []),
                "priority": 1
            }]
        
        # Crear sub-queries estructuradas
        decomposed = []
        for i, sq in enumerate(sub_queries, 1):
            decomposed.append({
                "query": sq,
                "strategy": analysis.get("search_strategy", "hybrid"),
                "concepts": self._extract_concepts(sq),
                "priority": i
            })
        
        return decomposed
    
    def _extract_concepts(self, text: str) -> List[str]:
        """Extrae conceptos clave de un texto."""
        words = re.findall(r'\b\w+\b', text.lower())
        stop_words = {
            'que', 'es', 'de', 'la', 'el', 'un', 'una', 'y', 'o', 'en', 'con', 'por', 'para',
            'del', 'las', 'los', 'un', 'una', 'cuanto', 'cuesta', 'precio', 'cual', 'como'
        }
        return [w for w in words if w not in stop_words and len(w) > 2][:5]
    
    def decide_sources(
        self,
        analysis: Dict[str, Any],
        available_sources: Optional[List[str]] = None
    ) -> List[str]:
        """
        Decide qué fuentes de información utilizar basándose en el análisis.
        
        Args:
            analysis: Análisis de la query
            available_sources: Fuentes disponibles (documents, web, knowledge_graph)
        
        Returns:
            Lista de fuentes a utilizar
        """
        required = analysis.get("required_sources", ["documents"])
        available = available_sources or ["documents"]
        
        # Intersectar requeridas con disponibles
        sources = [s for s in required if s in available]
        
        # Si no hay intersección, usar documentos por defecto
        if not sources and "documents" in available:
            sources = ["documents"]
        
        return sources

