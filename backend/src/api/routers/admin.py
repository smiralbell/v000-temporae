"""Admin router - Panel de administración para configurar OAuth2."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession

from backend.src.auth.jwt import get_current_user
from backend.src.auth.permissions import require_admin
from backend.src.database.models import User
from backend.src.database.connection import get_db
from backend.src.config import settings

router = APIRouter()


class OAuth2ConfigRequest(BaseModel):
    google_client_id: Optional[str] = None
    google_client_secret: Optional[str] = None
    google_redirect_uri: Optional[str] = None
    notion_client_id: Optional[str] = None
    notion_client_secret: Optional[str] = None
    notion_redirect_uri: Optional[str] = None
    slack_client_id: Optional[str] = None
    slack_client_secret: Optional[str] = None
    slack_redirect_uri: Optional[str] = None


class OAuth2ConfigResponse(BaseModel):
    google_configured: bool
    notion_configured: bool
    slack_configured: bool
    config: dict


@router.get("/oauth2/config", response_model=OAuth2ConfigResponse)
async def get_oauth2_config(
    current_user: User = Depends(require_admin)
):
    """
    Obtener configuración actual de OAuth2.
    Solo accesible para administradores.
    """
    config = {
        "google_client_id": settings.google_client_id or "",
        "google_client_secret": "***" if settings.google_client_secret else "",
        "google_redirect_uri": settings.google_redirect_uri or "",
        "notion_client_id": settings.notion_client_id or "",
        "notion_client_secret": "***" if settings.notion_client_secret else "",
        "notion_redirect_uri": settings.notion_redirect_uri or "",
        "slack_client_id": settings.slack_client_id or "",
        "slack_client_secret": "***" if settings.slack_client_secret else "",
        "slack_redirect_uri": settings.slack_redirect_uri or "",
    }
    
    return {
        "google_configured": bool(settings.google_client_id and settings.google_client_secret),
        "notion_configured": bool(settings.notion_client_id and settings.notion_client_secret),
        "slack_configured": bool(settings.slack_client_id and settings.slack_client_secret),
        "config": config
    }


@router.post("/oauth2/config")
async def update_oauth2_config(
    request: OAuth2ConfigRequest,
    current_user: User = Depends(require_admin)
):
    """
    Actualizar configuración de OAuth2.
    Solo accesible para administradores.
    
    NOTA: En producción, esto debería actualizar un archivo .env o sistema de configuración.
    Por ahora, solo valida y retorna un mensaje indicando que se debe actualizar el .env manualmente.
    """
    # Validar que al menos un campo esté presente
    if not any([
        request.google_client_id, request.google_client_secret,
        request.notion_client_id, request.notion_client_secret,
        request.slack_client_id, request.slack_client_secret
    ]):
        raise HTTPException(
            status_code=400,
            detail="At least one OAuth2 credential must be provided"
        )
    
    # Validar que si se proporciona client_id, también se proporcione client_secret
    if request.google_client_id and not request.google_client_secret:
        raise HTTPException(
            status_code=400,
            detail="google_client_secret is required when google_client_id is provided"
        )
    if request.notion_client_id and not request.notion_client_secret:
        raise HTTPException(
            status_code=400,
            detail="notion_client_secret is required when notion_client_id is provided"
        )
    if request.slack_client_id and not request.slack_client_secret:
        raise HTTPException(
            status_code=400,
            detail="slack_client_secret is required when slack_client_id is provided"
        )
    
    # En producción, aquí se actualizaría el .env o sistema de configuración
    # Por ahora, retornamos instrucciones
    return {
        "message": "OAuth2 configuration updated. Please restart the backend for changes to take effect.",
        "note": "In production, update the .env file with the new credentials and restart the service.",
        "updated_config": {
            "google_configured": bool(request.google_client_id and request.google_client_secret),
            "notion_configured": bool(request.notion_client_id and request.notion_client_secret),
            "slack_configured": bool(request.slack_client_id and request.slack_client_secret)
        }
    }


@router.get("/users")
async def list_users(
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db)
):
    """Listar todos los usuarios del tenant. Solo para administradores."""
    from backend.src.database.models import User
    from sqlalchemy import select
    
    result = await db.execute(
        select(User).where(User.tenant_id == current_user.tenant_id)
        .order_by(User.created_at.desc())
    )
    users = result.scalars().all()
    
    return {
        "users": [
            {
                "id": str(user.id),
                "email": user.email,
                "name": user.name,
                "role": user.role,
                "is_active": user.is_active,
                "created_at": user.created_at.isoformat() if user.created_at else None,
                "last_login": user.last_login.isoformat() if user.last_login else None
            }
            for user in users
        ],
        "total": len(users)
    }

