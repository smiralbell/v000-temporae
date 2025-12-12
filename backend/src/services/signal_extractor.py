"""
Signal extraction service - extracts relevant signals from document chunks.
"""
import json
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone
from backend.src.llm.openrouter_service import OpenRouterLLMService
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


class SignalExtractor:
    """Service for extracting signals from document chunks."""
    
    def __init__(self):
        self.llm_service = OpenRouterLLMService()
    
    async def extract_signals_from_chunk(
        self,
        chunk_text: str,
        chunk_metadata: Dict[str, Any],
        tenant_id: str  # ✅ AÑADIDO: tenant_id explícito
    ) -> List[Dict[str, Any]]:
        """
        Extract relevant signals from a chunk using LLM.
        
        Args:
            chunk_text: Text content of the chunk
            chunk_metadata: Metadata of the chunk (document_id, chunk_id, etc.)
            tenant_id: Tenant ID for multi-tenant isolation (required)
        
        Returns:
            List of signal dictionaries in the required format
        """
        # ✅ VALIDAR tenant_id
        if not tenant_id:
            raise ValueError("tenant_id is required for signal extraction")
        
        if not chunk_text or len(chunk_text.strip()) < 10:
            logger.debug("Chunk too short, skipping signal extraction")
            return []
        
        try:
            # ✅ ASEGURAR tenant_id en metadata
            tenant_id_in_metadata = chunk_metadata.get('tenant_id', tenant_id)
            if tenant_id_in_metadata != tenant_id:
                logger.warning(
                    f"tenant_id mismatch: parameter={tenant_id}, metadata={tenant_id_in_metadata}. Using parameter value."
                )
            
            # Usar metadata segura con tenant_id del parámetro (más confiable)
            chunk_metadata_safe = {**chunk_metadata, 'tenant_id': tenant_id}
            
            # Construir prompt para el LLM
            prompt = self._build_extraction_prompt(chunk_text, chunk_metadata_safe)
            
            # Llamar al LLM
            response = await self.llm_service.chat(
                messages=[
                    {
                        "role": "system",
                        "content": "Eres un asistente experto en extraer señales relevantes de documentos empresariales. "
                                 "Debes identificar información importante como: fechas límite, decisiones, acciones requeridas, "
                                 "números importantes, personas mencionadas, áreas de negocio, etc. "
                                 "Responde SIEMPRE con un JSON válido, incluso si no hay señales (lista vacía)."
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                temperature=0.3,  # Baja temperatura para respuestas más consistentes
                max_tokens=2000
            )
            
            # Parsear respuesta JSON
            signals = self._parse_llm_response(response, chunk_metadata_safe)
            
            logger.debug(f"Extracted {len(signals)} signals from chunk (tenant: {tenant_id})")
            return signals
            
        except Exception as e:
            logger.error(
                f"Error extracting signals from chunk: {e}",
                exc_info=True,
                extra={
                    "chunk_id": chunk_metadata.get('chunk_id'),
                    "document_id": chunk_metadata.get('document_id'),
                    "tenant_id": tenant_id
                }
            )
            # En caso de error, devolver lista vacía (no fallar el pipeline)
            return []
    
    def _build_extraction_prompt(
        self,
        chunk_text: str,
        chunk_metadata: Dict[str, Any]
    ) -> str:
        """Build the prompt for signal extraction."""
        # Información del contexto
        document_type = chunk_metadata.get('document_type', 'unknown')
        source = chunk_metadata.get('source', 'unknown')
        
        prompt = f"""Analiza el siguiente texto y extrae señales relevantes.

Contexto:
- Tipo de documento: {document_type}
- Fuente: {source}

Texto a analizar:
{chunk_text[:3000]}  # Limitar a 3000 caracteres para no saturar el LLM

Instrucciones:
1. Identifica información importante: fechas límite, decisiones, acciones requeridas, números importantes, personas, áreas de negocio, etc.
2. Para cada señal encontrada, crea un objeto con:
   - tipo_senal: Tipo de señal (ej: "fecha_limite", "decision", "accion_requerida", "numero_importante", "persona_mention", "area_negocio", etc.)
   - contenido: Objeto con los campos relevantes (ej: {{"fecha": "2025-12-31", "descripcion": "..."}})
   - metadata: Objeto con información adicional

3. Responde SOLO con un JSON válido en este formato exacto:
[
  {{
    "tipo_senal": "string",
    "contenido": {{ "campo": "valor" }},
    "metadata": {{
      "timestamp": "<ISO datetime>",
      "fuente": "<slack/drive/email/chunk>",
      "document_id": "string",
      "chunk_id": "string",
      "criticidad": "<baja/media/alta>",
      "area": "<ventas/finanzas/it/rrhh/...>",
      "persona": "string/null"
    }}
  }}
]

Si no hay señales relevantes, devuelve: []

IMPORTANTE: Responde SOLO con el JSON, sin texto adicional."""
        
        return prompt
    
    def _parse_llm_response(
        self,
        response: str,
        chunk_metadata: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        Parse LLM response and format signals.
        
        Args:
            response: Raw response from LLM
            chunk_metadata: Metadata to enrich signals
        
        Returns:
            List of formatted signal dictionaries
        """
        try:
            # Limpiar respuesta (puede tener markdown code blocks)
            cleaned_response = response.strip()
            if cleaned_response.startswith("```json"):
                cleaned_response = cleaned_response[7:]
            if cleaned_response.startswith("```"):
                cleaned_response = cleaned_response[3:]
            if cleaned_response.endswith("```"):
                cleaned_response = cleaned_response[:-3]
            cleaned_response = cleaned_response.strip()
            
            # Parsear JSON
            signals = json.loads(cleaned_response)
            
            if not isinstance(signals, list):
                logger.warning("LLM response is not a list, wrapping it")
                signals = [signals] if signals else []
            
            # Enriquecer cada señal con metadata y validar
            enriched_signals = []
            for signal in signals:
                if not isinstance(signal, dict):
                    continue
                
                # Validar estructura básica
                if 'tipo_senal' not in signal:
                    continue
                
                # Enriquecer metadata
                signal_metadata = signal.get('metadata', {})
                
                # Añadir información del chunk
                signal_metadata['timestamp'] = datetime.now(timezone.utc).isoformat()
                signal_metadata['fuente'] = chunk_metadata.get('source', 'chunk')
                signal_metadata['document_id'] = str(chunk_metadata.get('document_id', ''))
                signal_metadata['chunk_id'] = str(chunk_metadata.get('chunk_id', ''))
                
                # Asegurar criticidad (default: baja)
                if 'criticidad' not in signal_metadata:
                    signal_metadata['criticidad'] = 'baja'
                elif signal_metadata['criticidad'] not in ['baja', 'media', 'alta']:
                    signal_metadata['criticidad'] = 'baja'
                
                # Asegurar área si no está
                if 'area' not in signal_metadata:
                    signal_metadata['area'] = None
                
                # Asegurar persona si no está
                if 'persona' not in signal_metadata:
                    signal_metadata['persona'] = None
                
                signal['metadata'] = signal_metadata
                
                # Asegurar contenido
                if 'contenido' not in signal:
                    signal['contenido'] = {}
                
                enriched_signals.append(signal)
            
            return enriched_signals
            
        except json.JSONDecodeError as e:
            logger.error(
                f"Error parsing LLM response as JSON: {e}",
                extra={
                    "response_preview": response[:200] if response else "empty"
                }
            )
            return []
        except Exception as e:
            logger.error(f"Error processing LLM response: {e}", exc_info=True)
            return []

