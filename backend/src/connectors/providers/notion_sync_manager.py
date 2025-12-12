"""
Notion Sync Manager - Gestión inteligente de sincronización.

Este módulo gestiona la sincronización de Notion de forma inteligente:
- Detecta cambios usando hash + last_edited_time
- Solo procesa documentos modificados en modo incremental
- Evita re-scrapear documentos sin cambios
- Mantiene estado de sincronización
"""
from typing import Dict, Any, Optional, List
from datetime import datetime, timezone
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


class NotionSyncManager:
    """
    Gestor de sincronización inteligente para Notion.
    """
    
    def __init__(self, db, tenant_id, connector_id):
        self.db = db
        self.tenant_id = tenant_id
        self.connector_id = connector_id
    
    async def should_process_document(
        self,
        page_id: str,
        content_hash: str,
        last_edited_time: str,
        sync_type: str,
        existing_doc: Optional[Any] = None
    ) -> Dict[str, Any]:
        """
        Determinar si un documento debe ser procesado.
        
        Args:
            page_id: ID de la página en Notion
            content_hash: Hash del contenido actual
            last_edited_time: Timestamp de última edición en Notion
            sync_type: 'full' o 'incremental'
            existing_doc: Documento existente en DB (si existe)
            
        Returns:
            Dict con:
            - should_process: bool
            - reason: str (razón de la decisión)
            - existing_hash: str (hash anterior si existe)
            - existing_last_edited: str (timestamp anterior si existe)
        """
        # Modo FULL: siempre procesar
        if sync_type == 'full':
            # Acceder a document_metadata (no metadata) y manejar None
            existing_metadata = existing_doc.document_metadata if existing_doc and existing_doc.document_metadata else {}
            if not isinstance(existing_metadata, dict):
                existing_metadata = {}
            return {
                'should_process': True,
                'reason': 'full_sync_mode',
                'existing_hash': existing_doc.content_hash if existing_doc else None,
                'existing_last_edited': existing_metadata.get('last_edited_time') if existing_metadata else None
            }
        
        # Modo INCREMENTAL: solo procesar si cambió
        if not existing_doc:
            # Documento nuevo: procesar
            return {
                'should_process': True,
                'reason': 'new_document',
                'existing_hash': None,
                'existing_last_edited': None
            }
        
        # Comparar hash de contenido
        existing_hash = existing_doc.content_hash or ''
        if existing_hash != content_hash:
            logger.info(
                f"[SYNC MANAGER] Documento {page_id[:8]}... cambió (hash diferente)",
                extra={
                    "page_id": page_id,
                    "existing_hash": existing_hash[:16] if existing_hash else "none",
                    "new_hash": content_hash[:16],
                    "reason": "content_hash_changed"
                }
            )
            # Acceder a document_metadata (no metadata) y manejar None
            existing_metadata = existing_doc.document_metadata if existing_doc and existing_doc.document_metadata else {}
            if not isinstance(existing_metadata, dict):
                existing_metadata = {}
            return {
                'should_process': True,
                'reason': 'content_hash_changed',
                'existing_hash': existing_hash,
                'existing_last_edited': existing_metadata.get('last_edited_time') if existing_metadata else None
            }
        
        # Comparar last_edited_time (por si el hash no cambió pero sí la fecha)
        # Acceder a document_metadata (no metadata) y manejar None
        existing_metadata = existing_doc.document_metadata if existing_doc and existing_doc.document_metadata else {}
        if not isinstance(existing_metadata, dict):
            existing_metadata = {}
        existing_last_edited = existing_metadata.get('last_edited_time')
        
        if existing_last_edited and last_edited_time:
            try:
                # Parsear timestamps
                existing_dt = self._parse_notion_timestamp(existing_last_edited)
                new_dt = self._parse_notion_timestamp(last_edited_time)
                
                if new_dt > existing_dt:
                    logger.info(
                        f"[SYNC MANAGER] Documento {page_id[:8]}... actualizado (last_edited_time más reciente)",
                        extra={
                            "page_id": page_id,
                            "existing_last_edited": existing_last_edited,
                            "new_last_edited": last_edited_time,
                            "reason": "last_edited_time_updated"
                        }
                    )
                    return {
                        'should_process': True,
                        'reason': 'last_edited_time_updated',
                        'existing_hash': existing_hash,
                        'existing_last_edited': existing_last_edited
                    }
            except Exception as e:
                logger.warning(
                    f"[SYNC MANAGER] Error comparando timestamps para {page_id[:8]}...: {e}",
                    extra={"page_id": page_id, "error": str(e)}
                )
        
        # No hay cambios: saltar
        logger.info(
            f"[SYNC MANAGER] Documento {page_id[:8]}... sin cambios - SALTADO",
            extra={
                "page_id": page_id,
                "existing_hash": existing_hash[:16] if existing_hash else "none",
                "new_hash": content_hash[:16],
                "reason": "no_changes"
            }
        )
        return {
            'should_process': False,
            'reason': 'no_changes',
            'existing_hash': existing_hash,
            'existing_last_edited': existing_last_edited
        }
    
    def _parse_notion_timestamp(self, timestamp: str) -> datetime:
        """Parsear timestamp de Notion a datetime."""
        try:
            # Notion timestamps están en formato ISO8601
            if timestamp.endswith('Z'):
                timestamp = timestamp[:-1] + '+00:00'
            return datetime.fromisoformat(timestamp)
        except Exception:
            # Fallback: intentar parsear como datetime estándar
            return datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
    
    async def get_documents_to_sync(
        self,
        all_page_ids: List[str],
        sync_type: str
    ) -> Dict[str, List[str]]:
        """
        Obtener lista de documentos que necesitan sincronización.
        
        Args:
            all_page_ids: Lista de todos los page_ids encontrados
            sync_type: 'full' o 'incremental'
            
        Returns:
            Dict con:
            - to_process: List[str] - IDs a procesar
            - to_skip: List[str] - IDs a saltar
            - to_delete: List[str] - IDs que ya no existen (eliminados en Notion)
        """
        from backend.src.repositories.document_repository import DocumentRepository
        
        # En modo FULL: procesar todos
        if sync_type == 'full':
            return {
                'to_process': all_page_ids,
                'to_skip': [],
                'to_delete': []
            }
        
        # En modo INCREMENTAL: comparar con DB
        existing_docs = await DocumentRepository.get_by_connector(
            self.db,
            self.tenant_id,
            self.connector_id
        )
        
        existing_page_ids = {
            doc.source_id: doc for doc in existing_docs
            if doc.source_id
        }
        
        current_page_ids_set = set(all_page_ids)
        existing_page_ids_set = set(existing_page_ids.keys())
        
        # Documentos nuevos o modificados: procesar
        to_process = []
        to_skip = []
        
        for page_id in all_page_ids:
            if page_id not in existing_page_ids:
                # Nuevo documento
                to_process.append(page_id)
            else:
                # Documento existente - se decidirá durante el procesamiento
                # (necesitamos el hash y last_edited_time)
                to_process.append(page_id)
        
        # Documentos eliminados en Notion
        to_delete = list(existing_page_ids_set - current_page_ids_set)
        
        return {
            'to_process': to_process,
            'to_skip': to_skip,
            'to_delete': to_delete
        }

