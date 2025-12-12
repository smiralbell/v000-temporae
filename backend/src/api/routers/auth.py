"""Authentication router - Login, Signup, JWT tokens."""
from fastapi import APIRouter, Depends, HTTPException, status, Query
from fastapi.responses import RedirectResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
import bcrypt
from datetime import datetime
import uuid
from urllib.parse import urlencode
import httpx

from backend.src.database.connection import get_db
from backend.src.database.models import User, Tenant
from backend.src.auth.jwt import create_access_token, verify_token
from backend.src.config import settings
import secrets

router = APIRouter()
security = HTTPBearer()

def hash_password(password: str) -> str:
    """Hash password usando bcrypt directamente."""
    password_bytes = password.encode('utf-8')
    # Bcrypt tiene límite de 72 bytes
    if len(password_bytes) > 72:
        password_bytes = password_bytes[:72]
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password_bytes, salt)
    return hashed.decode('utf-8')

def verify_password(password: str, hashed: str) -> bool:
    """Verificar password."""
    password_bytes = password.encode('utf-8')
    if len(password_bytes) > 72:
        password_bytes = password_bytes[:72]
    try:
        return bcrypt.checkpw(password_bytes, hashed.encode('utf-8'))
    except Exception:
        return False


class SignupRequest(BaseModel):
    email: EmailStr
    password: str
    name: str
    tenant_name: str  # Nombre de la empresa/organización


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserInfo(BaseModel):
    id: str
    email: str
    name: str
    role: str
    tenant_id: str
    tenant_name: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserInfo


