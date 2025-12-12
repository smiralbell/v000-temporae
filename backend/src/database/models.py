"""SQLAlchemy models for PipesHub-Lite."""
from sqlalchemy import (
    Column, String, Integer, Boolean, BigInteger, Text, JSON,
    ForeignKey, DateTime, UniqueConstraint, Index
)
from sqlalchemy.dialects.postgresql import UUID, JSONB, ARRAY
from sqlalchemy.orm import relationship, declarative_base
from sqlalchemy.sql import func
import uuid

# Base para los modelos
Base = declarative_base()


class Tenant(Base):
    """Tenant model."""
    __tablename__ = "tenants"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False)
    slug = Column(String(100), unique=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    settings = Column(JSON, default={}, server_default="{}")
    is_active = Column(Boolean, default=True, server_default="true")
    
    __table_args__ = (
        Index("idx_tenants_slug", "slug"),
    )


class User(Base):
    """User model."""
    __tablename__ = "users"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    email = Column(String(255), nullable=False)
    name = Column(String(255))
    password_hash = Column(String(255))  # NULL if OAuth2 only
    oauth_provider = Column(String(50))  # 'google', 'notion', 'slack', NULL
    oauth_id = Column(String(255))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    last_login = Column(DateTime(timezone=True))
    is_active = Column(Boolean, default=True, server_default="true")
    role = Column(String(50), default="user", server_default="user")  # 'admin' | 'user'
    
    tenant = relationship("Tenant", backref="users")
    
    __table_args__ = (
        UniqueConstraint("tenant_id", "email", name="uq_users_tenant_email"),
        Index("idx_users_tenant_id", "tenant_id"),
        Index("idx_users_email", "email"),
        Index("idx_users_oauth", "oauth_provider", "oauth_id"),
    )


class Connector(Base):
    """Connector model."""
    __tablename__ = "connectors"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    type = Column(String(50), nullable=False)  # 'google_drive', 'notion', 'slack', 'file'
    name = Column(String(255), nullable=False)
    oauth_token = Column(JSON)  # {access_token, refresh_token, expires_at}
    config = Column(JSON, default={}, server_default="{}")
    last_sync_at = Column(DateTime(timezone=True))
    sync_status = Column(String(50), default="idle", server_default="idle")  # 'idle', 'syncing', 'error'
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    is_active = Column(Boolean, default=True, server_default="true")
    
    tenant = relationship("Tenant", backref="connectors")
    sync_logs = relationship("SyncLog", back_populates="connector")
    connector_sync_logs = relationship("ConnectorSyncLog", back_populates="connector")
    
    __table_args__ = (
        Index("idx_connectors_tenant_id", "tenant_id"),
        Index("idx_connectors_type", "type"),
    )


class ConnectorStats(Base):
    """Connector statistics model."""
    __tablename__ = "connector_stats"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    connector_id = Column(UUID(as_uuid=True), ForeignKey("connectors.id", ondelete="CASCADE"), nullable=False)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    documents_found = Column(Integer, default=0, server_default="0")
    documents_created = Column(Integer, default=0, server_default="0")
    documents_updated = Column(Integer, default=0, server_default="0")
    documents_deleted = Column(Integer, default=0, server_default="0")
    metadata_extracted = Column(Integer, default=0, server_default="0")
    signals_extracted = Column(Integer, default=0, server_default="0")
    last_sync_at = Column(DateTime(timezone=True), server_default=func.now())
    duration_ms = Column(Integer, default=0, server_default="0")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    tenant = relationship("Tenant", backref="connector_stats")
    connector = relationship("Connector", backref="stats")
    
    __table_args__ = (
        Index("idx_connector_stats_connector_id", "connector_id"),
        Index("idx_connector_stats_tenant_id", "tenant_id"),
        Index("idx_connector_stats_last_sync_at", "last_sync_at"),
    )


class Document(Base):
    """Document model."""
    __tablename__ = "documents"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    connector_id = Column(UUID(as_uuid=True), ForeignKey("connectors.id", ondelete="CASCADE"), nullable=False)
    source_id = Column(String(255), nullable=False)  # ID in external source
    source_type = Column(String(50), nullable=False)  # 'google_drive', 'notion', 'slack', 'file'
    title = Column(String(500))
    file_path = Column(Text)  # Local path or temporary URL
    file_url = Column(Text)  # Original URL in source
    mime_type = Column(String(100))
    
    # FASE 2: Campos adicionales para conectores Google
    file_type = Column(String(50), nullable=True)  # 'document', 'spreadsheet', 'presentation', 'pdf', 'email', 'event', etc.
    connector_type = Column(String(50), nullable=True)  # 'google_drive', 'gmail', 'google_calendar' (alias de source_type para claridad)
    origin_file_extension = Column(String(10), nullable=True)  # 'pdf', 'docx', 'xlsx', 'pptx', etc.
    external_id = Column(String(255), nullable=True)  # ID externo adicional (puede ser igual a source_id)
    source = Column(String(100), nullable=True)  # Fuente adicional de metadata
    file_size = Column(BigInteger)
    content_hash = Column(String(64))  # SHA256 for change detection
    document_metadata = Column(JSON, default={}, server_default="{}")  # Renombrado de 'metadata' para evitar conflicto con SQLAlchemy
    processing_status = Column(String(50), default="pending", server_default="pending")  # 'pending', 'processing', 'completed', 'failed'
    processed_at = Column(DateTime(timezone=True))
    
    # FASE 1: Campos críticos añadidos para conectores Google
    created_by = Column(String(255), nullable=True)  # User ID que creó el documento original
    creator_email = Column(String(255), nullable=True)  # Email del creador
    version = Column(Integer, default=1, server_default="1")  # Versión del documento (para tracking de cambios)
    language = Column(String(10), nullable=True)  # Idioma detectado (ej: 'es', 'en')
    page_count = Column(Integer, nullable=True)  # Número de páginas (para PDFs, documentos)
    word_count = Column(Integer, nullable=True)  # Número de palabras
    last_synced_at = Column(DateTime(timezone=True), nullable=True)  # Última vez que se sincronizó desde fuente
    last_extracted_at = Column(DateTime(timezone=True), nullable=True)  # Última vez que se extrajo contenido
    last_embedded_at = Column(DateTime(timezone=True), nullable=True)  # Última vez que se generaron embeddings
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    tenant = relationship("Tenant", backref="documents")
    connector = relationship("Connector", backref="documents")
    
    __table_args__ = (
        UniqueConstraint("tenant_id", "connector_id", "source_id", name="uq_documents_source"),
        Index("idx_documents_tenant_id", "tenant_id"),
        Index("idx_documents_connector_id", "connector_id"),
        Index("idx_documents_source", "source_type", "source_id"),
        Index("idx_documents_status", "processing_status"),
        Index("idx_documents_content_hash", "content_hash"),
        # Índices compuestos para queries comunes
        Index("idx_documents_tenant_status", "tenant_id", "processing_status"),
        Index("idx_documents_tenant_created", "tenant_id", "created_at"),
    )


class DocumentACL(Base):
    """Document ACL model."""
    __tablename__ = "document_acl"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    acl_type = Column(String(50), nullable=False)  # 'user', 'group', 'role'
    acl_id = Column(String(255), nullable=False)  # user_id, group_id, or role name
    permission = Column(String(50), default="read", server_default="read")  # 'read', 'write', 'admin'
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    document = relationship("Document", backref="acl_entries")
    
    __table_args__ = (
        UniqueConstraint("document_id", "acl_type", "acl_id", name="uq_document_acl"),
        Index("idx_document_acl_document_id", "document_id"),
        Index("idx_document_acl_tenant_id", "tenant_id"),
        Index("idx_document_acl_lookup", "acl_type", "acl_id"),
    )


class Chunk(Base):
    """Chunk model.
    
    Soporta referencias a:
    - Tabla `documents` (legacy, para compatibilidad)
    - Tablas universales: `universal_documents`, `universal_messages`, `universal_records`
    
    Al menos uno de estos campos debe estar presente:
    - document_id (legacy)
    - universal_document_id | universal_message_id | universal_record_id (nuevo sistema)
    """
    __tablename__ = "chunks"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    
    # Legacy: referencia a tabla documents (nullable para permitir migración)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=True)
    
    # Nuevo sistema: referencias a tablas universales
    universal_document_id = Column(UUID(as_uuid=True), ForeignKey("universal_documents.id", ondelete="CASCADE"), nullable=True)
    universal_message_id = Column(UUID(as_uuid=True), ForeignKey("universal_messages.id", ondelete="CASCADE"), nullable=True)
    universal_record_id = Column(UUID(as_uuid=True), ForeignKey("universal_records.id", ondelete="CASCADE"), nullable=True)
    
    chunk_index = Column(Integer, nullable=False)  # Order in document
    content = Column(Text, nullable=False)
    content_hash = Column(String(64))  # SHA256 for change detection
    chunk_type = Column(String(50))  # 'paragraph', 'heading', 'table', 'list'
    chunk_metadata = Column(JSON, default={}, server_default="{}")  # Renombrado de 'metadata' para evitar conflicto con SQLAlchemy
    embedding_provider = Column(String(50))
    embedding_model = Column(String(100))
    has_embedding = Column(Boolean, default=False, server_default="false")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    tenant = relationship("Tenant", backref="chunks")
    document = relationship("Document", backref="chunks")
    universal_document = relationship("UniversalDocument", backref="chunks")
    universal_message = relationship("UniversalMessage", backref="chunks")
    universal_record = relationship("UniversalRecord", backref="chunks")
    
    __table_args__ = (
        # Nota: Todos los unique constraints se crean como índices únicos parciales
        # en la migración 011 porque PostgreSQL no permite UNIQUE con NULLs
        # (document_id ahora es nullable para permitir chunks que solo referencien tablas universales)
        # Índices legacy
        Index("idx_chunks_tenant_id", "tenant_id"),
        Index("idx_chunks_document_id", "document_id"),
        # Índices para tablas universales
        Index("idx_chunks_universal_document_id", "universal_document_id"),
        Index("idx_chunks_universal_message_id", "universal_message_id"),
        Index("idx_chunks_universal_record_id", "universal_record_id"),
        Index("idx_chunks_content_hash", "content_hash"),
        Index("idx_chunks_has_embedding", "has_embedding"),
        # Índices compuestos para queries comunes
        Index("idx_chunks_document_embedding", "document_id", "has_embedding"),
        Index("idx_chunks_tenant_document", "tenant_id", "document_id"),
    )


class Signal(Base):
    """Signal extracted from document chunks."""
    __tablename__ = "signals"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)  # ✅ AÑADIDO
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=True)  # ✅ AÑADIDO
    chunk_id = Column(UUID(as_uuid=True), ForeignKey("chunks.id", ondelete="CASCADE"), nullable=True)  # ✅ AÑADIDO
    tipo_senal = Column(String, nullable=False, index=True)
    contenido = Column(JSONB, nullable=False)
    signal_metadata = Column('metadata', JSONB, nullable=False)  # 'metadata' es el nombre de columna en BD
    timestamp = Column(DateTime(timezone=True), nullable=False, default=func.now(), index=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=func.now())
    
    # Relaciones
    tenant = relationship("Tenant", backref="signals")  # ✅ AÑADIDO
    document = relationship("Document", backref="signals")  # ✅ AÑADIDO
    chunk = relationship("Chunk", backref="signals")  # ✅ AÑADIDO
    
    # Índices adicionales para búsquedas comunes
    __table_args__ = (
        Index('idx_signals_timestamp', 'timestamp'),
        Index('idx_signals_tipo', 'tipo_senal'),
        Index('idx_signals_tenant_id', 'tenant_id'),  # ✅ AÑADIDO
        Index('idx_signals_document_id', 'document_id'),  # ✅ AÑADIDO
        Index('idx_signals_chunk_id', 'chunk_id'),  # ✅ AÑADIDO
        Index('idx_signals_metadata', 'metadata', postgresql_using='gin'),  # ✅ ACTUALIZADO
        # Índices compuestos para queries comunes
        Index('idx_signals_tenant_timestamp', 'tenant_id', 'timestamp'),  # ✅ AÑADIDO
        Index('idx_signals_tenant_tipo', 'tenant_id', 'tipo_senal'),  # ✅ AÑADIDO
    )


