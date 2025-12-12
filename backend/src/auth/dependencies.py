"""Authentication dependencies."""
from typing import Optional
from fastapi import Depends, HTTPException, status, Header
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import uuid
import logging

from backend.src.database.connection import get_db
from backend.src.database.models import User, Tenant
from backend.src.auth.jwt import verify_token, security, HTTPAuthorizationCredentials

logger = logging.getLogger(__name__)


async def get_current_user_optional(
    authorization: Optional[str] = Header(None),
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: AsyncSession = Depends(get_db)
) -> Optional[User]:
    """
    Obtener usuario actual opcional (no lanza excepción si no hay token).
    
    Útil para endpoints que pueden funcionar con o sin autenticación.
    
    Returns:
        User si está autenticado, None si no
    """
    # Intentar obtener token del header Authorization
    token = None
    if authorization and authorization.startswith("Bearer "):
        token = authorization.replace("Bearer ", "").strip()
    elif credentials:
        token = credentials.credentials
    
    if not token:
        return None
    
    try:
        payload = verify_token(token)
        user_id = payload.get("sub") or payload.get("user_id")
        
        if not user_id:
            return None
        
        try:
            user_uuid = uuid.UUID(user_id)
        except ValueError:
            logger.warning(f"Invalid user ID format in token: {user_id}")
            return None
        
        result = await db.execute(
            select(User).where(User.id == user_uuid).limit(1)
        )
        user = result.scalar_one_or_none()
        
        if user and user.is_active:
            return user
        
        return None
    except HTTPException:
        # Token inválido, pero no lanzar excepción (es opcional)
        return None
    except Exception as e:
        logger.warning(f"Error getting optional user: {e}")
        return None


async def get_current_user(
    authorization: Optional[str] = Header(None),
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    token: Optional[str] = None,  # ⚡ NUEVO: Token desde query parameter (para SSE/EventSource)
    db: AsyncSession = Depends(get_db)
) -> User:
    """
    Obtener usuario actual autenticado (requerido).
    
    Acepta token desde:
    1. Query parameter (para EventSource/SSE que no puede enviar headers)
    2. Header Authorization
    3. Bearer token scheme
    
    Lanza excepción si no hay token válido.
    
    Returns:
        User autenticado
    
    Raises:
        HTTPException: Si no hay token o es inválido
    """
    # Intentar obtener token en este orden de prioridad:
    # 1. Query parameter (para SSE)
    # 2. Header Authorization
    # 3. Bearer token scheme
    auth_token = None
    
    if token:
        # Token desde query parameter (SSE/EventSource)
        auth_token = token
        logger.debug("Token received from query parameter (SSE)")
    elif authorization and authorization.startswith("Bearer "):
        auth_token = authorization.replace("Bearer ", "").strip()
        logger.debug("Token received from Authorization header")
    elif credentials:
        auth_token = credentials.credentials
        logger.debug("Token received from Bearer scheme")
    
    if not auth_token:
        logger.warning("No authentication token provided")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    try:
        payload = verify_token(auth_token)
        user_id = payload.get("sub") or payload.get("user_id")
        tenant_id = payload.get("tenant_id")
        
        if not user_id:
            logger.warning("Token missing user_id")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token: missing user_id",
                headers={"WWW-Authenticate": "Bearer"},
            )
        
        try:
            user_uuid = uuid.UUID(user_id)
            tenant_uuid = uuid.UUID(tenant_id) if tenant_id else None
        except ValueError as e:
            logger.warning(f"Invalid UUID format in token: {e}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid user or tenant ID format"
            )
        
        # Buscar usuario
        query = select(User).where(User.id == user_uuid)
        if tenant_uuid:
            query = query.where(User.tenant_id == tenant_uuid)
        
        result = await db.execute(query.limit(1))
        user = result.scalar_one_or_none()
        
        if user is None:
            logger.warning(f"User not found: {user_id}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found",
            )
        
        if not user.is_active:
            logger.warning(f"User inactive: {user_id}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account is inactive",
            )
        
        return user
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting current user: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error authenticating user"
        )


async def get_current_user_or_test(
    authorization: Optional[str] = Header(None),
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Optional[AsyncSession] = Depends(get_db)
) -> Optional[User]:
    """
    Obtener usuario actual o fallback a test user (SOLO PARA DESARROLLO).
    
    ⚠️ DEPRECATED - NO USAR EN PRODUCCIÓN.
    ⚠️ Esta función está marcada como deprecated y solo debe usarse en desarrollo.
    ⚠️ En producción, usar siempre get_current_user.
    
    Returns:
        User autenticado o test user, o None si no hay conexión a BD
    """
    from backend.src.config import settings
    if settings.environment == "production":
        logger.warning("get_current_user_or_test called in production - this should not happen!")
        # En producción, forzar autenticación real
        return await get_current_user(authorization, credentials, db)
    from backend.src.config import settings
    
    # Si no hay conexión a BD, retornar None (el endpoint manejará el caso)
    if not db:
        logger.warning("No database connection available, skipping user authentication")
        return None
    
    # Intentar obtener usuario autenticado
    try:
        user = await get_current_user(authorization, credentials, db)
        if user:
            return user
    except HTTPException:
        pass  # Continuar con fallback
    except Exception as e:
        # Si hay error de conexión a BD, retornar None
        if "Connect call failed" in str(e) or "5432" in str(e) or "10061" in str(e):
            logger.warning(f"Database connection error, returning None: {e}")
            return None
        raise  # Re-lanzar otros errores
    
    # Fallback a test user (solo en desarrollo)
    if settings.environment == "production":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required in production"
        )
    
    logger.warning("Using test user fallback (development only)")
    
    try:
        # Buscar o crear test user
        result = await db.execute(
            select(User).where(User.email == "test@example.com").limit(1)
        )
        user = result.scalar_one_or_none()
        
        if not user:
            # Crear test user si no existe
            tenant_result = await db.execute(
                select(Tenant).where(Tenant.slug == "test-tenant").limit(1)
            )
            tenant = tenant_result.scalar_one_or_none()
            
            if not tenant:
                tenant = Tenant(
                    id=uuid.uuid4(),
                    name="Test Tenant",
                    slug="test-tenant",
                    settings={},
                    is_active=True
                )
                db.add(tenant)
                await db.commit()
                await db.refresh(tenant)
            
            user = User(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                email="test@example.com",
                name="Test User",
                is_active=True
            )
            db.add(user)
            await db.commit()
            await db.refresh(user)
            logger.info(f"Created test user: {user.id}")
        
        return user
    except Exception as e:
        # Si hay error de conexión a BD al crear usuario, retornar None
        if "Connect call failed" in str(e) or "5432" in str(e) or "10061" in str(e):
            logger.warning(f"Database connection error while creating test user, returning None: {e}")
            return None
        raise  # Re-lanzar otros errores


