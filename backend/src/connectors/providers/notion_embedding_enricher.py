"""
Notion Embedding Enricher - Enriquece embeddings con metadata rica.

Este módulo prepara la metadata que se guardará en Qdrant con información
valiosa extraída de Notion:
- Autores y editores (nombres, emails)
- Tipos de documentos
- Propiedades
- Jerarquía
- Timestamps
"""
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


class NotionEmbeddingEnricher:
    """
    Enriquece metadata de embeddings con información rica de Notion.
    """
    
    @staticmethod
    def enrich_metadata_for_qdrant(
        enriched_metadata: Dict[str, Any],
        raw_content: Dict[str, Any],
        document_id: str,
        chunk_index: int,
        chunk_content: str,
        tenant_id: str,
        connector_id: str
    ) -> Dict[str, Any]:
        """
        Preparar metadata completa para Qdrant según el schema definido.
        
        Args:
            enriched_metadata: Metadata enriquecida del documento
            raw_content: Contenido crudo extraído
            document_id: ID del documento en PostgreSQL
            chunk_index: Índice del chunk
            chunk_content: Contenido del chunk
            tenant_id: ID del tenant
            connector_id: ID del connector
            
        Returns:
            Dict con metadata completa para Qdrant
        """
        # Extraer información de usuarios
        created_by_user = enriched_metadata.get('created_by_user', {})
        last_edited_by_user = enriched_metadata.get('last_edited_by_user', {})
        
        # Construir lista de autores
        authors = []
        if created_by_user and created_by_user.get('id'):
            authors.append(created_by_user['id'])
        if last_edited_by_user and last_edited_by_user.get('id'):
            if last_edited_by_user['id'] not in authors:
                authors.append(last_edited_by_user['id'])
        
        # Extraer información de timestamps
        timestamps = enriched_metadata.get('timestamps', {})
        last_edited_at = timestamps.get('last_edited_at_iso') or timestamps.get('last_edited_at')
        
        # Extraer tipo de documento
        doc_type = enriched_metadata.get('document_type', 'page')
        
        # Extraer jerarquía
        hierarchy = enriched_metadata.get('hierarchy', {})
        parent_type = hierarchy.get('parent_type')
        is_database_page = hierarchy.get('is_database_page', False)
        
        # Construir metadata completa según schema de Qdrant
        qdrant_metadata = {
            # ─────────────────────────────────────────────────────────────
            # SECTION 1: IDENTITY & TENANT
            # ─────────────────────────────────────────────────────────────
            "tenant_id": str(tenant_id),
            "connector": "notion",
            
            # ─────────────────────────────────────────────────────────────
            # SECTION 2: DOCUMENT IDENTITY
            # ─────────────────────────────────────────────────────────────
            "document_id": str(document_id),
            "source_id": raw_content.get('page_id', ''),
            "document_title": raw_content.get('title', 'Untitled'),
            "doc_type": doc_type,
            
            # ─────────────────────────────────────────────────────────────
            # SECTION 3: CHUNK IDENTITY
            # ─────────────────────────────────────────────────────────────
            "chunk_id": f"{document_id}_chunk_{chunk_index}",
            "chunk_index": chunk_index,
            "page_number": None,  # Notion no tiene páginas numeradas
            
            # ─────────────────────────────────────────────────────────────
            # SECTION 4: CONTENT
            # ─────────────────────────────────────────────────────────────
            "content": chunk_content,
            "token_count": NotionEmbeddingEnricher._count_tokens(chunk_content),
            "char_count": len(chunk_content),
            
            # ─────────────────────────────────────────────────────────────
            # SECTION 5: TEMPORAL
            # ─────────────────────────────────────────────────────────────
            "authors": authors,
            "last_updated_at": last_edited_at or datetime.now(timezone.utc).isoformat(),
            "ingested_at": datetime.now(timezone.utc).isoformat(),
            
            # ─────────────────────────────────────────────────────────────
            # SECTION 6: LOCATION / HIERARCHY
            # ─────────────────────────────────────────────────────────────
            "workspace_id": None,  # Notion no expone workspace_id fácilmente
            "folder_path": NotionEmbeddingEnricher._build_folder_path(enriched_metadata),
            "connector_path": NotionEmbeddingEnricher._build_connector_path(
                raw_content.get('title', 'Untitled'),
                hierarchy
            ),
            
            # ─────────────────────────────────────────────────────────────
            # SECTION 7: TECHNICAL
            # ─────────────────────────────────────────────────────────────
            "embedding_model": "text-embedding-3-small",
            
            # ─────────────────────────────────────────────────────────────
            # SECTION 8: NOTION-SPECIFIC METADATA
            # ─────────────────────────────────────────────────────────────
            "connector_metadata": {
                # Usuarios
                "created_by": {
                    "id": created_by_user.get('id'),
                    "name": created_by_user.get('name'),
                    "email": created_by_user.get('email'),
                    "type": created_by_user.get('type')
                } if created_by_user else None,
                "last_edited_by": {
                    "id": last_edited_by_user.get('id'),
                    "name": last_edited_by_user.get('name'),
                    "email": last_edited_by_user.get('email'),
                    "type": last_edited_by_user.get('type')
                } if last_edited_by_user else None,
                
                # Tipo y jerarquía
                "document_type": doc_type,
                "is_database_page": is_database_page,
                "parent_type": parent_type,
                "parent_id": hierarchy.get('parent_id'),
                
                # Propiedades enriquecidas
                "properties": enriched_metadata.get('properties_enriched', {}),
                
                # Visuales
                "icon": enriched_metadata.get('visuals', {}).get('icon'),
                "cover": enriched_metadata.get('visuals', {}).get('cover'),
                
                # Estado
                "archived": enriched_metadata.get('status', {}).get('archived', False),
                
                # URL
                "url": raw_content.get('url', ''),
                "public_url": enriched_metadata.get('public_url'),
                
                # Timestamps
                "created_at": timestamps.get('created_at'),
                "last_edited_at": timestamps.get('last_edited_at')
            }
        }
        
        return qdrant_metadata
    
    @staticmethod
    def _build_folder_path(enriched_metadata: Dict[str, Any]) -> Optional[str]:
        """
        Construir ruta de carpeta basada en jerarquía.
        
        Por ahora retorna None ya que Notion no expone fácilmente
        la jerarquía completa de carpetas. Esto se puede mejorar
        en el futuro rastreando parents recursivamente.
        """
        # TODO: Implementar rastreo de jerarquía completa
        return None
    
    @staticmethod
    def _build_connector_path(
        title: str,
        hierarchy: Dict[str, Any]
    ) -> str:
        """
        Construir ruta legible del documento.
        
        Ejemplo: "Workspace / Projects / SERGI"
        """
        parent_type = hierarchy.get('parent_type')
        
        if parent_type == 'database_id':
            return f"Database / {title}"
        elif parent_type == 'page_id':
            return f"Page / {title}"
        else:
            return title
    
    @staticmethod
    def _count_tokens(text: str) -> int:
        """
        Contar tokens usando tiktoken.
        
        Args:
            text: Texto a contar
            
        Returns:
            Número de tokens
        """
        try:
            import tiktoken
            encoding = tiktoken.get_encoding("cl100k_base")
            return len(encoding.encode(text))
        except Exception as e:
            logger.warning(f"[EMBEDDING ENRICHER] Error contando tokens: {e}")
            # Fallback: estimar ~4 caracteres por token
            return len(text) // 4