class SyncLog(Base):
    """Sync log model."""
    __tablename__ = "sync_logs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    connector_id = Column(UUID(as_uuid=True), ForeignKey("connectors.id", ondelete="CASCADE"), nullable=False)
    sync_type = Column(String(50), nullable=False)  # 'full', 'incremental'
    status = Column(String(50), nullable=False)  # 'started', 'completed', 'failed'
    documents_found = Column(Integer, default=0, server_default="0")
    documents_created = Column(Integer, default=0, server_default="0")
    documents_updated = Column(Integer, default=0, server_default="0")
    documents_deleted = Column(Integer, default=0, server_default="0")
    error_message = Column(Text)
    started_at = Column(DateTime(timezone=True), server_default=func.now())
    completed_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    tenant = relationship("Tenant", backref="sync_logs")
    connector = relationship("Connector", back_populates="sync_logs")
    
    __table_args__ = (
        Index("idx_sync_logs_tenant_id", "tenant_id"),
        Index("idx_sync_logs_connector_id", "connector_id"),
        Index("idx_sync_logs_status", "status"),
    )


class Job(Base):
    """Job model."""
    __tablename__ = "jobs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    job_type = Column(String(50), nullable=False)  # 'ingest', 'reprocess', 'delete'
    status = Column(String(50), nullable=False, default="pending", server_default="pending")  # 'pending', 'processing', 'completed', 'failed'
    current_step = Column(String(50))  # 'download', 'parse', 'chunk', 'embed', 'index'
    error_message = Column(Text)
    retry_count = Column(Integer, default=0, server_default="0")
    max_retries = Column(Integer, default=3, server_default="3")
    started_at = Column(DateTime(timezone=True))
    completed_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    tenant = relationship("Tenant", backref="jobs")
    document = relationship("Document", backref="jobs")
    
    __table_args__ = (
        Index("idx_jobs_tenant_id", "tenant_id"),
        Index("idx_jobs_document_id", "document_id"),
        Index("idx_jobs_status", "status"),
        Index("idx_jobs_created_at", "created_at"),
    )