@router.post("/signup", response_model=TokenResponse)
async def signup(
    request: SignupRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Registrar nuevo usuario y tenant.
    
    Si es el primer usuario, se crea como admin.
    Si ya existe un tenant, se crea como usuario normal.
    """
    # Verificar si el email ya existe
    result = await db.execute(
        select(User).where(User.email == request.email.lower())
    )
    existing_user = result.scalar_one_or_none()
    
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )
    
    # Verificar si ya existe un tenant con ese nombre
    tenant_result = await db.execute(
        select(Tenant).where(Tenant.name == request.tenant_name)
    )
    existing_tenant = tenant_result.scalar_one_or_none()
    
    # Crear o obtener tenant
    if existing_tenant:
        tenant = existing_tenant
    else:
        # Crear nuevo tenant
        tenant = Tenant(
            id=uuid.uuid4(),
            name=request.tenant_name,
            slug=request.tenant_name.lower().replace(" ", "-")[:50]
        )
        db.add(tenant)
        await db.flush()
    
    # Verificar si hay usuarios en el sistema (para determinar si es el primer usuario)
    from sqlalchemy import func
    user_count_result = await db.execute(
        select(func.count(User.id))
    )
    user_count = user_count_result.scalar() or 0
    
    # Solo el primer usuario del sistema puede ser admin
    # Todos los demás usuarios serán "user" por defecto
    if user_count == 0:
        user_role = "admin"  # Primer usuario del sistema es admin
    else:
        user_role = "user"  # Todos los demás usuarios son "user"
    
    # Crear usuario
    password_hash = hash_password(request.password)
    user = User(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        email=request.email.lower(),
        name=request.name,
        password_hash=password_hash,
        role=user_role,
        is_active=True
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    
    # Generar token
    access_token = create_access_token(
        data={
            "sub": str(user.id),
            "tenant_id": str(user.tenant_id),
            "email": user.email,
            "role": user.role
        }
    )
    
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": str(user.id),
            "email": user.email,
            "name": user.name,
            "role": user.role,
            "tenant_id": str(user.tenant_id),
            "tenant_name": tenant.name
        }
    }


@router.post("/login", response_model=TokenResponse)
async def login(
    request: LoginRequest,
    db: AsyncSession = Depends(get_db)
):
    """Iniciar sesión con email y contraseña."""
    import logging
    import asyncio
    logger = logging.getLogger(__name__)
    
    try:
        logger.info(f"Login attempt for email: {request.email}")
        
        # Intentar buscar usuario con timeout
        try:
            # Usar asyncio.wait_for para timeout en la consulta
            result = await asyncio.wait_for(
                db.execute(
                    select(User, Tenant).join(Tenant).where(User.email == request.email.lower())
                ),
                timeout=5.0  # 5 segundos timeout
            )
            row = result.first()
        except asyncio.TimeoutError:
            logger.error("Database connection timeout during login")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="El servidor de base de datos no responde. Por favor, verifica que PostgreSQL esté corriendo e intenta de nuevo."
            )
        except Exception as db_error:
            error_str = str(db_error)
            # Detectar errores de conexión a PostgreSQL
            if "Connect call failed" in error_str or "5432" in error_str or "10061" in error_str:
                logger.error(f"PostgreSQL connection error: {db_error}")
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="No se puede conectar a la base de datos. Por favor, verifica que PostgreSQL esté corriendo en el puerto 5432."
                )
            raise  # Re-lanzar otros errores
        
        logger.info(f"User lookup result: {'found' if row else 'not found'}")
        
        if not row:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password"
            )
        
        user, tenant = row
        
        # Verificar contraseña
        if not user.password_hash:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password"
            )
        
        if not verify_password(request.password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password"
            )
        
        # Verificar que el usuario esté activo
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User account is inactive"
            )
        
        # Actualizar último login
        try:
            user.last_login = datetime.utcnow()
            await asyncio.wait_for(db.commit(), timeout=2.0)
        except asyncio.TimeoutError:
            logger.warning("Timeout updating last_login, but continuing with login")
        except Exception:
            logger.warning("Error updating last_login, but continuing with login")
        
        # Generar token
        access_token = create_access_token(
            data={
                "sub": str(user.id),
                "tenant_id": str(user.tenant_id),
                "email": user.email,
                "role": user.role
            }
        )
        
        return {
            "access_token": access_token,
            "token_type": "bearer",
            "user": {
                "id": str(user.id),
                "email": user.email,
                "name": user.name,
                "role": user.role,
                "tenant_id": str(user.tenant_id),
                "tenant_name": tenant.name
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        error_str = str(e)
        # Detectar errores de conexión a BD
        if "Connect call failed" in error_str or "5432" in error_str or "10061" in error_str:
            logger.error(f"Database connection error during login: {e}")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="No se puede conectar a la base de datos. Por favor, verifica que PostgreSQL esté corriendo."
            )
        logger.error(f"Unexpected error during login: {e}", exc_info=True)
        # No exponer detalles del error en producción
        from backend.src.config import settings
        if settings.environment == "production":
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="An error occurred during login. Please try again later."
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Error durante el login: {str(e)}"
            )


@router.get("/me")
async def get_current_user_info(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db)
):
    """Obtener información del usuario actual."""
    try:
        token = credentials.credentials
        payload = verify_token(token)
        
        user_id = payload.get("sub")
        tenant_id = payload.get("tenant_id")
        
        if not user_id or not tenant_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token payload"
            )
        
        # Convertir strings a UUID
        from uuid import UUID
        try:
            user_uuid = UUID(user_id)
            tenant_uuid = UUID(tenant_id)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid user or tenant ID format"
            )
        
        result = await db.execute(
            select(User, Tenant).join(Tenant).where(
                User.id == user_uuid,
                User.tenant_id == tenant_uuid
            )
        )
        row = result.first()
        
        if not row:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found"
            )
        
        user, tenant = row
        
        return {
            "id": str(user.id),
            "email": user.email,
            "name": user.name,
            "role": user.role,
            "tenant_id": str(user.tenant_id),
            "tenant_name": tenant.name,
            "is_active": user.is_active
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error getting user info: {str(e)}"
        )


@router.get("/google")
async def google_auth():
    """
    Iniciar autenticación con Google OAuth2.
    Redirige al usuario a Google para autorizar.
    """
    if not settings.google_client_id or not settings.google_client_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google OAuth no está configurado. Contacta al administrador."
        )
    
    # Generar state token para seguridad (usar un tenant temporal para auth)
    # En producción, esto debería ser más específico
    state = secrets.token_urlsafe(32)
    
    # URL de callback para autenticación (diferente a la de conectores)
    redirect_uri = settings.google_redirect_uri or "http://localhost:8000/auth/google/callback"
    # Si el redirect_uri es para conectores, usar uno específico para auth
    if "/connectors/callback" in redirect_uri:
        redirect_uri = redirect_uri.replace("/connectors/callback", "/auth/google/callback")
    
    params = {
        'client_id': settings.google_client_id,
        'redirect_uri': redirect_uri,
        'response_type': 'code',
        'scope': 'openid email profile',
        'access_type': 'online',
        'prompt': 'select_account',
        'state': state
    }
    
    auth_url = f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}"
    
    return {"auth_url": auth_url, "state": state}


@router.get("/google/callback")
async def google_auth_callback(
    code: str = Query(..., description="Código de autorización OAuth2"),
    state: str = Query(..., description="State token para validación CSRF"),
    db: AsyncSession = Depends(get_db)
):
    """
    Callback de autenticación con Google.
    Intercambia el código por tokens, obtiene información del usuario,
    y crea/autentica al usuario en el sistema.
    """
    if not code:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Código de autorización requerido"
        )
    
    if not settings.google_client_id or not settings.google_client_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google OAuth no está configurado"
        )
    
    redirect_uri = settings.google_redirect_uri or "http://localhost:8000/auth/google/callback"
    if "/connectors/callback" in redirect_uri:
        redirect_uri = redirect_uri.replace("/connectors/callback", "/auth/google/callback")
    
    try:
        # Intercambiar código por tokens
        async with httpx.AsyncClient() as client:
            token_response = await client.post(
                'https://oauth2.googleapis.com/token',
                data={
                    'code': code,
                    'client_id': settings.google_client_id,
                    'client_secret': settings.google_client_secret,
                    'redirect_uri': redirect_uri,
                    'grant_type': 'authorization_code'
                }
            )
            token_response.raise_for_status()
            tokens = token_response.json()
        
        access_token = tokens.get('access_token')
        if not access_token:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No se pudo obtener access token de Google"
            )
        
        # Obtener información del usuario de Google
        async with httpx.AsyncClient() as client:
            user_info_response = await client.get(
                'https://www.googleapis.com/oauth2/v2/userinfo',
                headers={'Authorization': f'Bearer {access_token}'}
            )
            user_info_response.raise_for_status()
            google_user = user_info_response.json()
        
        email = google_user.get('email', '').lower()
        name = google_user.get('name', google_user.get('given_name', 'Usuario'))
        google_id = google_user.get('id')
        
        if not email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No se pudo obtener el email de Google"
            )
        
        # Buscar usuario existente
        result = await db.execute(
            select(User, Tenant).join(Tenant).where(User.email == email)
        )
        row = result.first()
        
        if row:
            # Usuario existe, autenticar
            user, tenant = row
            if not user.is_active:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="User account is inactive"
                )
            
            # Actualizar información si es necesario
            if not user.oauth_provider:
                user.oauth_provider = 'google'
                user.oauth_id = google_id
            user.last_login = datetime.utcnow()
            await db.commit()
        else:
            # Usuario no existe, crear nuevo
            # Verificar si hay usuarios en el sistema
            user_count_result = await db.execute(
                select(func.count(User.id))
            )
            user_count = user_count_result.scalar() or 0
            
            # Crear tenant por defecto o usar uno existente
            tenant_result = await db.execute(
                select(Tenant).where(Tenant.name == "Default Tenant").limit(1)
            )
            tenant = tenant_result.scalar_one_or_none()
            
            if not tenant:
                tenant = Tenant(
                    id=uuid.uuid4(),
                    name="Default Tenant",
                    slug="default-tenant"
                )
                db.add(tenant)
                await db.flush()
            
            # Determinar rol
            user_role = "admin" if user_count == 0 else "user"
            
            # Crear usuario
            user = User(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                email=email,
                name=name,
                password_hash=None,  # Sin contraseña para OAuth
                oauth_provider='google',
                oauth_id=google_id,
                role=user_role,
                is_active=True
            )
            db.add(user)
            await db.commit()
            await db.refresh(user)
        
        # Generar token JWT
        jwt_token = create_access_token(
            data={
                "sub": str(user.id),
                "tenant_id": str(user.tenant_id),
                "email": user.email,
                "role": user.role
            }
        )
        
        # Redirigir al frontend con el token en la URL
        # El frontend capturará el token y autenticará al usuario
        import json
        from urllib.parse import quote
        
        frontend_url = "http://localhost:5173"  # En producción, usar variable de entorno
        user_data = {
            'id': str(user.id),
            'email': user.email,
            'name': user.name,
            'role': user.role,
            'tenant_id': str(user.tenant_id),
            'tenant_name': tenant.name
        }
        user_json = json.dumps(user_data)
        redirect_url = f"{frontend_url}/?token={quote(jwt_token)}&user={quote(user_json)}"
        
        return RedirectResponse(url=redirect_url)
        
    except httpx.HTTPStatusError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Error en autenticación con Google: {e.response.text}"
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error procesando autenticación: {str(e)}"
        )

