"""OpenRouter LLM service for chat."""
from typing import List, Dict, Optional
import httpx
from backend.src.config import settings


class OpenRouterLLMService:
    """Service for generating chat responses using OpenRouter."""
    
    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None, fast_mode: bool = False):
        self.api_key = api_key or settings.openrouter_api_key
        # OPTIMIZACIÓN: Usar modelo rápido por defecto (gemini-flash es 3-5x más rápido que gpt-4o-mini)
        if model:
            self.model = model
        elif fast_mode:
            self.model = settings.openrouter_chat_model_fast
        else:
            self.model = settings.openrouter_chat_model  # Por defecto: gemini-flash-1.5 (rápido y de calidad)
        self.base_url = "https://openrouter.ai/api/v1"
        # Verificar que la API key esté configurada correctamente
        self.has_client = bool(
            self.api_key and 
            self.api_key.strip() and 
            self.api_key != "your-openrouter-api-key-here" and
            len(self.api_key) > 20 and
            self.api_key.startswith("sk-or-v1-")
        )
        
        if not self.has_client:
            print(f"⚠️  OpenRouter API Key no configurada correctamente. Valor: {self.api_key[:10] if self.api_key else 'None'}...")
    
    async def chat(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        timeout: Optional[float] = None  # OPTIMIZACIÓN: Timeout configurable
    ) -> str:
        """
        Generate chat response using OpenRouter.
        
        Args:
            messages: List of message dicts with 'role' and 'content'
            temperature: Sampling temperature (0-2)
            max_tokens: Maximum tokens to generate
            timeout: Timeout en segundos (default: 15 para respuestas rápidas)
        
        Returns:
            Generated response text
        """
        if not self.has_client:
            return "Lo siento, no tengo configurada la API de OpenRouter. Por favor, configura OPENROUTER_API_KEY en el archivo .env"
        
        try:
            # OPTIMIZACIÓN: Timeout más corto para respuestas más rápidas
            # 15 segundos para respuestas conversacionales simples (antes 30)
            # Si max_tokens es bajo (<200), usar timeout aún más corto (8s)
            if timeout is None:
                if max_tokens and max_tokens < 200:
                    timeout = 8.0  # Respuestas muy cortas = timeout muy corto
                else:
                    timeout = 15.0  # Default más rápido
            
            async with httpx.AsyncClient(timeout=timeout) as client:
                payload = {
                    "model": self.model,
                    "messages": messages,
                    "temperature": temperature
                }
                
                if max_tokens:
                    payload["max_tokens"] = max_tokens
                
                response = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                        "HTTP-Referer": "https://github.com/pipeshub-lite",
                        "X-Title": "PipesHub-Lite"
                    },
                    json=payload
                )
                response.raise_for_status()
                data = response.json()
                
                # Extraer la respuesta
                if "choices" in data and len(data["choices"]) > 0:
                    return data["choices"][0]["message"]["content"]
                else:
                    return "No se pudo generar una respuesta."
                    
        except httpx.HTTPStatusError as e:
            print(f"Error HTTP de OpenRouter: {e.response.status_code} - {e.response.text}")
            return f"Error al conectar con OpenRouter: {e.response.status_code}"
        except httpx.RequestError as e:
            print(f"Error de red al conectar con OpenRouter: {e}")
            return "Error de conexión con OpenRouter. Verifica tu conexión a internet."
        except Exception as e:
            print(f"Error inesperado al usar OpenRouter: {e}")
            return f"Error inesperado: {str(e)}"
    
    async def chat_with_context(
        self,
        user_query: str,
        context_chunks: List[Dict[str, any]],
        conversation_history: Optional[List[Dict[str, str]]] = None
    ) -> str:
        """
        Generate chat response with RAG context.
        
        Args:
            user_query: User's question
            context_chunks: List of relevant document chunks
            conversation_history: Previous messages in conversation
        
        Returns:
            Generated response
        """
        # Construir el contexto de los documentos - ESTRUCTURADO Y OPTIMIZADO (estilo PipesHub AI)
        context_text = ""
        if context_chunks:
            # Filtrar y ordenar chunks por relevancia
            valid_chunks = []
            for chunk in context_chunks:
                content = chunk.get('content', '')
                if not content and isinstance(chunk, dict) and 'payload' in chunk:
                    content = chunk['payload'].get('content', '') if isinstance(chunk['payload'], dict) else ''
                
                if content and content.strip():
                    score = chunk.get('score', 0) or chunk.get('final_score', 0)
                    metadata = chunk.get('metadata', {})
                    document_id = chunk.get('document_id', '')
                    
                    valid_chunks.append({
                        'content': content.strip(),
                        'score': score,
                        'metadata': metadata,
                        'document_id': document_id,
                        'chunk_type': metadata.get('chunk_type', 'paragraph')
                    })
            
            # Ordenar por score (mejores primero)
            valid_chunks.sort(key=lambda x: -x.get('score', 0))
            
            # Tomar los mejores chunks (hasta 10, pero priorizar los de mayor score)
            top_chunks = valid_chunks[:10]
            
            if top_chunks:
                # Analizar query para mejor contexto
                query_lower = user_query.lower()
                query_words = [w for w in query_lower.split() if len(w) > 2]
                
                # Separar chunks altamente relevantes de los menos relevantes
                highly_relevant = []
                relevant = []
                
                for chunk in top_chunks:
                    content_lower = chunk['content'].lower()
                    # Contar matches de palabras clave
                    matches = sum(1 for word in query_words if word in content_lower)
                    match_ratio = matches / max(len(query_words), 1) if query_words else 0
                    
                    # Criterios para alta relevancia:
                    # 1. Alto score (> 0.4)
                    # 2. Alto match ratio (> 0.5)
                    # 3. Contiene palabras clave importantes
                    if match_ratio >= 0.5 or chunk['score'] > 0.4 or matches >= 2:
                        highly_relevant.append(chunk)
                    else:
                        relevant.append(chunk)
                
                # Construir contexto estructurado - MEJORADO
                context_text = "=== DOCUMENTOS DISPONIBLES ===\n\n"
                context_text += "Los siguientes documentos contienen información relevante para tu pregunta.\n"
                context_text += "Los documentos marcados con ⭐ son los más relevantes - revísalos primero.\n\n"
                
                # Mostrar primero los altamente relevantes
                all_chunks = highly_relevant + relevant
                
                for i, chunk in enumerate(all_chunks[:10], 1):  # Aumentado a 10 chunks para más contexto
                    content = chunk['content']
                    chunk_type = chunk.get('chunk_type', 'paragraph')
                    
                    # Incluir más contenido si es altamente relevante (aumentado)
                    max_length = 2500 if chunk in highly_relevant else 2000
                    if len(content) > max_length:
                        # Truncar inteligentemente (en párrafo completo)
                        truncated = content[:max_length]
                        last_period = truncated.rfind('.')
                        last_newline = truncated.rfind('\n')
                        # Usar el que esté más cerca del final
                        cut_point = max(last_period, last_newline)
                        if cut_point > max_length * 0.7:  # Si hay punto/salto cerca del final
                            content = truncated[:cut_point + 1] + "..."
                        else:
                            content = truncated + "..."
                    
                    # Marcar relevancia
                    relevance_marker = "⭐ ALTA RELEVANCIA" if chunk in highly_relevant else "Relevante"
                    score_marker = f"(Relevancia: {chunk['score']:.3f})"
                    
                    # Tipo de chunk
                    type_marker = ""
                    if chunk_type == 'table':
                        type_marker = "[TABLA] "
                    elif chunk_type == 'section':
                        type_marker = "[SECCIÓN] "
                    elif chunk_type == 'list':
                        type_marker = "[LISTA] "
                    
                    context_text += f"--- Documento {i}: {relevance_marker} {score_marker} ---\n"
                    context_text += f"{type_marker}{content}\n\n"
                
                # Resumen de contexto - MEJORADO
                context_text += f"\n=== RESUMEN ===\n"
                context_text += f"Total de documentos analizados: {len(all_chunks)}\n"
                context_text += f"Documentos altamente relevantes (⭐): {len(highly_relevant)}\n"
                context_text += f"Documentos relevantes: {len(relevant)}\n"
                context_text += f"\nIMPORTANTE: Revisa TODOS los documentos, especialmente los marcados con ⭐. Busca sinónimos y términos relacionados."
                
                # Contexto construido con chunks relevantes
            else:
                context_text = "No se encontró información relevante en los documentos subidos.\n\n"
                # Todos los chunks están vacíos o sin contenido válido - usar fallback
        else:
            context_text = "No se encontró información relevante en los documentos subidos.\n\n"
        
        # Debug: mostrar qué se está enviando al LLM
        print(f"📤 Contexto enviado al LLM: {len(context_text)} caracteres")
        if context_text and len(context_text) > 500:
            print(f"   Preview: {context_text[:500]}...")
        
        # Construir mensajes del sistema y usuario - PROMPT MEJORADO Y SIMPLIFICADO
        system_message = {
            "role": "system",
            "content": """Eres Temporae, un asistente de IA experto en análisis de documentos. Tu objetivo es extraer información precisa y útil de los documentos proporcionados.

MISIÓN:
- Analizar documentos con atención al detalle
- Extraer información relevante, incluso si está expresada de forma indirecta o con sinónimos
- Responder preguntas con información específica y precisa de los documentos
- Proporcionar respuestas completas y útiles

TÉCNICAS CLAVE:
1. **Búsqueda semántica**: Busca sinónimos y términos relacionados
   - "precio" = coste, costo, tarifa, pago, factura, suscripción, créditos, valor
   - "gratis" = gratuito, free, sin costo, sin pago, sin cargo

2. **Extracción de datos**: Identifica y extrae:
   - Números, precios, cantidades, porcentajes
   - Fechas, períodos, plazos
   - Nombres, entidades, productos

3. **Síntesis**: Combina información de múltiples documentos cuando sea necesario

4. **Análisis contextual**: Asocia conceptos relacionados (ej: "Temporae" + "precio")

REGLAS:
✅ SÍ: Usar información parcial o indirecta, buscar sinónimos, citar datos específicos, combinar información de múltiples documentos
❌ NO: Inventar información, ignorar información relevante, dar respuestas genéricas cuando hay información específica

FORMATO:
- Claro y directo
- Cita datos específicos (números, precios, fechas)
- Responde en el mismo idioma que el usuario
- Si no hay información, di claramente "No tengo información sobre esto en los documentos proporcionados" """
        }
        
        # Construir prompt MEJORADO - Más agresivo en buscar información
        user_message_content = f"""=== DOCUMENTOS ===

{context_text}

=== PREGUNTA ===
{user_query}

=== TAREA ===
Analiza TODOS los documentos de arriba y responde la pregunta del usuario.

INSTRUCCIONES CRÍTICAS:
1. **BUSCA A FONDO**: Revisa TODOS los documentos, especialmente los marcados con ⭐
   - Busca sinónimos y términos relacionados
   - Ejemplo: "precio" → coste, costo, tarifa, pago, factura, suscripción
   - Ejemplo: "fundadores" → creadores, founders, equipo, quién creó, quién fundó, fundador, creador
   - Ejemplo: "quienes son" → quién es, quiénes, equipo, personas, miembros

2. **EXTRAE DATOS ESPECÍFICOS**:
   - Números, precios, cantidades
   - Fechas, períodos
   - Nombres, productos, entidades, personas

3. **BUSCA INFORMACIÓN INDIRECTA**:
   - Si la pregunta es "quienes son los fundadores", busca también: "equipo", "creadores", "fundador", "quien creo"
   - Si la pregunta es sobre "precio", busca también: "coste", "costo", "tarifa", "pago", "factura"
   - La información puede estar expresada de forma diferente pero ser relevante

4. **SI ENCUENTRAS INFORMACIÓN (aunque sea parcial o indirecta)**:
   - Úsala para responder de manera clara y específica
   - Cita datos exactos (números, precios, fechas, nombres)
   - Si hay información en múltiples documentos, combínala
   - NO digas "no tengo información" si encuentras algo relevante

5. **SOLO di "No tengo información" si**:
   - Has revisado TODOS los documentos
   - Has buscado sinónimos y términos relacionados
   - Realmente NO hay información relevante

IMPORTANTE: Revisa TODOS los documentos antes de decir "no tengo información". Busca sinónimos y términos relacionados.

=== RESPUESTA ===
Responde la pregunta del usuario basándote en los documentos. Sé específico, preciso y útil. Si encuentras información relevante, úsala."""
        
        messages = [system_message]
        
        # Agregar historial de conversación si existe
        if conversation_history:
            messages.extend(conversation_history)
        
        # Agregar mensaje del usuario
        messages.append({
            "role": "user",
            "content": user_message_content
        })
        
        # OPTIMIZACIÓN: Temperatura más baja para respuestas más precisas y menos alucinaciones
        return await self.chat(messages, temperature=0.3, max_tokens=1500)