class EmbeddingsProviderSettings(Base):
    """Embeddings provider settings model."""
    __tablename__ = "embeddings_provider_settings"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    provider = Column(String(50), nullable=False)  # 'openai', 'azure', 'bge', 'local'
    model = Column(String(100), nullable=False)
    api_key_encrypted = Column(Text)  # Encrypted API key
    api_endpoint = Column(Text)  # For custom providers
    config = Column(JSON, default={}, server_default="{}")
    is_active = Column(Boolean, default=True, server_default="true")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    tenant = relationship("Tenant", backref="embedding_providers")
    
    __table_args__ = (
        UniqueConstraint("tenant_id", "provider", "model", name="uq_embeddings_provider"),
        Index("idx_embeddings_provider_tenant_id", "tenant_id"),
        Index("idx_embeddings_provider_active", "tenant_id", "is_active"),
    )


class Chat(Base):
    """Chat conversation model."""
    __tablename__ = "chats"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(500))  # Auto-generated from first message or user-provided
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    tenant = relationship("Tenant", backref="chats")
    user = relationship("User", backref="chats")
    messages = relationship("ChatMessage", back_populates="chat", cascade="all, delete-orphan", order_by="ChatMessage.created_at")
    
    __table_args__ = (
        Index("idx_chats_tenant_id", "tenant_id"),
        Index("idx_chats_user_id", "user_id"),
        Index("idx_chats_updated_at", "updated_at"),
    )


