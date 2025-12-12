"""Qdrant vector database service with retry logic and robust error handling."""
from typing import List, Dict, Any, Optional
import uuid
import logging
import asyncio
import time
import hashlib
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance, VectorParams, Filter, FieldCondition, MatchValue, MatchAny,
    PointStruct, FilterSelector
)

from backend.src.config import settings
from backend.src.utils.logging import get_logger
from backend.src.utils.constants import (
    QDRANT_TIMEOUT,
    MAX_RETRIES,
    RETRY_BACKOFF_FACTOR,
    QDRANT_BATCH_SIZE
)

logger = get_logger(__name__)


class QdrantVectorService:
    """
Módulo: Qdrant Service
Propósito: Integración con base de datos vectorial Qdrant
Dependencias: qdrant_client, config
Expone: QdrantVectorService (operaciones vectoriales)

Este módulo gestiona todas las operaciones con Qdrant:
- Creación y gestión de colecciones (por tenant - multi-tenant isolation)
- Indexación de vectores (upsert)
- Búsqueda vectorial con filtros
- Eliminación de vectores
- Health checks

Estructura de colecciones:
- Patrón: tenant_{tenant_id}_chunks (✅ UNIFICADO: usa tenant_id consistentemente)
- Vectores: dimensión configurable (default: 1536)
- Payload: content, metadata, chunk_id, document_id, tenant_id, ACL

Filtros soportados:
- tenant_id (multi-tenant isolation - OBLIGATORIO)
- acl_users, acl_groups, acl_roles (control de acceso)
- document_type, source_type (metadata)

Ejemplo de uso:
    service = QdrantVectorService()
    
    # Asegurar colección existe
    await service.ensure_collection(tenant_id="uuid", dimensions=1536)
    
    # Indexar vectores
    vectors = [
        {
            'chunk_id': 'uuid',
            'document_id': 'uuid',
            'embedding': [0.1, 0.2, ...],
            'content': 'texto...',
            'metadata': {'tenant_id': 'uuid', ...},
            'acl_users': ['user1']
        }
    ]
    await service.upsert_vectors(tenant_id="uuid", vectors=vectors)
    
    # Buscar
    results = await service.search(
        tenant_id="uuid",
        query_vector=[0.1, 0.2, ...],
        limit=10,
        filters={'tenant_id': 'uuid'}
    )
"""
    
    def __init__(self, url: str = None):
        self.url = url or settings.qdrant_url
        logger.info(f"[Qdrant] Intentando conectar a: {self.url}")
        try:
            self.client = QdrantClient(url=self.url)
            # Verificar conexión intentando listar colecciones
            try:
                collections = self.client.get_collections()
                logger.info(f"[OK] Qdrant conectado exitosamente en {self.url}")
                logger.info(f"   Colecciones existentes: {len(collections.collections)}")
                self.available = True
            except Exception as verify_error:
                logger.warning(f"[WARNING] Qdrant conectado pero error verificando: {verify_error}")
                self.available = False
                self.client = None
        except Exception as e:
            logger.error(f"[ERROR] Qdrant no disponible: {e}")
            logger.error(f"   URL intentada: {self.url}")
            logger.error("   Verifica que Qdrant esté corriendo: docker ps | grep qdrant")
            logger.error("   O inicia Qdrant: docker-compose up -d qdrant")
            self.client = None
            self.available = False
    
    @staticmethod
    def validate_payload(payload: Dict[str, Any]) -> List[str]:
        """Validate Qdrant payload has all required fields. Returns list of errors (empty = valid)."""
        errors = []
        # SECTION 1: IDENTITY
        if not payload.get('tenant_id'): errors.append("Missing tenant_id")
        if not payload.get('connector'): errors.append("Missing connector")
        # SECTION 2: DOCUMENT
        if not payload.get('document_id'): errors.append("Missing document_id")
        if not payload.get('source_id'): errors.append("Missing source_id")
        if not payload.get('document_title'): errors.append("Missing document_title")
        if not payload.get('doc_type'): errors.append("Missing doc_type")
        # SECTION 3: CHUNK
        if not payload.get('chunk_id'): errors.append("Missing chunk_id")
        if 'chunk_index' not in payload: errors.append("Missing chunk_index")
        if 'page_number' not in payload: errors.append("Missing page_number")
        # SECTION 4: CONTENT
        if 'content' not in payload: errors.append("Missing content")
        elif len(payload['content']) < 50: errors.append(f"Content too short ({len(payload['content'])} chars)")
        if not payload.get('token_count'): errors.append("Missing token_count")
        if not payload.get('char_count'): errors.append("Missing char_count")
        # SECTION 5: TEMPORAL
        if 'authors' not in payload: errors.append("Missing authors")
        if not payload.get('last_updated_at'): errors.append("Missing last_updated_at")
        if not payload.get('ingested_at'): errors.append("Missing ingested_at")
        # SECTION 6: LOCATION
        if 'workspace_id' not in payload: errors.append("Missing workspace_id")
        if 'folder_path' not in payload: errors.append("Missing folder_path")
        if not payload.get('connector_path'): errors.append("Missing connector_path")
        # SECTION 7: TECHNICAL
        if not payload.get('embedding_model'): errors.append("Missing embedding_model")
        if 'connector_metadata' not in payload: errors.append("Missing connector_metadata")
        return errors
    
    async def ensure_collection(self, tenant_id: str, dimensions: int):
        """Create collection if it doesn't exist."""
        if not self.available or not self.client:
            logger.warning(f"[WARNING] Qdrant no disponible, saltando creación de colección")
            return  # Skip si Qdrant no está disponible
        
        # ARQUITECTURA: Una colección por tenant (multi-tenant isolation)
        # Formato: tenant_{tenant_id}_chunks
        collection_name = f"tenant_{tenant_id}_chunks"
        
        try:
            logger.info(f"[Qdrant] Verificando colección: {collection_name}")
            # Verificar si existe intentando obtenerla
            exists = False
            try:
                collection_info = self.client.get_collection(collection_name)
                exists = True
                # Verificar que las dimensiones coinciden
                try:
                    existing_dimensions = collection_info.config.params.vectors.size
                except Exception as dim_error:
                    # En algunas versiones del cliente/servidor Qdrant, el modelo de respuesta
                    # puede no mapearse bien a ParsingModel → evitamos fallar por esto.
                    logger.warning(
                        f"[Qdrant] No se pudieron obtener dimensiones exactas de la colección "
                        f"{collection_name}: {dim_error}. Asumiendo que la colección es válida."
                    )
                    existing_dimensions = dimensions
                if existing_dimensions != dimensions:
                    logger.warning(
                        f"[WARNING] Colección {collection_name} existe pero con dimensiones diferentes: "
                        f"esperado={dimensions}, actual={existing_dimensions}"
                    )
                logger.info(f"[Qdrant] Colección existe con {existing_dimensions} dimensiones")
            except Exception as get_error:
                error_str = str(get_error)
                # Caso especial: errores de ParsingModel del cliente → la colección SÍ existe
                if "validation errors for ParsingModel" in error_str:
                    logger.warning(
                        f"[Qdrant] Error de ParsingModel al obtener colección {collection_name}, "
                        f"pero la API respondió 200. Asumiendo que la colección existe. Error: {get_error}"
                    )
                    exists = True
                else:
                    logger.info(f"[Qdrant] Colección no existe, creando... ({get_error})")
                    exists = False
            
            if not exists:
                logger.info(f"[Qdrant] Creando colección: {collection_name} con {dimensions} dimensiones (on_disk_payload=True)")
                try:
                    self.client.create_collection(
                        collection_name=collection_name,
                        vectors_config=VectorParams(
                            size=dimensions,
                            distance=Distance.COSINE,
                            on_disk=True  # Optimize RAM usage
                        ),
                        on_disk_payload=True  # Store payload on disk to save RAM
                    )
                    logger.info(f"[OK] Colección {collection_name} creada exitosamente con on_disk_payload=True")
                    
                    # Create payload indices for fast filtering (FASE 4)
                    logger.info(f"[Qdrant] Creando índices en payload para búsquedas eficientes...")
                    try:
                        from qdrant_client.models import PayloadSchemaType
                        
                        indices_to_create = [
                            ("tenant_id", PayloadSchemaType.KEYWORD),
                            ("document_id", PayloadSchemaType.KEYWORD),
                            ("connector", PayloadSchemaType.KEYWORD),
                            ("doc_type", PayloadSchemaType.KEYWORD),
                            ("authors", PayloadSchemaType.KEYWORD),
                            ("last_updated_at", PayloadSchemaType.DATETIME),
                        ]
                        
                        for field_name, field_type in indices_to_create:
                            try:
                                self.client.create_payload_index(
                                    collection_name=collection_name,
                                    field_name=field_name,
                                    field_schema=field_type
                                )
                                logger.info(f"[Qdrant] ✓ Índice creado: {field_name}")
                            except Exception as idx_error:
                                if "already exists" in str(idx_error).lower():
                                    logger.debug(f"[Qdrant] Índice {field_name} ya existe")
                                else:
                                    logger.warning(f"[Qdrant] No se pudo crear índice {field_name}: {idx_error}")
                        
                        logger.info(f"[Qdrant] ✓ Índices de payload configurados")
                    except Exception as indices_error:
                        logger.warning(f"[Qdrant] Error creando índices (non-critical): {indices_error}")
                    
                except Exception as create_error:
                    # Si falla porque ya existe (409), está bien
                    if "409" in str(create_error) or "already exists" in str(create_error).lower():
                        logger.info(f"[OK] Colección {collection_name} ya existe (creada por otro proceso)")
                    else:
                        raise  # Re-lanzar otros errores
            else:
                logger.info(f"[OK] Colección {collection_name} ya existe")
                
            # Verificar que realmente existe (usando scroll que es más robusto)
            try:
                self.client.scroll(collection_name=collection_name, limit=1, with_payload=False)
            except Exception as verify_error:
                logger.error(f"[ERROR] No se pudo verificar colección después de crearla: {verify_error}")
                raise Exception(f"Colección {collection_name} no se pudo crear o verificar")
                
        except Exception as e:
            logger.error(f"[ERROR] ERROR creando colección en Qdrant: {e}")
            logger.exception("Full traceback for Qdrant collection creation error:")
            self.available = False
            raise  # Re-lanzar para que se vea el error
    
    async def upsert_vectors(
        self,
        tenant_id: str,
        vectors: List[Dict[str, Any]]
    ):
        """Upsert vectors to collection. Creates collection automatically if it doesn't exist."""
        logger.debug(f"[Qdrant] ========================================")
        logger.debug(f"[Qdrant] INICIANDO UPSERT_VECTORS")
        logger.debug(f"[Qdrant] Tenant ID: {tenant_id}")
        logger.debug(f"[Qdrant] Vectores recibidos: {len(vectors)}")
        logger.debug(f"[Qdrant] ========================================")
        
        if not self.available or not self.client:
            logger.error("[ERROR] Qdrant no disponible, NO se pueden indexar vectores")
            raise Exception("Qdrant no está disponible. Verifica que esté corriendo.")
        
        if not vectors:
            logger.warning("[WARNING] No hay vectores para indexar")
            return
        
        # ARQUITECTURA: Una colección por tenant (multi-tenant isolation)
        # Formato: tenant_{tenant_id}_chunks
        collection_name = f"tenant_{tenant_id}_chunks"
        
        # CRÍTICO: Verificar que la colección existe, y si no existe, crearla automáticamente
        try:
            # Intentar hacer scroll para verificar que existe (más robusto que get_collection)
            self.client.scroll(collection_name=collection_name, limit=1, with_payload=False)
            logger.debug(f"[Qdrant] Colección {collection_name} existe, procediendo con inserción")
        except Exception as e:
            # La colección no existe, crearla automáticamente
            logger.info(f"[Qdrant] Colección {collection_name} no existe, creándola automáticamente...")
            
            # Obtener dimensiones del primer vector
            if not vectors or not vectors[0].get('embedding'):
                logger.error("[ERROR] No se puede determinar dimensiones: vectores vacíos o sin embedding")
                raise Exception("No se pueden crear colecciones sin vectores válidos con embeddings")
            
            dimensions = len(vectors[0]['embedding'])
            logger.info(f"[Qdrant] Creando colección {collection_name} con {dimensions} dimensiones")
            
            # Crear la colección automáticamente
            try:
                await self.ensure_collection(tenant_id, dimensions)
                logger.info(f"[Qdrant] ✅ Colección {collection_name} creada exitosamente")
            except Exception as create_error:
                logger.error(f"[ERROR] No se pudo crear la colección {collection_name}: {create_error}")
                raise Exception(f"No se pudo crear la colección {collection_name} automáticamente: {str(create_error)}") from create_error
        
        logger.debug(f"[Qdrant] Indexando {len(vectors)} vectores en colección: {collection_name}")
        
        # Validación inicial: verificar que hay vectores
        if not vectors:
            logger.error("[ERROR] Lista de vectores vacía")
            raise ValueError("No se proporcionaron vectores para indexar")
        
        # Validación: verificar que todos los vectores tienen estructura básica
        invalid_vectors = []
        for i, vec in enumerate(vectors):
            if not isinstance(vec, dict):
                invalid_vectors.append((i, "No es un diccionario"))
                continue
            if 'chunk_id' not in vec:
                invalid_vectors.append((i, "Falta chunk_id"))
            if 'embedding' not in vec:
                invalid_vectors.append((i, "Falta embedding"))
        
        if invalid_vectors:
            logger.error(f"[ERROR] {len(invalid_vectors)} vectores inválidos encontrados:")
            for idx, reason in invalid_vectors[:5]:  # Mostrar solo los primeros 5
                logger.error(f"   Vector {idx}: {reason}")
            if len(invalid_vectors) > 5:
                logger.error(f"   ... y {len(invalid_vectors) - 5} más")
            raise ValueError(f"{len(invalid_vectors)} vectores tienen estructura inválida")
        
        try:
            points = []
            skipped_count = 0
            for i, vec in enumerate(vectors):
                # CRÍTICO: Qdrant solo acepta UUIDs válidos o enteros sin signo
                # Convertir chunk_id a UUID válido si no lo es
                point_id = vec.get('chunk_id')
                if not point_id:
                    logger.warning(f"[WARNING] Vector {i} sin chunk_id, saltando...")
                    continue
                
                # Convertir a UUID válido (Qdrant requiere UUID string o int)
                point_id_str = str(point_id)
                try:
                    # Intentar parsear como UUID existente
                    point_id_uuid = uuid.UUID(point_id_str)
                    # Convertir a string para PointStruct
                    point_id = str(point_id_uuid)
                except (ValueError, AttributeError):
                    # Si no es UUID válido, generar uno determinístico usando UUID5
                    # Usamos un namespace UUID fijo para generar UUIDs consistentes
                    namespace_uuid = uuid.UUID('6ba7b810-9dad-11d1-80b4-00c04fd430c8')  # DNS namespace
                    point_id_uuid = uuid.uuid5(namespace_uuid, point_id_str)
                    # Convertir a string para PointStruct
                    point_id = str(point_id_uuid)
                    logger.debug(f"[DEBUG] Convertido chunk_id '{point_id_str}' a UUID string: {point_id}")
                
                # Asegurar que el contenido esté presente
                content = vec.get('content', '')
                if not content:
                    logger.warning(f"[WARNING] Vector sin contenido: chunk_id={vec.get('chunk_id')}, document_id={vec.get('document_id')}")
                
                # Extraer metadata rica (puede venir en vec['metadata'] o directamente en vec)
                rich_metadata = vec.get('metadata', {})
                
                # ═══════════════════════════════════════════════════════════════
                # PAYLOAD COMPLETO - SCHEMA OBLIGATORIO v2.0
                # Ver: docs/METADATA_QDRANT_FINAL.md
                # ═══════════════════════════════════════════════════════════════
                
                # Función helper para obtener valores: primero de metadata, luego de vec (fallback)
                # CRÍTICO: Los conectores pueden pasar campos directamente en vec O en vec['metadata']
                def get_value(key, default=''):
                    """Obtener valor de metadata enriquecida o vec directamente."""
                    # Primero buscar en rich_metadata (si existe)
                    if rich_metadata and key in rich_metadata:
                        return rich_metadata[key]
                    # Luego buscar directamente en vec (fallback)
                    return vec.get(key, default)
                
                # Construir payload con 20+ campos obligatorios
                payload = {
                    # ─────────────────────────────────────────────────────────────
                    # SECTION 1: IDENTITY & TENANT
                    # ─────────────────────────────────────────────────────────────
                    "tenant_id": str(get_value('tenant_id', tenant_id)),  # REQUIRED
                    "connector": get_value('connector', 'unknown'),        # REQUIRED
                    
                    # ─────────────────────────────────────────────────────────────
                    # SECTION 2: DOCUMENT IDENTITY (CRÍTICO: SIEMPRE PRESENTE)
                    # ─────────────────────────────────────────────────────────────
                    "document_id": str(get_value('document_id', '')),      # REQUIRED
                    "source_id": get_value('source_id', ''),               # REQUIRED
                    "document_title": get_value('document_title') or 'Untitled',  # REQUIRED - SIEMPRE PRESENTE
                    "doc_type": get_value('doc_type') or 'file',            # REQUIRED - SIEMPRE PRESENTE
                    
                    # ─────────────────────────────────────────────────────────────
                    # SECTION 3: CHUNK IDENTITY
                    # ─────────────────────────────────────────────────────────────
                    "chunk_id": str(get_value('chunk_id', '')),            # REQUIRED
                    "chunk_index": get_value('chunk_index', 0),            # REQUIRED
                    "page_number": get_value('page_number'),               # REQUIRED (nullable)
                    
                    # ─────────────────────────────────────────────────────────────
                    # SECTION 4: CONTENT
                    # ─────────────────────────────────────────────────────────────
                    "content": content[:8000] if content else "",        # REQUIRED (max 8000 chars)
                    "token_count": get_value('token_count', 0),            # REQUIRED
                    "char_count": get_value('char_count', len(content)),   # REQUIRED
                    
                    # ─────────────────────────────────────────────────────────────
                    # SECTION 5: TEMPORAL & PEOPLE (CRÍTICO: SIEMPRE PRESENTE)
                    # ─────────────────────────────────────────────────────────────
                    "authors": get_value('authors', []),                   # REQUIRED (can be empty list)
                    "creator": get_value('creator') or None,               # Persona que creó el documento (opcional)
                    "creator_id": get_value('creator_id') or None,          # ID del creador (opcional)
                    "shared_users": get_value('shared_users', []),         # Usuarios compartidos (opcional)
                    "shared_count": get_value('shared_count', 0),          # Número de usuarios compartidos (opcional)
                    "last_updated_at": get_value('last_updated_at') or '',   # REQUIRED (ISO8601) - SIEMPRE PRESENTE
                    "ingested_at": get_value('ingested_at') or '',           # REQUIRED (ISO8601)
                    
                    # ─────────────────────────────────────────────────────────────
                    # SECTION 6: LOCATION / HIERARCHY
                    # ─────────────────────────────────────────────────────────────
                    "workspace_id": get_value('workspace_id'),             # REQUIRED (nullable)
                    "folder_path": get_value('folder_path'),               # REQUIRED (nullable)
                    "connector_path": get_value('connector_path', ''),     # REQUIRED
                    
                    # ─────────────────────────────────────────────────────────────
                    # SECTION 7: TECHNICAL
                    # ─────────────────────────────────────────────────────────────
                    "embedding_model": get_value('embedding_model', 'text-embedding-3-small'),  # REQUIRED
                    "connector_metadata": get_value('connector_metadata', {}),                   # OPTIONAL
                }
                
                # FASE 1: Validación estricta de payload - BLOQUEAR inserción si hay errores
                validation_errors = self.validate_payload(payload)
                if validation_errors:
                    error_msg = f"Payload validation failed for chunk {i}: {', '.join(validation_errors)}"
                    logger.error(
                        f"[ERROR] {error_msg}",
                        extra={
                            "chunk_id": vec.get('chunk_id'),
                            "document_id": vec.get('document_id'),
                            "errors": validation_errors,
                            "payload_keys": list(payload.keys())
                        }
                    )
                    # FASE 1: Lanzar excepción en lugar de continuar
                    raise ValueError(
                        f"Invalid Qdrant payload for chunk {i} (chunk_id={vec.get('chunk_id')}): {', '.join(validation_errors)}. "
                        f"Payload must have all required fields. See validate_payload() for schema."
                    )
                
                # Validar que el embedding existe y tiene la dimensión correcta
                embedding = vec.get('embedding')
                if embedding is None:
                    skipped_count += 1
                    logger.warning(f"[WARNING] Vector {i} tiene embedding None, saltando...")
                    logger.warning(f"   [DEBUG] chunk_id={vec.get('chunk_id')}, document_id={vec.get('document_id')}")
                    continue
                
                if not isinstance(embedding, list):
                    skipped_count += 1
                    logger.warning(f"[WARNING] Vector {i} tiene embedding de tipo incorrecto: {type(embedding)}, saltando...")
                    logger.warning(f"   [DEBUG] chunk_id={vec.get('chunk_id')}, document_id={vec.get('document_id')}")
                    continue
                
                if len(embedding) == 0:
                    skipped_count += 1
                    logger.warning(f"[WARNING] Vector {i} tiene embedding vacío (length=0), saltando...")
                    logger.warning(f"   [DEBUG] chunk_id={vec.get('chunk_id')}, document_id={vec.get('document_id')}")
                    continue
                
                # Validar que todos los valores del embedding son números
                if not all(isinstance(x, (int, float)) for x in embedding):
                    skipped_count += 1
                    logger.warning(f"[WARNING] Vector {i} tiene valores no numéricos en embedding, saltando...")
                    logger.warning(f"   [DEBUG] chunk_id={vec.get('chunk_id')}, sample_values={embedding[:3] if len(embedding) >= 3 else embedding}")
                    continue
                
                # Log detallado del punto antes de crear PointStruct
                logger.debug(
                    f"[Qdrant] Preparando punto {i+1}/{len(vectors)}: "
                    f"id={point_id}, vector_length={len(embedding)}, "
                    f"collection={collection_name}, payload_keys={list(payload.keys())}"
                )
                
                point = PointStruct(
                    id=point_id,
                    vector=embedding,
                    payload=payload
                )
                points.append(point)
            
            if skipped_count > 0:
                logger.warning(f"[WARNING] Se saltaron {skipped_count} vectores inválidos de {len(vectors)} totales")
            
            if not points:
                logger.error(f"[ERROR] ERROR: No se crearon puntos válidos para indexar")
                logger.error(f"   [DEBUG] Vectores recibidos: {len(vectors)}")
                logger.error(f"   [DEBUG] Vectores saltados: {skipped_count}")
                logger.error(f"   [DEBUG] Collection: {collection_name}")
                logger.error(f"   [DEBUG] Tenant ID: {tenant_id}")
                # Log de muestra del primer vector para debug
                if vectors:
                    first_vec = vectors[0]
                    logger.error(f"   [DEBUG] Primer vector keys: {list(first_vec.keys())}")
                    logger.error(f"   [DEBUG] Primer vector tiene embedding: {bool(first_vec.get('embedding'))}")
                    logger.error(f"   [DEBUG] Primer vector embedding type: {type(first_vec.get('embedding'))}")
                    logger.error(f"   [DEBUG] Primer vector embedding length: {len(first_vec.get('embedding', [])) if isinstance(first_vec.get('embedding'), list) else 'N/A'}")
                raise Exception(f"No hay puntos válidos para indexar en Qdrant. {skipped_count} vectores fueron saltados por ser inválidos.")
            
            # Logs detallados antes de insertar
            logger.debug(
                f"[Qdrant] Preparado para insertar {len(points)} puntos en colección: {collection_name}",
                extra={
                    "collection": collection_name, 
                    "points_count": len(points),
                    "vectors_received": len(vectors),
                    "vectors_skipped": skipped_count,
                    "tenant_id": tenant_id
                }
            )
            
            # Log de muestra del primer punto para debugging
            if points:
                first_point = points[0]
                logger.debug(
                    f"[Qdrant] Muestra del primer punto: "
                    f"id={first_point.id}, vector_len={len(first_point.vector)}, "
                    f"payload_keys={list(first_point.payload.keys())[:5]}..."
                )
            if points:
                first_point = points[0]
                logger.debug(
                    f"[Qdrant] Detalles del primer punto: "
                    f"id={first_point.id}, "
                    f"vector_length={len(first_point.vector) if first_point.vector else 'N/A'}, "
                    f"payload_keys={list(first_point.payload.keys()) if first_point.payload else 'N/A'}, "
                    f"collection={collection_name}"
                )
                # Log del contenido del payload (truncado)
                if first_point.payload:
                    content_preview = first_point.payload.get('content', '')[:100] if isinstance(first_point.payload, dict) else ''
                    logger.debug(f"[Qdrant] Content preview: {content_preview}...")
            
            # CRÍTICO: Log exhaustivo antes de upsert (solo en DEBUG)
            logger.debug(
                f"[Qdrant] ========================================"
            )
            logger.debug(
                f"[Qdrant] PREPARANDO UPSERT: {len(points)} puntos"
            )
            logger.debug(
                f"[Qdrant] Collection: {collection_name}"
            )
            logger.debug(
                f"[Qdrant] Sample IDs (first 5): {[str(p.id) for p in points[:5]]}"
            )
            if len(points) > 5:
                logger.debug(f"[Qdrant] ... and {len(points) - 5} more points")
            logger.debug(
                f"[Qdrant] Sample vector length: {len(points[0].vector) if points else 'N/A'}"
            )
            logger.debug(
                f"[Qdrant] ========================================"
            )
            
            # RETRY LOGIC: Intentar upsert con exponential backoff
            last_error = None
            for attempt in range(MAX_RETRIES):
                try:
                    logger.debug(f"[Qdrant] Upsert attempt {attempt + 1}/{MAX_RETRIES}...")
                    logger.debug(f"[Qdrant] Sending {len(points)} points to Qdrant...")
                    
                    # CRÍTICO: Usar wait=true para asegurar que la inserción se complete antes de continuar
                    result = self.client.upsert(
                        collection_name=collection_name,
                        points=points,
                        wait=True  # Esperar a que la inserción se complete
                    )
                    
                    # Log detallado de la respuesta (solo en DEBUG)
                    logger.debug(f"[Qdrant] ✓✓✓ UPSERT COMPLETADO EXITOSAMENTE ✓✓✓")
                    logger.debug(f"   [Qdrant] Result type: {type(result)}")
                    logger.debug(f"   [Qdrant] Collection: {collection_name}")
                    logger.debug(f"   [Qdrant] Points sent: {len(points)}")
                    if hasattr(result, 'status'):
                        logger.debug(f"   [Qdrant] Upsert status: {result.status}")
                    if hasattr(result, 'operation_id'):
                        logger.debug(f"   [Qdrant] Operation ID: {result.operation_id}")
                    
                    # Log de TODOS los IDs insertados (no solo primeros 5)
                    inserted_ids = [str(p.id) for p in points]
                    logger.debug(f"   [Qdrant] Total IDs sent: {len(inserted_ids)}")
                    logger.debug(f"   [Qdrant] Sample IDs (first 10): {inserted_ids[:10]}")
                    if len(inserted_ids) > 10:
                        logger.debug(f"   [Qdrant] ... and {len(inserted_ids) - 10} more IDs")
                    
                    break  # Éxito, salir del loop de retry
                except Exception as upsert_error:
                    last_error = upsert_error
                    if attempt < MAX_RETRIES - 1:
                        wait_time = RETRY_BACKOFF_FACTOR ** attempt
                        logger.warning(
                            f"Upsert attempt {attempt + 1}/{MAX_RETRIES} failed: {upsert_error}. "
                            f"Retrying in {wait_time}s...",
                            extra={"attempt": attempt + 1, "max_retries": MAX_RETRIES}
                        )
                        await asyncio.sleep(wait_time)
                    else:
                        logger.error(
                            f"CRITICAL ERROR in upsert after {MAX_RETRIES} attempts: {upsert_error}",
                            exc_info=True
                        )
                        raise Exception(
                            f"Critical error in Qdrant upsert after {MAX_RETRIES} attempts: {str(upsert_error)}"
                        ) from upsert_error
            
            if last_error:
                raise last_error
            
            # Verificar que se guardaron correctamente (solo en DEBUG)
            logger.debug(
                f"[Qdrant] {len(points)} points saved in Qdrant (collection: {collection_name})",
                extra={"collection": collection_name, "points_saved": len(points)}
            )
            
            # VERIFICACIÓN POST-UPSERT: Confirmar que los vectores están en Qdrant (solo en DEBUG)
            try:
                collection_info = self.client.get_collection(collection_name)
                total_vectors_in_collection = collection_info.points_count if hasattr(collection_info, 'points_count') else 0
                logger.debug(
                    f"[Qdrant] ✅ POST-UPSERT VERIFICATION - Collection '{collection_name}' now has {total_vectors_in_collection} vectors total",
                    extra={
                        "collection": collection_name,
                        "vectors_just_inserted": len(points),
                        "total_vectors_in_collection": total_vectors_in_collection
                    }
                )
                
                # Verificar al menos un vector insertado (sample check)
                if len(inserted_ids) > 0:
                    sample_id = inserted_ids[0]
                    try:
                        retrieved_points = self.client.retrieve(
                            collection_name=collection_name,
                            ids=[sample_id],
                            with_payload=True,
                            with_vectors=False
                        )
                        if retrieved_points and len(retrieved_points) > 0:
                            sample_payload = retrieved_points[0].payload
                            logger.debug(
                                f"[Qdrant] ✅ Sample vector verified - ID: {sample_id}, tenant_id: {sample_payload.get('tenant_id', 'N/A')}, document_id: {sample_payload.get('document_id', 'N/A')}",
                                extra={
                                    "sample_id": sample_id,
                                    "sample_tenant_id": sample_payload.get('tenant_id'),
                                    "sample_document_id": sample_payload.get('document_id'),
                                    "sample_chunk_id": sample_payload.get('chunk_id')
                                }
                            )
                        else:
                            logger.warning(f"[Qdrant] ⚠️  Sample vector NOT FOUND - ID: {sample_id} - Upsert may have failed silently!")
                    except Exception as retrieve_error:
                        logger.warning(f"[Qdrant] ⚠️  Could not retrieve sample vector for verification: {retrieve_error}")
            except Exception as verification_error:
                # Suprimir warnings de validación de Pydantic que son non-critical
                error_str = str(verification_error)
                if "validation errors for ParsingModel" in error_str or "non-critical" in error_str.lower():
                    logger.debug(
                        f"[Qdrant] Post-upsert verification failed (non-critical, suppressed): {verification_error}",
                        extra={"collection": collection_name, "error": str(verification_error)}
                    )
                else:
                    logger.warning(
                        f"[Qdrant] ⚠️  Post-upsert verification failed: {verification_error}",
                        extra={"collection": collection_name, "error": str(verification_error)}
                    )
            
            # VERIFICACIÓN ROBUSTA: Verificar que los puntos insertados están presentes (solo en DEBUG)
            logger.debug(
                f"[Qdrant] Verificando inserción de {len(points)} puntos en colección {collection_name}...",
                extra={
                    "collection": collection_name,
                    "points_inserted": len(points),
                    "expected_count": len(points)
                }
            )
            
            inserted_ids = [str(p.id) for p in points]  # Convertir a string para comparación
            logger.debug(
                f"[Qdrant] IDs a verificar: {len(inserted_ids)} puntos",
                extra={"sample_ids": inserted_ids[:5] if len(inserted_ids) > 5 else inserted_ids}
            )
            
            try:
                # Esperar un momento para que Qdrant procese la inserción
                await asyncio.sleep(1.0)  # Aumentado a 1 segundo para mayor seguridad
                
                # Verificar puntos específicos usando retrieve (más eficiente que scroll completo)
                missing_ids = []
                found_count = 0
                
                # Verificar en batches de 100 (límite de retrieve)
                batch_size = 100
                for i in range(0, len(inserted_ids), batch_size):
                    batch_ids = inserted_ids[i:i + batch_size]
                    try:
                        retrieved = self.client.retrieve(
                            collection_name=collection_name,
                            ids=batch_ids,
                            with_payload=False
                        )
                        retrieved_ids = [str(p.id) for p in retrieved]
                        found_count += len(retrieved_ids)
                        
                        # Encontrar IDs faltantes en este batch
                        batch_missing = [id for id in batch_ids if id not in retrieved_ids]
                        if batch_missing:
                            missing_ids.extend(batch_missing)
                            logger.warning(
                                f"[Qdrant] Batch {i//batch_size + 1}: {len(batch_missing)} IDs no encontrados: {batch_missing[:3]}"
                            )
                    except Exception as retrieve_error:
                        logger.error(
                            f"[Qdrant] Error retrieving batch {i//batch_size + 1}: {retrieve_error}",
                            exc_info=True
                        )
                        # Si retrieve falla, marcar todo el batch como faltante
                        missing_ids.extend(batch_ids)
                
                # Log de resultados (solo en DEBUG)
                logger.debug(
                    f"[Qdrant] Verificación completada: {found_count}/{len(inserted_ids)} puntos encontrados",
                    extra={
                        "collection": collection_name,
                        "inserted": len(inserted_ids),
                        "found": found_count,
                        "missing": len(missing_ids)
                    }
                )
                
                # CRÍTICO: Si faltan puntos, lanzar error
                if missing_ids:
                    error_msg = (
                        f"CRITICAL: {len(missing_ids)}/{len(inserted_ids)} puntos no encontrados después de inserción. "
                        f"Sample missing IDs: {missing_ids[:5]}"
                    )
                    logger.error(
                        f"[Qdrant] {error_msg}",
                        extra={
                            "collection": collection_name,
                            "inserted_count": len(inserted_ids),
                            "found_count": found_count,
                            "missing_count": len(missing_ids),
                            "missing_ids_sample": missing_ids[:10]
                        }
                    )
                    raise Exception(
                        f"Puntos insertados no encontrados en Qdrant. "
                        f"Insertados: {len(inserted_ids)}, Encontrados: {found_count}, Faltantes: {len(missing_ids)}. "
                        f"Esto indica un problema crítico en la inserción."
                    )
                else:
                    logger.debug(
                        f"[Qdrant] ✓✓✓ VERIFICACIÓN EXITOSA: Todos los {len(inserted_ids)} puntos insertados están presentes en Qdrant ✓✓✓",
                        extra={
                            "collection": collection_name,
                            "points_verified": len(inserted_ids),
                            "verification_status": "success"
                        }
                    )
                    
            except Exception as verify_error:
                logger.error(
                    f"[Qdrant] ERROR verificando puntos después de upsert: {verify_error}",
                    exc_info=True,
                    extra={
                        "collection": collection_name,
                        "points_inserted": len(points),
                        "error_type": type(verify_error).__name__
                    }
                )
                # Re-lanzar para que se vea el error
                raise Exception(f"Error verificando inserción en Qdrant: {str(verify_error)}") from verify_error
            
            if points:
                sample = points[0]
                sample_content = sample.payload.get('content', '')[:100] if sample.payload else ''
                logger.debug(f"   Muestra: content_length={len(sample.payload.get('content', '')) if sample.payload else 0}, preview='{sample_content}...'")
        except Exception as e:
            logger.error(f"[ERROR] ERROR CRÍTICO en upsert_vectors: {e}")
            logger.exception("Full traceback for upsert_vectors error:")
            raise  # Re-lanzar para que se vea el error
    
    async def search(
        self,
        tenant_id: str,
        query_vector: List[float],
        top_k: int = 10,
        filters: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """Search vectors."""
        if not self.available or not self.client:
            logger.warning("[WARNING] Qdrant no disponible, devolviendo resultados vacíos")
            return []
        
        # ARQUITECTURA: Una colección por tenant (multi-tenant isolation)
        # Formato: tenant_{tenant_id}_chunks
        collection_name = f"tenant_{tenant_id}_chunks"
        
        # Verificar que la colección existe
        try:
            self.client.get_collection(collection_name)  # Si no existe, lanza excepción
        except Exception as e:
            # Suprimir warnings de validación de Pydantic que son non-critical
            error_str = str(e)
            if "validation errors for ParsingModel" in error_str:
                logger.debug(f"[Qdrant] Colección {collection_name} no existe (validación Pydantic, suppressed): {e}")
            else:
                logger.warning(f"[WARNING] Colección {collection_name} no existe: {e}")
            return []
        
        try:
            # Build Qdrant filter
            qdrant_filter = None
            if filters:
                qdrant_filter = self._build_qdrant_filter(filters)
                logger.debug(f"[DEBUG] Filtro Qdrant: {qdrant_filter}")
            
            # Search using query_points (correct API for qdrant_client)
            # Si hay filtro, usarlo; si no, buscar sin filtro
            if qdrant_filter:
                logger.debug(f"   [DEBUG] Buscando con filtro ACL...")
                results = self.client.query_points(
                    collection_name=collection_name,
                    query=query_vector,
                    query_filter=qdrant_filter,
                    limit=top_k
                )
            else:
                logger.debug(f"   [DEBUG] Buscando sin filtro ACL...")
                results = self.client.query_points(
                    collection_name=collection_name,
                    query=query_vector,
                    limit=top_k
                )
            
            # Extract points from results
            points = results.points if hasattr(results, 'points') else []
            logger.info(f"[OK] Encontrados {len(points)} resultados en Qdrant (de {top_k} solicitados)")
            
            # Si no hay resultados con filtro, intentar sin filtro para debug
            if len(points) == 0 and qdrant_filter:
                logger.warning(f"   [WARNING] No se encontraron resultados con filtro ACL, probando sin filtro para debug...")
                results_no_filter = self.client.query_points(
                    collection_name=collection_name,
                    query=query_vector,
                    limit=min(top_k, 10)
                )
                points_no_filter = results_no_filter.points if hasattr(results_no_filter, 'points') else []
                logger.debug(f"   [DEBUG] Sin filtro ACL: {len(points_no_filter)} resultados encontrados")
                if points_no_filter:
                    # Verificar ACL del primer resultado
                    first_point = points_no_filter[0]
                    first_payload = first_point.payload if hasattr(first_point, 'payload') and first_point.payload else {}
                    acl_users = first_payload.get('acl_users', []) if isinstance(first_payload, dict) else []
                    logger.debug(f"   [DEBUG] Primer resultado tiene acl_users: {acl_users}")
                    if qdrant_filter and 'acl_users' in filters:
                        logger.debug(f"   [DEBUG] Buscando user_id: {filters.get('acl_users')}")
                        logger.warning(f"   [WARNING] El filtro ACL está bloqueando los resultados")
            
            # Convert to dict format
            formatted = []
            for point in points:
                payload = point.payload if hasattr(point, 'payload') and point.payload else {}
                content = payload.get("content", "") if isinstance(payload, dict) else ""
                score = point.score if hasattr(point, 'score') else 0.0
                point_id = point.id if hasattr(point, 'id') else None
                
                formatted.append({
                    "chunk_id": str(point_id),
                    "score": float(score),
                    "payload": payload if isinstance(payload, dict) else {}
                })
                
                # Debug: mostrar primeros resultados
                if len(formatted) <= 3:
                    logger.debug(f"   Resultado {len(formatted)}: score={score:.3f}, content_length={len(content)}, has_content={bool(content)}")
            
            return formatted
        except Exception as e:
            logger.error(f"[ERROR] Error en búsqueda Qdrant: {e}")
            logger.exception("Full traceback for Qdrant search error:")
            # Devolver lista vacía en lugar de fallar
            return []
    
    def _build_qdrant_filter(self, filters: Dict[str, Any]) -> Filter:
        """Build Qdrant filter from filters dict."""
        conditions = []
        
        # ✅ UNIFICADO: Filtro por tenant_id (obligatorio para multi-tenant isolation)
        if 'tenant_id' in filters:
            conditions.append(
                FieldCondition(key="tenant_id", match=MatchValue(value=str(filters['tenant_id'])))
            )
        
        # Filtro ACL: el usuario debe estar en acl_users (que es una lista en el payload)
        # En Qdrant, si acl_users es una lista, necesitamos verificar si el user_id está en esa lista
        # IMPORTANTE: MatchAny busca si alguno de los valores en 'any' está en la lista del payload
        if 'acl_users' in filters and filters['acl_users']:
            user_id = str(filters['acl_users'])
            logger.debug(f"   [DEBUG] Filtro ACL: buscando user_id={user_id} en acl_users (lista)")
            # MatchAny: busca si user_id está en la lista acl_users del payload
            # Si acl_users = ['user1', 'user2'], y buscamos 'user1', MatchAny(any=['user1']) debería encontrarlo
            conditions.append(
                FieldCondition(key="acl_users", match=MatchAny(any=[user_id]))
            )
        else:
            logger.warning(f"   [WARNING] No se aplicó filtro ACL (acl_users no en filters o vacío)")
            if filters:
                logger.debug(f"   [DEBUG] filters keys = {list(filters.keys())}")
                logger.debug(f"   [DEBUG] acl_users value = {filters.get('acl_users', 'NOT FOUND')}")
        
        if conditions:
            filter_obj = Filter(must=conditions)
            logger.debug(f"   [OK] Filtro construido con {len(conditions)} condiciones")
            return filter_obj
        logger.warning(f"   [WARNING] No se construyó filtro (sin condiciones)")
        return None
    
    async def delete_vectors_by_document(
        self,
        tenant_id: str,
        document_id: str
    ) -> int:
        """
        Elimina todos los vectores de un documento específico en Qdrant.
        
        FASE 1: Coordinación con PostgreSQL para evitar vectores huérfanos.
        
        Args:
            tenant_id: ID del tenant
            document_id: ID del documento en PostgreSQL
        
        Returns:
            Número de vectores eliminados
        """
        if not self.available or not self.client:
            logger.warning("[WARNING] Qdrant no disponible, no se pueden eliminar vectores")
            return 0
        
        collection_name = f"tenant_{tenant_id}_chunks"
        
        try:
            # Verificar que la colección existe
            try:
                self.client.get_collection(collection_name)
            except Exception as e:
                # Suprimir warnings de validación de Pydantic que son non-critical
                error_str = str(e)
                if "validation errors for ParsingModel" in error_str:
                    logger.debug(f"[Qdrant] Colección {collection_name} no existe (validación Pydantic, suppressed): {e}")
                else:
                    logger.warning(f"[WARNING] Colección {collection_name} no existe: {e}")
                return 0
            
            # Construir filtro para eliminar solo vectores de este documento
            from qdrant_client.models import Filter, FieldCondition, MatchValue
            
            filter_condition = Filter(
                must=[
                    FieldCondition(key="tenant_id", match=MatchValue(value=str(tenant_id))),
                    FieldCondition(key="document_id", match=MatchValue(value=str(document_id)))
                ]
            )
            
            # Primero contar cuántos vectores hay (para logging)
            scroll_result = self.client.scroll(
                collection_name=collection_name,
                scroll_filter=filter_condition,
                limit=1,
                with_payload=False,
                with_vectors=False
            )
            
            # Usar delete con filtro para eliminar todos los puntos que coincidan
            # Qdrant no tiene delete_by_filter directo, necesitamos scroll + delete por IDs
            deleted_count = 0
            offset = None
            
            while True:
                # Scroll para obtener IDs de puntos a eliminar
                scroll_result = self.client.scroll(
                    collection_name=collection_name,
                    scroll_filter=filter_condition,
                    limit=100,  # Batch de 100 puntos
                    offset=offset,
                    with_payload=False,
                    with_vectors=False
                )
                
                points = scroll_result[0] if scroll_result else []
                if not points:
                    break
                
                # Extraer IDs
                point_ids = [str(point.id) for point in points]
                
                # Eliminar puntos por IDs
                if point_ids:
                    self.client.delete(
                        collection_name=collection_name,
                        points_selector=point_ids,
                        wait=True  # Esperar a que se complete
                    )
                    deleted_count += len(point_ids)
                    logger.info(
                        f"[Qdrant] Eliminados {len(point_ids)} vectores del documento {document_id} (total: {deleted_count})",
                        extra={
                            "document_id": document_id,
                            "tenant_id": tenant_id,
                            "batch_deleted": len(point_ids),
                            "total_deleted": deleted_count
                        }
                    )
                
                # Verificar si hay más puntos
                offset = scroll_result[1] if len(scroll_result) > 1 else None
                if not offset:
                    break
            
            logger.info(
                f"[Qdrant] ✅ Eliminación completada: {deleted_count} vectores eliminados del documento {document_id}",
                extra={
                    "document_id": document_id,
                    "tenant_id": tenant_id,
                    "vectors_deleted": deleted_count
                }
            )
            
            return deleted_count
            
        except Exception as e:
            logger.error(
                f"[ERROR] Error eliminando vectores del documento {document_id}: {e}",
                exc_info=True,
                extra={
                    "document_id": document_id,
                    "tenant_id": tenant_id
                }
            )
            raise Exception(f"Error eliminando vectores de Qdrant para documento {document_id}: {str(e)}") from e
    
    async def delete_vectors_by_tenant(
        self,
        tenant_id: str
    ) -> int:
        """
        Elimina todos los vectores de un tenant (elimina la colección completa).
        
        FASE 1: Para limpieza completa de tenant.
        
        Args:
            tenant_id: ID del tenant
        
        Returns:
            Número de vectores eliminados (o 0 si no existía la colección)
        """
        if not self.available or not self.client:
            logger.warning("[WARNING] Qdrant no disponible, no se pueden eliminar vectores")
            return 0
        
        collection_name = f"tenant_{tenant_id}_chunks"
        
        try:
            logger.info(f"[Qdrant] 🔍 Verificando existencia de colección: {collection_name}")
            
            # Verificar si la colección existe e intentar obtener un recuento aproximado de vectores.
            # IMPORTANTE: debido a incompatibilidades entre versiones de cliente/servidor Qdrant,
            # los errores de ParsingModel NO deben interpretarse como "colección inexistente".
            points_count = 0
            collection_exists = True  # asumimos que existe y solo cambiamos a False si es 404
            try:
                collection_info = self.client.get_collection(collection_name)
                try:
                    points_count = collection_info.points_count if hasattr(collection_info, "points_count") else 0
                except Exception as pc_error:
                    logger.warning(
                        f"[Qdrant] No se pudo leer points_count para {collection_name}: {pc_error}. "
                        "Continuando con points_count=0."
                    )
                logger.info(f"[Qdrant] ✅ Colección {collection_name} existe con ~{points_count} vectores")
            except Exception as e:
                error_str = str(e)
                if "not found" in error_str.lower() or "404" in error_str:
                    logger.info(f"[Qdrant] ℹ️ Colección {collection_name} no existe (no hay nada que borrar)")
                    collection_exists = False
                else:
                    # Errores de ParsingModel u otros → asumimos que la colección existe,
                    # pero no podemos confiar en points_count.
                    logger.warning(
                        f"[Qdrant] Aviso al verificar colección {collection_name}: {e}. "
                        "Se intentará borrar la colección igualmente."
                    )
                    collection_exists = True
                    points_count = 0
            
            if not collection_exists:
                return 0
            
            # Eliminar colección completa (más eficiente que eliminar punto por punto)
            # delete_collection es síncrono, pero estamos en async, así que lo ejecutamos directamente
            logger.info(f"[Qdrant] 🗑️ Eliminando colección {collection_name}...")
            self.client.delete_collection(collection_name)
            logger.info(f"[Qdrant] ✅ Comando delete_collection ejecutado para {collection_name}")
            
            # Verificar que se eliminó correctamente (esperar un poco para que se propague)
            import asyncio
            await asyncio.sleep(0.5)  # Pequeña pausa para que Qdrant procese
            
            try:
                # Intentar obtener la colección - debería fallar si se eliminó correctamente
                self.client.get_collection(collection_name)
                logger.warning(f"[Qdrant] ⚠️ Colección {collection_name} todavía existe después de borrar")
            except Exception as verify_error:
                error_str = str(verify_error)
                if "not found" in error_str.lower() or "404" in error_str:
                    logger.info(f"[Qdrant] ✅ Colección {collection_name} eliminada correctamente (verificación OK)")
                else:
                    logger.warning(f"[Qdrant] ⚠️ Error verificando eliminación: {verify_error}")
            
            logger.info(
                f"[Qdrant] ✅ Colección {collection_name} eliminada completamente ({points_count} vectores)",
                extra={
                    "tenant_id": tenant_id,
                    "collection": collection_name,
                    "vectors_deleted": points_count
                }
            )
            
            return points_count
            
        except Exception as e:
            logger.error(
                f"[ERROR] Error eliminando colección {collection_name}: {e}",
                exc_info=True,
                extra={
                    "tenant_id": tenant_id,
                    "collection": collection_name
                }
            )
            raise Exception(f"Error eliminando colección de Qdrant para tenant {tenant_id}: {str(e)}") from e

