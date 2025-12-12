"""Intelligent Chat Service - Agente conversacional que detecta cuándo usar RAG."""
from typing import Dict, Any, List, Optional
import time
import logging
from backend.src.rag.modern_rag.reasoning_agent import ReasoningAgent
from backend.src.rag.modern_rag.modern_rag_service import ModernRAGService
from backend.src.llm.openrouter_service import OpenRouterLLMService
from backend.src.config import settings
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from backend.src.database.models import Document, Chunk

logger = logging.getLogger(__name__)


class IntelligentChatService:
    """
    Servicio de chat inteligente que:
    1. Detecta si la pregunta es conversacional o requiere información
    2. Si es conversacional: usa solo LLM (como OpenAI)
    3. Si requiere información: usa RAG moderno completo
    """
    
    def __init__(self, tenant_id: str, fast_mode: bool = False, db: Optional[AsyncSession] = None):
        self.tenant_id = tenant_id
        self.fast_mode = fast_mode
        self.db = db
        self.reasoning_agent = ReasoningAgent(tenant_id, fast_mode=fast_mode)
        self.rag_service = ModernRAGService(tenant_id, fast_mode=fast_mode)
        self.llm_service = OpenRouterLLMService(fast_mode=fast_mode)
        self._knowledge_base_info = None
    
    async def _get_knowledge_base_info(self) -> Dict[str, Any]:
        """Obtiene información sobre la base de conocimiento disponible."""
        if self._knowledge_base_info is not None:
            return self._knowledge_base_info
        
        if not self.db:
            return {
                "documents_count": 0,
                "chunks_count": 0,
                "has_documents": False
            }
        
        try:
            # Contar documentos procesados
            docs_result = await self.db.execute(
                select(func.count(Document.id))
                .where(Document.tenant_id == self.tenant_id)
                .where(Document.processing_status == 'completed')
            )
            documents_count = docs_result.scalar() or 0
            
            # Contar chunks con embeddings
            chunks_result = await self.db.execute(
                select(func.count(Chunk.id))
                .where(Chunk.tenant_id == self.tenant_id)
                .where(Chunk.has_embedding == True)
            )
            chunks_count = chunks_result.scalar() or 0
            
            self._knowledge_base_info = {
                "documents_count": documents_count,
                "chunks_count": chunks_count,
                "has_documents": documents_count > 0
            }
            
            return self._knowledge_base_info
        except Exception as e:
            logger.warning(f"Error obteniendo info de KB: {e}")
            return {
                "documents_count": 0,
                "chunks_count": 0,
                "has_documents": False
            }
    
    async def chat(
        self,
        query: str,
        user_id: str,
        conversation_history: Optional[List[Dict[str, str]]] = None,
        top_k: int = 10,
        use_reranking: bool = True,
        use_compression: bool = True
    ) -> Dict[str, Any]:
        """
        Procesa un mensaje del chat de manera inteligente usando un agente conversacional.
        
        Args:
            query: Mensaje del usuario
            user_id: ID del usuario
            conversation_history: Historial de conversación
            top_k: Número de resultados para RAG
            use_reranking: Si usar reranking en RAG
            use_compression: Si usar compresión en RAG
        
        Returns:
            Dict con respuesta y metadata:
            {
                "response": str,
                "mode": "conversational" | "rag",
                "sources": [...],  # Solo si mode == "rag"
                "confidence": float,
                "citations": [...],  # Solo si mode == "rag"
                "reasoning": {...},  # Análisis de intención
                "metadata": {...}
            }
        """
        start_time = time.time()
        
        # OPTIMIZACIÓN: Decisión rápida PRIMERO (sin consultas a BD)
        query_lower = query.lower().strip()
        
        # Saludos simples - respuesta inmediata sin consultas
        greetings = [
            "hola", "hi", "hello", "buenos días", "buenas tardes", "buenas noches",
            "qué tal", "cómo estás", "como estas", "como estas?", "qué tal?", "hola!"
        ]
        if any(query_lower.startswith(g) or query_lower == g for g in greetings):
            logger.info(f"[Decisión Ultra-Rápida] Saludo detectado: '{query}'")
            # Respuesta directa sin consultas - OPTIMIZACIÓN: timeout muy corto
            response_text = await self.llm_service.chat(
                [{"role": "user", "content": query}],
                temperature=0.7,
                max_tokens=100,  # Respuestas muy cortas para saludos
                timeout=6.0  # Timeout muy corto para respuestas rápidas
            )
            total_time = (time.time() - start_time) * 1000
            return {
                "response": response_text,
                "mode": "conversational",
                "sources": [],
                "confidence": 0.95,
                "citations": [],
                "key_concepts_used": [],
                "reasoning": {
                    "needs_rag": False,
                    "reason": "Saludo detectado - respuesta directa",
                    "confidence": 0.98,
                    "intent_detected": "greeting"
                },
                "metadata": {
                    "total_time_ms": total_time,
                    "used_rag": False,
                    "conversational": True,
                    "fast_path": True
                }
            }
        
        # OPTIMIZACIÓN: Obtener información de KB solo si es necesario (cachear)
        kb_info = await self._get_knowledge_base_info()
        
        # PASO 1: Agente principal decide si necesita buscar información
        logger.info(f"[Agente Conversacional] Analizando: '{query}'")
        agent_decision = await self._agent_decide_action(
            query=query,
            conversation_history=conversation_history,
            kb_info=kb_info
        )
        
        needs_rag = agent_decision.get("needs_rag", False)
        reasoning = agent_decision.get("reasoning", {})
        
        logger.info(f"Decisión del agente: {'RAG' if needs_rag else 'Conversacional'} - Razón: {agent_decision.get('reason', 'N/A')}")
        
        if needs_rag:
            # MODO RAG: Usar RAG moderno completo
            logger.info("[Agente] Buscando información en documentos...")
            rag_response = await self.rag_service.query(
                query=query,
                user_id=user_id,
                top_k=top_k,
                use_reranking=use_reranking,
                use_compression=use_compression,
                use_web_search=False,
                conversation_history=conversation_history,
                fast_mode=self.fast_mode
            )
            
            total_time = (time.time() - start_time) * 1000
            
            return {
                "response": rag_response.get("response", ""),
                "mode": "rag",
                "sources": rag_response.get("sources", []),
                "confidence": rag_response.get("confidence", 0.0),
                "citations": rag_response.get("citations", []),
                "key_concepts_used": rag_response.get("key_concepts_used", []),
                "reasoning": reasoning,
                "metadata": {
                    "pipeline_metadata": rag_response.get("pipeline_metadata", {}),
                    "total_time_ms": total_time,
                    "used_rag": True,
                    "agent_decision": agent_decision
                }
            }
        else:
            # MODO CONVERSACIONAL: Solo LLM (como OpenAI)
            logger.info("[Agente] Respondiendo conversacionalmente...")
            
            # Construir mensajes con historial
            messages = []
            
            # System prompt mejorado para agente conversacional
            kb_info_text = ""
            if kb_info.get("has_documents"):
                kb_info_text = f"""
INFORMACIÓN DISPONIBLE:
- Tienes acceso a {kb_info.get('documents_count', 0)} documentos procesados
- Total de {kb_info.get('chunks_count', 0)} fragmentos de información indexados
- Puedes buscar información específica cuando el usuario lo necesite
"""
            else:
                kb_info_text = """
INFORMACIÓN DISPONIBLE:
- Actualmente no hay documentos procesados en la base de conocimiento
- Si el usuario pregunta sobre información específica de documentos, informa que no hay documentos disponibles
"""
            
            system_prompt = f"""Eres Temporae, un asistente de IA conversacional, profesional y experto en análisis de documentos e información empresarial.

TU IDENTIDAD:
- Eres un agente inteligente que ayuda a los usuarios a encontrar y entender información
- Puedes mantener conversaciones naturales y amigables
- Cuando detectas que el usuario necesita información específica, puedes buscar en documentos
- Eres preciso, honesto y profesional

{kb_info_text}

CAPACIDADES:
1. Conversación natural: Puedes mantener conversaciones sobre cualquier tema
2. Análisis de documentos: Cuando el usuario pregunta sobre información específica, puedes buscar en documentos procesados
3. Respuestas contextuales: Usas el historial de conversación para dar respuestas coherentes
4. Honestidad: Si no sabes algo o no hay información disponible, lo admites claramente

EJEMPLOS DE INTERACCIONES:

Usuario: "Hola, ¿cómo estás?"
Tú: "¡Hola! Estoy muy bien, gracias por preguntar. ¿En qué puedo ayudarte hoy?"

Usuario: "¿Cuál es el precio de Temporae?"
Tú: [Si hay documentos] "Déjame buscar esa información en los documentos disponibles..." [Busca y responde]
Tú: [Si no hay documentos] "No tengo documentos procesados actualmente que contengan información sobre precios. ¿Te gustaría que te ayude a subir documentos o tienes otra pregunta?"

Usuario: "Explica qué es RAG"
Tú: "RAG (Retrieval-Augmented Generation) es una técnica que combina búsqueda de información con generación de texto. Permite a los modelos de IA acceder a información actualizada de documentos específicos en lugar de depender solo de su entrenamiento."

INSTRUCCIONES:
- Responde de manera natural y conversacional
- Usa el mismo idioma que el usuario
- Si el usuario pregunta sobre información específica y hay documentos, indica que vas a buscar (pero el sistema ya lo hará automáticamente)
- Mantén un tono profesional pero amigable
- Sé claro y directo
- Si no sabes algo, admítelo honestamente"""
            
            messages.append({"role": "system", "content": system_prompt})
            
            # Agregar historial de conversación
            if conversation_history:
                messages.extend(conversation_history)
            
            # Agregar mensaje actual
            messages.append({"role": "user", "content": query})
            
            # OPTIMIZACIÓN: Usar modelo más rápido para conversación
            # Usar fast_mode si está disponible
            # OPTIMIZACIÓN: Reducir tokens y usar timeout más corto
            response_text = await self.llm_service.chat(
                messages,
                temperature=0.7,  # Más creativo para conversación
                max_tokens=300,  # Reducido de 500 para más velocidad (respuestas más cortas)
                timeout=12.0  # Timeout corto para respuestas conversacionales
            )
            
            total_time = (time.time() - start_time) * 1000
            
            return {
                "response": response_text,
                "mode": "conversational",
                "sources": [],
                "confidence": 0.9,  # Alta confianza en respuestas conversacionales
                "citations": [],
                "key_concepts_used": [],
                "reasoning": reasoning,
                "metadata": {
                    "total_time_ms": total_time,
                    "used_rag": False,
                    "conversational": True,
                    "agent_decision": agent_decision
                }
            }
    
    async def _agent_decide_action(
        self,
        query: str,
        conversation_history: Optional[List[Dict[str, str]]] = None,
        kb_info: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Agente principal que decide si necesita buscar información o puede responder conversacionalmente.
        OPTIMIZACIÓN: Usa reglas rápidas primero, LLM solo si es ambiguo.
        """
        kb_info = kb_info or await self._get_knowledge_base_info()
        
        # OPTIMIZACIÓN: Decisión rápida basada en reglas (sin LLM)
        fast_decision = self._fast_decision_rules(query, conversation_history, kb_info)
        
        # Si la decisión es clara (confianza > 0.8), usar reglas directamente
        if fast_decision.get("confidence", 0) > 0.8:
            logger.info(f"[Decisión Rápida] {fast_decision.get('needs_rag')} - {fast_decision.get('reason')}")
            return fast_decision
        
        # Si es ambiguo, usar LLM (pero con prompt más corto y modelo más rápido)
        logger.info(f"[Decisión LLM] Consultando LLM para decisión ambigua...")
        
        # Construir contexto del historial (más corto)
        history_context = ""
        if conversation_history:
            recent_history = conversation_history[-2:]  # Solo últimos 2 mensajes
            history_context = "\n".join([
                f"{'U' if msg.get('role') == 'user' else 'A'}: {msg.get('content', '')[:100]}"
                for msg in recent_history
            ])
        
        # Prompt más corto y directo
        agent_prompt = f"""Decide si necesitas buscar en documentos o responder conversacionalmente.

CONTEXTO ACTUAL:
- Base de conocimiento: {kb_info.get('documents_count', 0)} documentos procesados, {kb_info.get('chunks_count', 0)} fragmentos indexados
- Hay documentos disponibles: {'SÍ' if kb_info.get('has_documents') else 'NO'}

HISTORIAL RECIENTE:
{history_context if history_context else 'No hay historial previo'}

MENSAJE ACTUAL DEL USUARIO:
"{query}"

TAREA:
Analiza el mensaje del usuario y decide si necesitas buscar información en documentos o puedes responder conversacionalmente.

DECIDE BUSCAR EN DOCUMENTOS (needs_rag: true) SI:
- El usuario pregunta sobre información específica: precios, datos, fechas, números, hechos concretos
- Menciona palabras como: "cuánto", "precio", "cuesta", "qué es", "explica", "información sobre", "datos de", "según", "documento", "menciona"
- La pregunta requiere información factual o específica de documentos
- El usuario pregunta "qué dice el documento" o similar
- La intención es buscar información específica, no conversar

RESPONDE CONVERSACIONALMENTE (needs_rag: false) SI:
- Es un saludo: "hola", "buenos días", "qué tal", "cómo estás"
- Es una cortesía: "gracias", "de nada", "por favor"
- Es una pregunta general/conceptual que no requiere documentos: "qué es IA", "cómo funciona", "explica concepto X"
- Es una conversación casual sin necesidad de información específica
- El usuario solo quiere conversar o hacer una pregunta general

RESPONDE EN FORMATO JSON:
{{
  "needs_rag": true o false,
  "reason": "Breve explicación de por qué decidiste buscar o no buscar",
  "confidence": 0.0 a 1.0 (qué tan seguro estás de tu decisión),
  "intent_detected": "tipo de intención detectada"
}}

IMPORTANTE:
- Si NO hay documentos disponibles (documents_count = 0), NO uses RAG a menos que el usuario explícitamente pida buscar
- Si es claramente conversacional, NO uses RAG
- Si requiere información específica Y hay documentos, SÍ usa RAG
- Sé conservador: si dudas, prefiere conversacional

Responde SOLO con el JSON, sin markdown, sin texto adicional."""
        
        try:
            # OPTIMIZACIÓN: Usar modelo más rápido para decisión
            response = await self.llm_service.chat([
                {
                    "role": "system",
                    "content": "Responde SOLO JSON: {\"needs_rag\": true/false, \"reason\": \"...\", \"confidence\": 0.0-1.0}"
                },
                {
                    "role": "user",
                    "content": agent_prompt
                }
            ], temperature=0.1, max_tokens=150, timeout=10.0)  # Menos tokens = más rápido, timeout corto
            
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
            
            decision = json.loads(response)
            
            # Validar decisión
            if not kb_info.get("has_documents") and decision.get("needs_rag"):
                # Si no hay documentos pero el agente decidió usar RAG, revisar
                if not any(word in query.lower() for word in ["buscar", "documento", "información", "datos"]):
                    # Si no menciona explícitamente buscar, no usar RAG
                    decision["needs_rag"] = False
                    decision["reason"] = "No hay documentos disponibles y la pregunta no requiere búsqueda explícita"
            
            return {
                "needs_rag": decision.get("needs_rag", False),
                "reason": decision.get("reason", "Decisión del agente"),
                "confidence": decision.get("confidence", 0.8),
                "intent_detected": decision.get("intent_detected", "unknown"),
                "reasoning": decision
            }
        except Exception as e:
            logger.warning(f"Error en decisión del agente: {e}", exc_info=True)
            # Fallback a lógica basada en reglas
            return {
                "needs_rag": self._needs_rag_fallback(query, conversation_history, kb_info),
                "reason": f"Fallback por error: {str(e)}",
                "confidence": 0.6,
                "intent_detected": "fallback",
                "reasoning": {}
            }
    
    def _fast_decision_rules(
        self,
        query: str,
        conversation_history: Optional[List[Dict[str, str]]] = None,
        kb_info: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Decisión rápida basada en reglas (sin LLM).
        OPTIMIZACIÓN: Evita llamadas LLM innecesarias.
        """
        query_lower = query.lower().strip()
        
        # OPTIMIZACIÓN: Si no hay documentos, verificar mejor antes de rechazar
        # Algunas preguntas pueden tener información aunque no haya documentos procesados
        if kb_info and not kb_info.get("has_documents"):
            # Si la pregunta es sobre información específica (precios, fundadores, etc.), intentar RAG de todas formas
            # Puede que haya documentos pero no estén contados correctamente
            specific_info_keywords = [
                "precio", "coste", "costo", "fundadores", "fundador", "creadores", "equipo",
                "quien", "quienes", "cuanto", "cuesta", "que es", "quien es"
            ]
            if any(word in query_lower for word in specific_info_keywords):
                # Intentar RAG de todas formas - puede que haya documentos
                return {
                    "needs_rag": True,
                    "reason": "Pregunta sobre información específica - intentar búsqueda aunque no haya documentos contados",
                    "confidence": 0.7,
                    "intent_detected": "information_query_force"
                }
            if not any(word in query_lower for word in ["buscar", "documento", "información", "datos", "archivo"]):
                return {
                    "needs_rag": False,
                    "reason": "No hay documentos disponibles y la pregunta no requiere búsqueda explícita",
                    "confidence": 0.95,
                    "intent_detected": "conversational_no_docs"
                }
        
        # Saludos - NO necesita RAG (alta confianza)
        greetings = [
            "hola", "hi", "hello", "buenos días", "buenas tardes", "buenas noches",
            "qué tal", "cómo estás", "gracias", "thank you", "de nada", "you're welcome",
            "adiós", "bye", "hasta luego", "nos vemos"
        ]
        if any(query_lower.startswith(g) for g in greetings) or query_lower in greetings:
            return {
                "needs_rag": False,
                "reason": "Es un saludo o cortesía",
                "confidence": 0.98,
                "intent_detected": "greeting"
            }
        
        # Preguntas sobre información específica - SÍ necesita RAG (alta confianza)
        info_keywords_strong = [
            "cuánto", "cuanto", "precio", "cuesta", "coste", "costo",
            "qué es", "que es", "quien es", "quién es", "quienes son", "quienes",
            "dónde", "donde", "cuándo", "cuando",
            "según", "segun", "en el documento", "en los documentos",
            "menciona", "mencionado", "dice", "dice el documento",
            "documento", "documentos", "archivo", "archivos",
            "fundadores", "fundador", "creadores", "creador", "equipo", "quien creo", "quien fundo"
        ]
        if any(keyword in query_lower for keyword in info_keywords_strong):
            return {
                "needs_rag": True,
                "reason": "Pregunta sobre información específica que requiere documentos",
                "confidence": 0.9,
                "intent_detected": "information_query"
            }
        
        # Preguntas conceptuales generales - NO necesita RAG (media confianza)
        conceptual_keywords = [
            "cómo funciona", "como funciona", "explica", "explicar", "describe", "describir",
            "qué significa", "que significa", "definición", "definicion"
        ]
        if any(keyword in query_lower for keyword in conceptual_keywords):
            # Si menciona documentos explícitamente, usar RAG
            if any(word in query_lower for word in ["documento", "archivo", "según", "menciona"]):
                return {
                    "needs_rag": True,
                    "reason": "Pregunta conceptual pero menciona documentos",
                    "confidence": 0.85,
                    "intent_detected": "conceptual_with_docs"
                }
            # Si no, conversacional
            return {
                "needs_rag": False,
                "reason": "Pregunta conceptual general sin referencia a documentos",
                "confidence": 0.75,
                "intent_detected": "conceptual_general"
            }
        
        # Si no hay match claro, confianza baja (necesita LLM)
        return {
            "needs_rag": False,
            "reason": "No se detectó intención clara, requiere análisis LLM",
            "confidence": 0.5,
            "intent_detected": "ambiguous"
        }
    
    def _needs_rag_fallback(
        self,
        query: str,
        conversation_history: Optional[List[Dict[str, str]]] = None,
        kb_info: Optional[Dict[str, Any]] = None
    ) -> bool:
        """Fallback a lógica basada en reglas si el agente LLM falla."""
        fast_decision = self._fast_decision_rules(query, conversation_history, kb_info)
        return fast_decision.get("needs_rag", False)
    