class ChatMessage(Base):
    """Chat message model."""
    __tablename__ = "chat_messages"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    chat_id = Column(UUID(as_uuid=True), ForeignKey("chats.id", ondelete="CASCADE"), nullable=False)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    role = Column(String(20), nullable=False)  # 'user' or 'assistant'
    content = Column(Text, nullable=False)
    metadata_ = Column(JSON, default={}, server_default="{}")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    chat = relationship("Chat", back_populates="messages")
    tenant = relationship("Tenant", backref="chat_messages")
    user = relationship("User", backref="chat_messages")
    
    __table_args__ = (
        Index("idx_chat_messages_chat_id", "chat_id"),
        Index("idx_chat_messages_tenant_id", "tenant_id"),
        Index("idx_chat_messages_user_id", "user_id"),
        Index("idx_chat_messages_created_at", "created_at"),
    )


class ConnectorSyncLog(Base):
    """Connector sync log model for tracking synchronization operations."""
    __tablename__ = "connector_sync_logs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    connector_type = Column(String(50), nullable=False)  # 'google_drive', 'gmail', 'google_calendar'
    connector_id = Column(UUID(as_uuid=True), ForeignKey("connectors.id", ondelete="CASCADE"), nullable=True)
    started_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    success_count = Column(Integer, default=0, server_default="0")
    error_count = Column(Integer, default=0, server_default="0")
    errors = Column(JSON, default=[], server_default="[]")  # Lista de errores [{error, document_id, timestamp}]
    status = Column(String(20), default="running", server_default="running")  # 'success', 'partial', 'failed', 'running'
    sync_metadata = Column("metadata", JSON, default={}, server_default="{}")  # Metadata adicional de la sync (nombre SQL: "metadata")
    
    tenant = relationship("Tenant", backref="connector_sync_logs")
    connector = relationship("Connector", back_populates="connector_sync_logs")
    
    __table_args__ = (
        Index("idx_connector_sync_logs_tenant_id", "tenant_id"),
        Index("idx_connector_sync_logs_connector_type", "connector_type"),
        Index("idx_connector_sync_logs_connector_id", "connector_id"),
        Index("idx_connector_sync_logs_started_at", "started_at"),
        Index("idx_connector_sync_logs_status", "status"),
        Index("idx_connector_sync_logs_tenant_type", "tenant_id", "connector_type"),
    )


