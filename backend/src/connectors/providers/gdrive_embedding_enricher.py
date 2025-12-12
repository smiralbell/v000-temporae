"""
Google Drive Embedding Enricher - Enriquece embeddings con metadata rica.

Este módulo prepara la metadata que se guardará en Qdrant con información
valiosa extraída de Google Drive:
- Propietarios y editores (nombres, emails)
- Tipos de archivos
- Permisos y compartidos
- Jerarquía de carpetas
- Timestamps
"""
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


class GoogleDriveEmbeddingEnricher:
    """
    Enriquece metadata de embeddings con información rica de Google Drive.
    """
    
    @staticmethod
    def enrich_metadata_for_qdrant(
        enriched_metadata: Dict[str, Any],
        raw_content: Dict[str, Any],
        document_id: str,
        chunk_index: int,
        chunk_content: str,
        tenant_id: str,
        connector_id: str,
        page_number: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Preparar metadata completa para Qdrant según el schema definido.
        
        Args:
            enriched_metadata: Metadata enriquecida del archivo
            raw_content: Contenido crudo extraído
            document_id: ID del documento en PostgreSQL
            chunk_index: Índice del chunk
            chunk_content: Contenido del chunk
            tenant_id: ID del tenant
            connector_id: ID del connector
            page_number: Número de página del chunk (si aplica, especialmente para PDFs)
            
        Returns:
            Dict con metadata completa para Qdrant
        """
        # Extraer información de propietarios
        owners = enriched_metadata.get('owners', [])
        last_modifying_user = enriched_metadata.get('last_modifying_user', {})
        
        # CRÍTICO: El creador SIEMPRE debe existir (es el primer owner o el que creó el archivo)
        # El creator debe ser el EMAIL (no displayName)
        creator = None
        creator_id = None
        
        # El primer owner es típicamente el creador
        if owners and len(owners) > 0:
            first_owner = owners[0]
            # Priorizar email sobre displayName para creator
            creator = first_owner.get('email') or first_owner.get('emailAddress')
            creator_id = first_owner.get('id') or first_owner.get('email') or first_owner.get('emailAddress')
        
        # Si no hay owner, usar last_modifying_user como fallback
        if not creator and last_modifying_user:
            creator = last_modifying_user.get('email') or last_modifying_user.get('emailAddress')
            creator_id = last_modifying_user.get('id') or creator
        
        # Si aún no hay creator, usar un valor por defecto (no debería pasar, pero por seguridad)
        if not creator:
            creator = "unknown@unknown.com"
            creator_id = "unknown"
            logger.warning(f"[EMBEDDING ENRICHER] No se pudo determinar creator para documento {document_id}")
        
        # Construir lista de autores y participantes
        # Los autores son IDs o emails de quienes han participado activamente
        # Los participantes son TODOS los que tienen acceso (owners + editores + compartidos)
        authors = []
        participants_emails = set()  # Para evitar duplicados
        
        # Agregar owners como autores y participantes
        for owner in owners:
            owner_id = owner.get('id') or owner.get('email') or owner.get('emailAddress')
            owner_email = owner.get('email') or owner.get('emailAddress')
            if owner_id:
                authors.append(owner_id)
            if owner_email:
                participants_emails.add(owner_email)
        
        # Agregar último editor como autor y participante
        if last_modifying_user:
            editor_id = last_modifying_user.get('id') or last_modifying_user.get('email') or last_modifying_user.get('emailAddress')
            editor_email = last_modifying_user.get('email') or last_modifying_user.get('emailAddress')
            if editor_id and editor_id not in authors:
                authors.append(editor_id)
            if editor_email:
                participants_emails.add(editor_email)
        
        # Extraer usuarios compartidos (todos los que tienen acceso al documento pero no son owners)
        shared_users_list = enriched_metadata.get('shared_users', [])
        shared_users = []
        for user in shared_users_list:
            # Los shared_users pueden tener 'email' o 'emailAddress'
            user_email = user.get('email') or user.get('emailAddress')
            user_id = user.get('id') or user_email
            if user_id:
                shared_users.append(user_id)
            if user_email:
                participants_emails.add(user_email)
        shared_count = len(shared_users)
        
        # Asegurar que el creator esté en participantes (por si acaso no estaba en owners)
        if creator and creator != "unknown@unknown.com":
            participants_emails.add(creator)
        
        # Extraer información de timestamps
        timestamps = enriched_metadata.get('timestamps', {})
        last_modified_at = timestamps.get('modified_at_iso') or timestamps.get('modified_at')
        
        # Si no hay timestamp, usar el actual
        if not last_modified_at:
            last_modified_at = datetime.now(timezone.utc).isoformat()
        
        # Extraer tipo de documento
        doc_type = enriched_metadata.get('document_type', 'file')
        
        # page_number viene del chunk_metadata cuando está disponible
        # Puede venir de diferentes fuentes según el tipo de documento:
        # - PDFs: 'page' o 'page_number' (número de página)
        # - Excel: 'sheet_number' (número de hoja, 1-indexed)
        # - PowerPoint: 'slide' (número de slide, 1-indexed)
        # - Word: 'page' (número de página)
        # - Google Docs/Sheets/Slides: None (no tienen páginas numeradas tradicionalmente)
        # Si es None, significa que el documento no tiene páginas/sheets/slides numeradas
        
        # Extraer jerarquía
        hierarchy = enriched_metadata.get('hierarchy', {})
        folder_path = hierarchy.get('folder_path')
        
        # Construir metadata completa según schema de Qdrant
        qdrant_metadata = {
            # ─────────────────────────────────────────────────────────────
            # SECTION 1: IDENTITY & TENANT
            # ─────────────────────────────────────────────────────────────
            "tenant_id": str(tenant_id),
            "connector": "google_drive",
            
            # ─────────────────────────────────────────────────────────────
            # SECTION 2: DOCUMENT IDENTITY
            # ─────────────────────────────────────────────────────────────
            "document_id": str(document_id),
            "source_id": raw_content.get('file_id', ''),
            "document_title": raw_content.get('title', 'Untitled'),
            "doc_type": doc_type,
            
            # ─────────────────────────────────────────────────────────────
            # SECTION 3: CHUNK IDENTITY
            # ─────────────────────────────────────────────────────────────
            "chunk_id": f"{document_id}_chunk_{chunk_index}",
            "chunk_index": chunk_index,
            "page_number": page_number,  # Número de página (para PDFs y documentos con páginas)
            
            # ─────────────────────────────────────────────────────────────
            # SECTION 4: CONTENT
            # ─────────────────────────────────────────────────────────────
            "content": chunk_content,
            "token_count": GoogleDriveEmbeddingEnricher._count_tokens(chunk_content),
            "char_count": len(chunk_content),
            
            # ─────────────────────────────────────────────────────────────
            # SECTION 5: TEMPORAL & PEOPLE (CRÍTICO: SIEMPRE PRESENTE)
            # ─────────────────────────────────────────────────────────────
            "authors": authors,                       # Lista de IDs/emails de autores (owners + editores)
            "creator": creator,                       # REQUIRED - Email del creador (SIEMPRE presente)
            "creator_id": creator_id,                 # ID del creador (email o ID)
            "shared_users": shared_users,             # Usuarios compartidos (con acceso pero no owners)
            "shared_count": shared_count,            # Número de usuarios compartidos
            "participants": list(participants_emails),  # TODOS los participantes (emails únicos)
            "participants_count": len(participants_emails),  # Número total de participantes
            "last_updated_at": last_modified_at,      # REQUIRED (ISO8601) - SIEMPRE PRESENTE
            "ingested_at": datetime.now(timezone.utc).isoformat(),  # REQUIRED (ISO8601)
            
            # ─────────────────────────────────────────────────────────────
            # SECTION 6: LOCATION / HIERARCHY
            # ─────────────────────────────────────────────────────────────
            "workspace_id": hierarchy.get('shared_drive_id'),
            "folder_path": folder_path,
            "connector_path": GoogleDriveEmbeddingEnricher._build_connector_path(
                raw_content.get('title', 'Untitled'),
                hierarchy
            ),
            
            # ─────────────────────────────────────────────────────────────
            # SECTION 7: TECHNICAL
            # ─────────────────────────────────────────────────────────────
            "embedding_model": "text-embedding-3-small",
            
            # ─────────────────────────────────────────────────────────────
            # SECTION 8: GOOGLE DRIVE-SPECIFIC METADATA
            # ─────────────────────────────────────────────────────────────
            "connector_metadata": {
                # Propietarios
                "owners": owners,
                "last_modifying_user": last_modifying_user,
                
                # Tipo y MIME
                "document_type": doc_type,
                "mime_type": enriched_metadata.get('mime_type'),
                
                # Jerarquía
                "parents": hierarchy.get('parents', []),
                "is_in_shared_drive": hierarchy.get('is_in_shared_drive', False),
                
                # Permisos
                "permissions": enriched_metadata.get('permissions', {}),
                
                # URLs
                "urls": enriched_metadata.get('urls', {}),
                
                # Estado
                "status": enriched_metadata.get('status', {}),
                
                # Metadata adicional
                "size": enriched_metadata.get('size'),
                "md5_checksum": enriched_metadata.get('additional_metadata', {}).get('md5_checksum'),
                "version": enriched_metadata.get('additional_metadata', {}).get('version')
            }
        }
        
        return qdrant_metadata
    
    @staticmethod
    def _build_connector_path(
        title: str,
        hierarchy: Dict[str, Any]
    ) -> str:
        """
        Construir ruta legible del archivo.
        
        Ejemplo: "My Drive / Projects / Document.pdf"
        """
        folder_path = hierarchy.get('folder_path')
        if folder_path:
            return f"{folder_path} / {title}"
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

