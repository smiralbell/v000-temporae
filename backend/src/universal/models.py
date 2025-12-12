"""Universal OBJECT models for Temporae.

Estos modelos Pydantic representan los 4 tipos universales
(DOCUMENT, MESSAGE, RECORD, EVENT) que se almacenan en las
nuevas tablas universal_* y sirven como contrato interno.
"""
from __future__ import annotations

from typing import List, Optional, Literal, Dict, Any
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# A. DOCUMENT
# ---------------------------------------------------------------------------


class UniversalDocumentLocation(BaseModel):
    path: Optional[str] = None
    folder: Optional[str] = None


class UniversalDocumentOwnership(BaseModel):
    owner: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    shared_with: List[str] = Field(default_factory=list)
    permissions: Optional[str] = None  # view | edit | comment


class UniversalDocumentEmbeddingsState(BaseModel):
    processed: bool = False
    chunks: int = 0
    algorithm: Optional[str] = None


class UniversalDocumentStructure(BaseModel):
    tables: int = 0
    images: int = 0
    sections: List[str] = Field(default_factory=list)


class UniversalDocumentRelationships(BaseModel):
    linked_documents: List[str] = Field(default_factory=list)
    references: List[str] = Field(default_factory=list)


class UniversalDocument(BaseModel):
    type: Literal["document"] = "document"

    id: Optional[str] = None           # ID interno Temporae (UUID en string)
    external_id: str                   # ID en la app externa
    source: str                        # drive | notion | confluence | sharepoint | uploaded | other

    title: Optional[str] = None
    filename: Optional[str] = None
    extension: Optional[str] = None
    content_type: Optional[str] = None  # pdf | doc | slide | page | note

    text: str = ""                     # texto limpio para IA

    page_count: int = 0
    word_count: int = 0
    language: Optional[str] = None

    location: UniversalDocumentLocation = Field(default_factory=UniversalDocumentLocation)
    ownership: UniversalDocumentOwnership = Field(default_factory=UniversalDocumentOwnership)
    embeddings: UniversalDocumentEmbeddingsState = Field(default_factory=UniversalDocumentEmbeddingsState)
    structure: UniversalDocumentStructure = Field(default_factory=UniversalDocumentStructure)
    relationships: UniversalDocumentRelationships = Field(default_factory=UniversalDocumentRelationships)

    tenant_id: UUID
    status_general: Optional[str] = None  # active | archived | deleted

    extra: Dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# B. MESSAGE
# ---------------------------------------------------------------------------


class UniversalMessageChannel(BaseModel):
    type: Optional[str] = None  # dm | group | channel | team
    id: Optional[str] = None
    name: Optional[str] = None
    is_private: Optional[bool] = None
    participants: List[str] = Field(default_factory=list)


class UniversalMessageConversation(BaseModel):
    thread_id: Optional[str] = None
    is_thread_reply: bool = False
    parent_message_id: Optional[str] = None


class UniversalMessageAttachment(BaseModel):
    name: Optional[str] = None
    type: Optional[str] = None
    size: Optional[int] = None
    external_url: Optional[str] = None
    content_markdown: Optional[str] = None  # Contenido extraído en formato markdown


class UniversalMessageEmbeddingsState(BaseModel):
    processed: bool = False
    algorithm: Optional[str] = None
    chunk_count: int = 0


class UniversalMessage(BaseModel):
    type: Literal["message"] = "message"

    id: Optional[str] = None
    external_id: str
    source: str  # gmail | outlook | slack | teams | whatsapp | crm_chat | other

    timestamp: Optional[datetime] = None
    sender: Optional[str] = None
    text: str = ""

    recipients: List[str] = Field(default_factory=list)
    cc: List[str] = Field(default_factory=list)
    bcc: List[str] = Field(default_factory=list)

    subject: Optional[str] = None

    channel: UniversalMessageChannel = Field(default_factory=UniversalMessageChannel)
    conversation: UniversalMessageConversation = Field(default_factory=UniversalMessageConversation)

    mentions: List[str] = Field(default_factory=list)
    reactions: List[str] = Field(default_factory=list)

    attachments: List[UniversalMessageAttachment] = Field(default_factory=list)

    embeddings: UniversalMessageEmbeddingsState = Field(default_factory=UniversalMessageEmbeddingsState)

    tenant_id: UUID
    status_general: Optional[str] = None

    extra: Dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# C. RECORD
# ---------------------------------------------------------------------------


class UniversalRecordTimestamps(BaseModel):
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    deadline: Optional[datetime] = None


class UniversalRecordProperties(BaseModel):
    amount: Optional[float] = None
    customer: Optional[str] = None
    project: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    custom: Dict[str, Any] = Field(default_factory=dict)


class UniversalRecordEmbeddingsState(BaseModel):
    processed: bool = False
    algorithm: Optional[str] = None
    chunk_count: int = 0


class UniversalRecord(BaseModel):
    type: Literal["record"] = "record"

    id: Optional[str] = None
    external_id: str
    source: str  # hubspot | salesforce | jira | asana | trello | notion_db | custom

    entity: str  # deal | task | ticket | contact | project | invoice | other

    title: Optional[str] = None
    description: str = ""
    status: Optional[str] = None
    stage: Optional[str] = None
    priority: Optional[str] = None

    owner: Optional[str] = None
    assignees: List[str] = Field(default_factory=list)

    timestamps: UniversalRecordTimestamps = Field(default_factory=UniversalRecordTimestamps)
    properties: UniversalRecordProperties = Field(default_factory=UniversalRecordProperties)

    related_records: List[str] = Field(default_factory=list)
    related_documents: List[str] = Field(default_factory=list)
    related_messages: List[str] = Field(default_factory=list)

    embeddings: UniversalRecordEmbeddingsState = Field(default_factory=UniversalRecordEmbeddingsState)

    tenant_id: UUID
    status_general: Optional[str] = None

    extra: Dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# D. EVENT
# ---------------------------------------------------------------------------


class UniversalEventParticipant(BaseModel):
    email: str
    role: Optional[str] = None  # organizer | required | optional
    response: Optional[str] = None  # accepted | declined | tentative | none


class UniversalEventTimestamps(BaseModel):
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    cancelled_at: Optional[datetime] = None


class UniversalEvent(BaseModel):
    type: Literal["event"] = "event"

    id: Optional[str] = None
    external_id: str
    source: str  # google_calendar | outlook | calendly | crm | custom

    title: Optional[str] = None
    description: Optional[str] = None

    start_at: datetime
    end_at: datetime
    all_day: bool = False

    participants: List[UniversalEventParticipant] = Field(default_factory=list)

    location: Optional[str] = None
    meeting_url: Optional[str] = None

    recurrence: Optional[str] = None

    timestamps: UniversalEventTimestamps = Field(default_factory=UniversalEventTimestamps)

    related_records: List[str] = Field(default_factory=list)
    related_documents: List[str] = Field(default_factory=list)
    related_messages: List[str] = Field(default_factory=list)

    calendar: Optional[str] = None
    color: Optional[str] = None

    tenant_id: UUID
    status_general: Optional[str] = None

    extra: Dict[str, Any] = Field(default_factory=dict)