class UniversalDocument(Base):
    """Universal DOCUMENT object (DOCUMENT type in Temporae)."""
    __tablename__ = "universal_documents"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)

    external_id = Column(String(255), nullable=False)
    source = Column(String(50), nullable=False)  # drive | notion | confluence | sharepoint | uploaded | other
    status_general = Column(String(50), nullable=True)  # active | archived | deleted

    title = Column(String(500), nullable=True)
    filename = Column(String(500), nullable=True)
    extension = Column(String(20), nullable=True)  # .pdf, .docx, etc.
    content_type = Column(String(50), nullable=True)  # pdf | doc | slide | page | note

    owner = Column(String(255), nullable=True)
    created_at_source = Column(DateTime(timezone=True), nullable=True)
    updated_at_source = Column(DateTime(timezone=True), nullable=True)

    language = Column(String(10), nullable=True)
    page_count = Column(Integer, nullable=True)
    word_count = Column(Integer, nullable=True)

    location_path = Column(Text, nullable=True)
    location_folder = Column(String(255), nullable=True)

    # JSONB con el payload completo siguiendo el esquema universal DOCUMENT
    payload = Column(JSONB, nullable=False, server_default="{}")

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    tenant = relationship("Tenant", backref="universal_documents")

    __table_args__ = (
        Index("idx_universal_documents_tenant_id", "tenant_id"),
        Index("idx_universal_documents_tenant_owner", "tenant_id", "owner"),
        Index("idx_universal_documents_tenant_created_source", "tenant_id", "created_at_source"),
        Index("idx_universal_documents_status", "tenant_id", "status_general"),
    )


class UniversalMessage(Base):
    """Universal MESSAGE object (MESSAGE type in Temporae)."""
    __tablename__ = "universal_messages"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)

    external_id = Column(String(255), nullable=False)
    source = Column(String(50), nullable=False)  # gmail | outlook | slack | teams | ...
    status_general = Column(String(50), nullable=True)  # active | archived | deleted

    timestamp = Column(DateTime(timezone=True), nullable=True)
    sender = Column(String(255), nullable=True)
    subject = Column(String(500), nullable=True)

    thread_id = Column(String(255), nullable=True)
    channel_type = Column(String(50), nullable=True)  # dm | group | channel | team
    channel_id = Column(String(255), nullable=True)
    channel_name = Column(String(255), nullable=True)

    # JSONB con el payload completo siguiendo el esquema universal MESSAGE
    payload = Column(JSONB, nullable=False, server_default="{}")

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    tenant = relationship("Tenant", backref="universal_messages")

    __table_args__ = (
        Index("idx_universal_messages_tenant_id", "tenant_id"),
        Index("idx_universal_messages_tenant_sender", "tenant_id", "sender"),
        Index("idx_universal_messages_tenant_thread", "tenant_id", "thread_id"),
        Index("idx_universal_messages_tenant_timestamp", "tenant_id", "timestamp"),
        Index("idx_universal_messages_status", "tenant_id", "status_general"),
    )


