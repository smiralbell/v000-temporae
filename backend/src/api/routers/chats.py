"""Chats router - Chat conversations and messages."""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc, delete
from datetime import datetime
from uuid import UUID
import uuid

from backend.src.auth.jwt import get_current_user
from backend.src.database.connection import get_db
from backend.src.database.models import User, Chat, ChatMessage

router = APIRouter()

MAX_CHATS_PER_USER = 100


class ChatCreateRequest(BaseModel):
    title: Optional[str] = None


class ChatMessageRequest(BaseModel):
    content: str
    metadata: Optional[Dict[str, Any]] = None


class ChatMessageResponse(BaseModel):
    id: str
    role: str
    content: str
    metadata: Dict[str, Any]
    created_at: datetime


class ChatResponse(BaseModel):
    id: str
    title: Optional[str]
    created_at: datetime
    updated_at: datetime
    message_count: int = 0


class ChatDetailResponse(BaseModel):
    id: str
    title: Optional[str]
    created_at: datetime
    updated_at: datetime
    messages: List[ChatMessageResponse]


@router.get("/", response_model=List[ChatResponse])
async def list_chats(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """List all chats for the current user, ordered by most recent."""
    result = await db.execute(
        select(Chat, func.count(ChatMessage.id).label('message_count'))
        .outerjoin(ChatMessage, Chat.id == ChatMessage.chat_id)
        .where(Chat.tenant_id == current_user.tenant_id)
        .where(Chat.user_id == current_user.id)
        .group_by(Chat.id)
        .order_by(desc(Chat.updated_at))
        .limit(MAX_CHATS_PER_USER)
    )
    
    chats = []
    for chat, message_count in result.all():
        chats.append({
            "id": str(chat.id),
            "title": chat.title,
            "created_at": chat.created_at,
            "updated_at": chat.updated_at,
            "message_count": message_count or 0
        })
    
    return chats


@router.post("/", response_model=ChatResponse)
async def create_chat(
    request: ChatCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Create a new chat."""
    import logging
    logger = logging.getLogger(__name__)
    
    try:
        logger.info(f"Creating chat for user {current_user.id}, tenant {current_user.tenant_id}")
        
        # Check if user has reached max chats limit
        try:
            chat_count = await db.scalar(
                select(func.count(Chat.id))
                .where(Chat.tenant_id == current_user.tenant_id)
                .where(Chat.user_id == current_user.id)
            ) or 0
            
            logger.info(f"Current chat count: {chat_count}")
            
            if chat_count >= MAX_CHATS_PER_USER:
                logger.info(f"Max chats reached ({chat_count}), deleting oldest chats")
                # Delete oldest chats to make room
                oldest_chats = await db.execute(
                    select(Chat.id)
                    .where(Chat.tenant_id == current_user.tenant_id)
                    .where(Chat.user_id == current_user.id)
                    .order_by(Chat.updated_at)
                    .limit(chat_count - MAX_CHATS_PER_USER + 1)
                )
                oldest_chat_ids = [str(row[0]) for row in oldest_chats.all()]
                
                if oldest_chat_ids:
                    await db.execute(
                        delete(Chat).where(Chat.id.in_([uuid.UUID(id) for id in oldest_chat_ids]))
                    )
                    await db.commit()
                    logger.info(f"Deleted {len(oldest_chat_ids)} oldest chats")
        except Exception as e:
            logger.error(f"Error checking/deleting old chats: {e}", exc_info=True)
            # Continue anyway
        
        # Create new chat
        logger.info("Creating new chat instance")
        logger.info(f"User ID: {current_user.id}, Tenant ID: {current_user.tenant_id}")
        logger.info(f"Request title: {request.title}")
        
        try:
            # Verificar que tenant_id y user_id son UUIDs válidos
            if not current_user.tenant_id:
                raise ValueError("tenant_id is None")
            if not current_user.id:
                raise ValueError("user_id is None")
            
            chat = Chat(
                id=uuid.uuid4(),  # Generar ID explícitamente
                tenant_id=current_user.tenant_id,
                user_id=current_user.id,
                title=request.title if request.title else None  # Asegurar que None si está vacío
            )
            logger.info(f"Chat object created: id={chat.id}, tenant_id={chat.tenant_id}, user_id={chat.user_id}")
            
            db.add(chat)
            logger.info("Chat added to session")
            
            logger.info("Committing chat to database")
            await db.commit()
            logger.info("Commit successful")
            
            await db.refresh(chat)
            logger.info(f"Chat created successfully: {chat.id}")
        except Exception as create_error:
            logger.error(f"Error creating chat instance: {create_error}", exc_info=True)
            import traceback
            logger.error(f"Traceback: {traceback.format_exc()}")
            await db.rollback()
            raise
        
        return {
            "id": str(chat.id),
            "title": chat.title,
            "created_at": chat.created_at,
            "updated_at": chat.updated_at,
            "message_count": 0
        }
    except HTTPException:
        raise
    except Exception as e:
        import traceback
        error_trace = traceback.format_exc()
        logger.error(f"Error creating chat: {e}", exc_info=True)
        logger.error(f"Full traceback: {error_trace}")
        await db.rollback()
        
        # Proporcionar mensaje de error más detallado
        error_detail = str(e)
        if "relation" in error_detail.lower() and "does not exist" in error_detail.lower():
            error_detail = "Las tablas de chat no existen. Ejecuta: cd backend && py -m alembic upgrade head"
        elif "foreign key" in error_detail.lower():
            error_detail = f"Error de clave foránea: {error_detail}. Verifica que el usuario y tenant existan."
        
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error creating chat: {error_detail}"
        )


@router.get("/{chat_id}", response_model=ChatDetailResponse)
async def get_chat(
    chat_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get a specific chat with all its messages."""
    try:
        try:
            chat_uuid = UUID(chat_id)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid chat ID format"
            )
        
        chat = await db.scalar(
            select(Chat)
            .where(Chat.id == chat_uuid)
            .where(Chat.tenant_id == current_user.tenant_id)
            .where(Chat.user_id == current_user.id)
        )
        
        if not chat:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found")
        
        messages_result = await db.execute(
            select(ChatMessage)
            .where(ChatMessage.chat_id == chat_uuid)
            .order_by(ChatMessage.created_at)
        )
        messages = messages_result.scalars().all()
        
        return {
            "id": str(chat.id),
            "title": chat.title,
            "created_at": chat.created_at,
            "updated_at": chat.updated_at,
            "messages": [
                {
                    "id": str(msg.id),
                    "role": msg.role,
                    "content": msg.content,
                    "metadata": msg.metadata_ or {},
                    "created_at": msg.created_at
                }
                for msg in messages
            ]
        }
    except HTTPException:
        raise
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        logger.error(f"Error getting chat {chat_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error getting chat: {str(e)}"
        )


@router.post("/{chat_id}/messages", response_model=ChatMessageResponse)
async def add_message(
    chat_id: str,
    request: ChatMessageRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Add a message to a chat."""
    try:
        try:
            chat_uuid = UUID(chat_id)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid chat ID format"
            )
        
        chat = await db.scalar(
            select(Chat)
            .where(Chat.id == chat_uuid)
            .where(Chat.tenant_id == current_user.tenant_id)
            .where(Chat.user_id == current_user.id)
        )
        
        if not chat:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found")
        
        # Auto-generate title from first user message if not set
        if not chat.title and request.content:
            # Use first 50 chars of first message as title
            chat.title = request.content[:50] + ("..." if len(request.content) > 50 else "")
            chat.updated_at = datetime.utcnow()
        
        message = ChatMessage(
            id=uuid.uuid4(),  # Generar ID explícitamente
            chat_id=chat.id,
            tenant_id=current_user.tenant_id,
            user_id=current_user.id,
            role="user",
            content=request.content,
            metadata_=request.metadata or {}
        )
        db.add(message)
        
        # Update chat's updated_at
        chat.updated_at = datetime.utcnow()
        
        await db.commit()
        await db.refresh(message)
        
        return {
            "id": str(message.id),
            "role": message.role,
            "content": message.content,
            "metadata": message.metadata_ or {},
            "created_at": message.created_at
        }
    except HTTPException:
        raise
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        logger.error(f"Error adding message to chat {chat_id}: {e}", exc_info=True)
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error adding message: {str(e)}"
        )


@router.post("/{chat_id}/messages/assistant", response_model=ChatMessageResponse)
async def add_assistant_message(
    chat_id: str,
    request: ChatMessageRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Add an assistant message to a chat."""
    try:
        try:
            chat_uuid = UUID(chat_id)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid chat ID format"
            )
        
        chat = await db.scalar(
            select(Chat)
            .where(Chat.id == chat_uuid)
            .where(Chat.tenant_id == current_user.tenant_id)
            .where(Chat.user_id == current_user.id)
        )
        
        if not chat:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found")
        
        message = ChatMessage(
            id=uuid.uuid4(),  # Generar ID explícitamente
            chat_id=chat.id,
            tenant_id=current_user.tenant_id,
            user_id=current_user.id,
            role="assistant",
            content=request.content,
            metadata_=request.metadata or {}
        )
        db.add(message)
        
        # Update chat's updated_at
        chat.updated_at = datetime.utcnow()
        
        await db.commit()
        await db.refresh(message)
        
        return {
            "id": str(message.id),
            "role": message.role,
            "content": message.content,
            "metadata": message.metadata_ or {},
            "created_at": message.created_at
        }
    except HTTPException:
        raise
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        logger.error(f"Error adding assistant message to chat {chat_id}: {e}", exc_info=True)
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error adding assistant message: {str(e)}"
        )


@router.delete("/{chat_id}")
async def delete_chat(
    chat_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Delete a chat and all its messages."""
    chat = await db.scalar(
        select(Chat)
        .where(Chat.id == chat_id)
        .where(Chat.tenant_id == current_user.tenant_id)
        .where(Chat.user_id == current_user.id)
    )
    
    if not chat:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found")
    
    await db.delete(chat)
    await db.commit()
    
    return {"message": "Chat deleted successfully"}


@router.patch("/{chat_id}/title")
async def update_chat_title(
    chat_id: str,
    title: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Update chat title."""
    chat = await db.scalar(
        select(Chat)
        .where(Chat.id == chat_id)
        .where(Chat.tenant_id == current_user.tenant_id)
        .where(Chat.user_id == current_user.id)
    )
    
    if not chat:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found")
    
    chat.title = title
    chat.updated_at = datetime.utcnow()
    await db.commit()
    
    return {"message": "Title updated successfully"}

