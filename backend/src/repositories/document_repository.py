"""Document repository for PostgreSQL operations."""
from typing import Dict, Any, Optional, List
from uuid import UUID
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete
from sqlalchemy.orm import selectinload

from backend.src.database.models import Document
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


class DocumentRepository:
    """Repository for document operations."""
    
    @staticmethod
    async def create(
        db: AsyncSession,
        tenant_id: UUID,
        connector_id: UUID,
        source_id: str,
        source_type: str,
        title: str,
        metadata: Dict[str, Any],
        content_hash: Optional[str] = None,
        content: Optional[str] = None,  # Deprecated: use content_hash instead
        file_path: Optional[str] = None,
        file_url: Optional[str] = None,
        mime_type: Optional[str] = None,
        file_size: Optional[int] = None,
        # FASE 1: Nuevos campos críticos
        created_by: Optional[str] = None,
        creator_email: Optional[str] = None,
        version: int = 1,
        language: Optional[str] = None,
        page_count: Optional[int] = None,
        word_count: Optional[int] = None,
        last_synced_at: Optional[datetime] = None,
        last_extracted_at: Optional[datetime] = None,
        last_embedded_at: Optional[datetime] = None,
        # FASE 2: Campos adicionales
        file_type: Optional[str] = None,
        connector_type: Optional[str] = None,
        origin_file_extension: Optional[str] = None,
        external_id: Optional[str] = None,
        source: Optional[str] = None
    ) -> Document:
        """
        Create a new document.
        
        Args:
            db: Database session
            tenant_id: Tenant ID
            connector_id: Connector ID
            source_id: Source document ID
            source_type: Type of source
            title: Document title
            metadata: Document metadata
            content_hash: SHA256 hash of document content (preferred)
            content: Document content (deprecated - used only to calculate hash if content_hash not provided)
            file_path: Local file path (optional)
            file_url: Original URL (optional)
            mime_type: MIME type (optional)
            file_size: File size in bytes (optional)
        
        Returns:
            Created document
        """
        import hashlib
        if not content_hash and content:
            content_hash = hashlib.sha256(content.encode('utf-8')).hexdigest()
        elif not content_hash:
            content_hash = ''
        
        document = Document(
            tenant_id=tenant_id,
            connector_id=connector_id,
            source_id=source_id,
            source_type=source_type,
            title=title,
            file_path=file_path,
            file_url=file_url,
            mime_type=mime_type,
            file_size=file_size,
            content_hash=content_hash,
            document_metadata=metadata,
            processing_status='pending',
            # FASE 1: Nuevos campos críticos
            created_by=created_by,
            creator_email=creator_email,
            version=version,
            language=language,
            page_count=page_count,
            word_count=word_count,
            last_synced_at=last_synced_at,
            last_extracted_at=last_extracted_at,
            last_embedded_at=last_embedded_at,
            # FASE 2: Campos adicionales
            file_type=file_type,
            connector_type=connector_type or source_type,  # Usar source_type como fallback
            origin_file_extension=origin_file_extension,
            external_id=external_id or source_id,  # Usar source_id como fallback
            source=source
        )
        
        # Note: Document model doesn't store content directly - content is stored in Chunks
        
        db.add(document)
        await db.flush()
        await db.refresh(document)
        
        logger.info(
            f"Created document {document.id} for connector {connector_id}",
            extra={
                "document_id": str(document.id),
                "connector_id": str(connector_id),
                "source_id": source_id,
                "source_type": source_type
            }
        )
        
        return document
    
    @staticmethod
    async def update(
        db: AsyncSession,
        document_id: UUID,
        title: Optional[str] = None,
        content_hash: Optional[str] = None,
        content: Optional[str] = None,  # Deprecated: use content_hash instead
        metadata: Optional[Dict[str, Any]] = None,
        file_path: Optional[str] = None,
        file_url: Optional[str] = None,
        mime_type: Optional[str] = None,
        file_size: Optional[int] = None,
        processing_status: Optional[str] = None,
        # FASE 1: Nuevos campos críticos
        created_by: Optional[str] = None,
        creator_email: Optional[str] = None,
        version: Optional[int] = None,
        language: Optional[str] = None,
        page_count: Optional[int] = None,
        word_count: Optional[int] = None,
        last_synced_at: Optional[datetime] = None,
        last_extracted_at: Optional[datetime] = None,
        last_embedded_at: Optional[datetime] = None,
        # FASE 2: Campos adicionales
        file_type: Optional[str] = None,
        connector_type: Optional[str] = None,
        origin_file_extension: Optional[str] = None,
        external_id: Optional[str] = None,
        source: Optional[str] = None
    ) -> Optional[Document]:
        """
        Update an existing document.
        
        Args:
            db: Database session
            document_id: Document ID
            title: New title (optional)
            content_hash: SHA256 hash of document content (preferred)
            content: New content (deprecated - used only to calculate hash if content_hash not provided)
            metadata: New metadata (optional)
            file_path: New file path (optional)
            file_url: New URL (optional)
            mime_type: New MIME type (optional)
            file_size: New file size (optional)
            processing_status: New processing status (optional)
        
        Returns:
            Updated document or None if not found
        """
        update_data = {}
        if title is not None:
            update_data['title'] = title
        if content_hash is not None:
            update_data['content_hash'] = content_hash
        elif content is not None:
            import hashlib
            # Note: Document model doesn't store content directly - content is stored in Chunks
            # We only update the content_hash for change detection
            update_data['content_hash'] = hashlib.sha256(content.encode('utf-8')).hexdigest()
        if metadata is not None:
            update_data['document_metadata'] = metadata
        if file_path is not None:
            update_data['file_path'] = file_path
        if file_url is not None:
            update_data['file_url'] = file_url
        if mime_type is not None:
            update_data['mime_type'] = mime_type
        if file_size is not None:
            update_data['file_size'] = file_size
        if processing_status is not None:
            update_data['processing_status'] = processing_status
        # FASE 1: Nuevos campos críticos
        if created_by is not None:
            update_data['created_by'] = created_by
        if creator_email is not None:
            update_data['creator_email'] = creator_email
        if version is not None:
            update_data['version'] = version
        if language is not None:
            update_data['language'] = language
        if page_count is not None:
            update_data['page_count'] = page_count
        if word_count is not None:
            update_data['word_count'] = word_count
        if last_synced_at is not None:
            update_data['last_synced_at'] = last_synced_at
        if last_extracted_at is not None:
            update_data['last_extracted_at'] = last_extracted_at
        if last_embedded_at is not None:
            update_data['last_embedded_at'] = last_embedded_at
        # FASE 2: Campos adicionales
        if file_type is not None:
            update_data['file_type'] = file_type
        if connector_type is not None:
            update_data['connector_type'] = connector_type
        if origin_file_extension is not None:
            update_data['origin_file_extension'] = origin_file_extension
        if external_id is not None:
            update_data['external_id'] = external_id
        if source is not None:
            update_data['source'] = source
        
        update_data['updated_at'] = datetime.utcnow()
        
        if not update_data:
            # No changes
            result = await db.execute(
                select(Document).where(Document.id == document_id)
            )
            return result.scalar_one_or_none()
        
        await db.execute(
            update(Document)
            .where(Document.id == document_id)
            .values(**update_data)
        )
        await db.flush()
        
        result = await db.execute(
            select(Document).where(Document.id == document_id)
        )
        document = result.scalar_one_or_none()
        
        if document:
            logger.info(
                f"Updated document {document_id}",
                extra={"document_id": str(document_id)}
            )
        
        return document
    
    @staticmethod
    async def get_by_source_id(
        db: AsyncSession,
        tenant_id: UUID,
        connector_id: UUID,
        source_id: str
    ) -> Optional[Document]:
        """
        Get document by source ID.
        
        Args:
            db: Database session
            tenant_id: Tenant ID
            connector_id: Connector ID
            source_id: Source document ID
        
        Returns:
            Document or None
        """
        result = await db.execute(
            select(Document).where(
                Document.tenant_id == tenant_id,
                Document.connector_id == connector_id,
                Document.source_id == source_id
            )
        )
        return result.scalar_one_or_none()
    
    @staticmethod
    async def list_by_connector(
        db: AsyncSession,
        tenant_id: UUID,
        connector_id: UUID,
        limit: int = 10,
        offset: int = 0
    ) -> List[Document]:
        """
        List documents for a connector.
        
        Args:
            db: Database session
            tenant_id: Tenant ID
            connector_id: Connector ID
            limit: Maximum number of documents
            offset: Offset for pagination
        
        Returns:
            List of documents
        """
        result = await db.execute(
            select(Document)
            .where(
                Document.tenant_id == tenant_id,
                Document.connector_id == connector_id
            )
            .order_by(Document.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all())
    
    @staticmethod
    async def mark_as_deleted(
        db: AsyncSession,
        document_id: UUID
    ) -> bool:
        """
        Mark document as deleted (soft delete).
        
        Args:
            db: Database session
            document_id: Document ID
        
        Returns:
            True if updated, False if not found
        """
        await db.execute(
            update(Document)
            .where(Document.id == document_id)
            .values(
                processing_status='deleted',
                updated_at=datetime.utcnow()
            )
        )
        await db.flush()
        
        logger.info(
            f"Marked document {document_id} as deleted",
            extra={"document_id": str(document_id)}
        )
        
        return True
    
    @staticmethod
    async def delete(
        db: AsyncSession,
        document_id: UUID
    ) -> bool:
        """
        Hard delete a document.
        
        Args:
            db: Database session
            document_id: Document ID
        
        Returns:
            True if deleted, False if not found
        """
        await db.execute(
            delete(Document).where(Document.id == document_id)
        )
        await db.flush()
        
        logger.info(
            f"Deleted document {document_id}",
            extra={"document_id": str(document_id)}
        )
        
        return True