class UniversalRecord(Base):
    """Universal RECORD object (RECORD type in Temporae)."""
    __tablename__ = "universal_records"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)

    external_id = Column(String(255), nullable=False)
    source = Column(String(50), nullable=False)  # hubspot | salesforce | jira | asana | ...
    status_general = Column(String(50), nullable=True)  # active | archived | deleted

    entity = Column(String(50), nullable=True)  # deal | task | ticket | contact | project | invoice | other
    title = Column(String(500), nullable=True)
    status = Column(String(100), nullable=True)
    stage = Column(String(100), nullable=True)
    priority = Column(String(20), nullable=True)  # low | medium | high | urgent

    owner = Column(String(255), nullable=True)

    # Algunas propiedades numéricas / claves útiles para filtros
    amount = Column(Integer, nullable=True)
    customer = Column(String(255), nullable=True)
    project = Column(String(255), nullable=True)

    created_at_source = Column(DateTime(timezone=True), nullable=True)
    updated_at_source = Column(DateTime(timezone=True), nullable=True)
    completed_at_source = Column(DateTime(timezone=True), nullable=True)
    deadline = Column(DateTime(timezone=True), nullable=True)

    # JSONB con el payload completo siguiendo el esquema universal RECORD
    payload = Column(JSONB, nullable=False, server_default="{}")

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    tenant = relationship("Tenant", backref="universal_records")

    __table_args__ = (
        Index("idx_universal_records_tenant_id", "tenant_id"),
        Index("idx_universal_records_tenant_entity_status", "tenant_id", "entity", "status"),
        Index("idx_universal_records_tenant_owner", "tenant_id", "owner"),
        Index("idx_universal_records_status", "tenant_id", "status_general"),
    )


class UniversalEvent(Base):
    """Universal EVENT object (EVENT type in Temporae)."""
    __tablename__ = "universal_events"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)

    external_id = Column(String(255), nullable=False)
    source = Column(String(50), nullable=False)  # google_calendar | outlook | calendly | ...
    status_general = Column(String(50), nullable=True)  # confirmed | cancelled | tentative

    title = Column(String(500), nullable=True)
    description = Column(Text, nullable=True)

    start_at = Column(DateTime(timezone=True), nullable=True)
    end_at = Column(DateTime(timezone=True), nullable=True)
    all_day = Column(Boolean, default=False, server_default="false")

    calendar = Column(String(255), nullable=True)
    color = Column(String(50), nullable=True)

    # JSONB con el payload completo siguiendo el esquema universal EVENT
    payload = Column(JSONB, nullable=False, server_default="{}")

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    tenant = relationship("Tenant", backref="universal_events")

    __table_args__ = (
        Index("idx_universal_events_tenant_id", "tenant_id"),
        Index("idx_universal_events_tenant_start_at", "tenant_id", "start_at"),
        Index("idx_universal_events_tenant_calendar_start", "tenant_id", "calendar", "start_at"),
        Index("idx_universal_events_status", "tenant_id", "status_general"),
    )


class CompanySettings(Base):
    """Company settings model for analysis configuration."""
    __tablename__ = "company_settings"
    
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), primary_key=True)
    objetivo = Column(Text, nullable=False)  # Objetivo principal de la empresa
    departamentos = Column(ARRAY(String), nullable=False)  # Lista de departamentos
    num_empleados = Column(Integer, nullable=False)  # Número de empleados
    sector = Column(String(255), nullable=True)  # Sector de la empresa (opcional)
    pais = Column(String(100), nullable=True)  # País (opcional)
    tamano_empresa = Column(String(50), nullable=True)  # Tamaño: 'startup', 'pequeña', 'mediana', 'grande' (opcional)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    tenant = relationship("Tenant", backref="company_settings")
    
    __table_args__ = (
        Index("idx_company_settings_tenant_id", "tenant_id"),
    )