"""Connectors router."""
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse, JSONResponse
from pydantic import BaseModel
from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import uuid

from backend.src.auth.jwt import get_current_user
from backend.src.database.models import User, Connector
from backend.src.database.connection import get_db
from backend.src.connectors.factory import get_connector, get_available_connector_types
from backend.src.auth.oauth_state import generate_state_token, consume_state_token
from backend.src.auth.token_encryption import encrypt_token

router = APIRouter()


class InstallConnectorRequest(BaseModel):
    type: str  # 'google_drive', 'notion', 'slack', 'file'
    tenant_id: Optional[str] = None  # Opcional, se usa el del usuario autenticado si no se proporciona
    config: dict = {}


class InstallConnectorResponse(BaseModel):
    connector_id: str
    oauth_url: Optional[str] = None
    state: Optional[str] = None


@router.post("/install", response_model=InstallConnectorResponse)
async def install_connector(
    request: InstallConnectorRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Instalar un conector (inicia flujo OAuth2).
    
    Para conectores que requieren OAuth2 (Google Drive, Notion, Slack):
    - Crea registro de conector en BD
    - Genera URL OAuth2
    - Retorna connector_id y oauth_url para redirigir al usuario
    
    Para conectores sin OAuth2 (file):
    - Crea registro y lo activa directamente
    """
    # Validar tipo de conector
    available_types = get_available_connector_types()
    if request.type not in available_types:
        raise HTTPException(
            status_code=400,
            detail=f"Tipo de conector inválido: {request.type}. Tipos disponibles: {', '.join(available_types)}"
        )
    
    # Verificar que las credenciales OAuth2 estén configuradas (si es necesario)
    if request.type != 'file':
        connector_instance = get_connector(
            request.type,
            str(current_user.tenant_id),
            "temp",  # ID temporal para verificar
            {}
        )
        
        # Verificar credenciales según el tipo
        if request.type == 'google_drive':
            if not connector_instance.client_id or not connector_instance.client_secret:
                raise HTTPException(
                    status_code=400,
                    detail="Las credenciales de Google Drive no están configuradas. El administrador debe configurar GOOGLE_CLIENT_ID y GOOGLE_CLIENT_SECRET en el archivo .env. Ver CONFIGURACION_OAUTH2.md para más información."
                )
        elif request.type == 'notion':
            if not connector_instance.client_id or not connector_instance.client_secret:
                raise HTTPException(
                    status_code=400,
                    detail="Las credenciales de Notion no están configuradas. El administrador debe configurar NOTION_CLIENT_ID y NOTION_CLIENT_SECRET en el archivo .env. Ver CONFIGURACION_OAUTH2.md para más información."
                )
        elif request.type == 'slack':
            if not connector_instance.client_id or not connector_instance.client_secret:
                raise HTTPException(
                    status_code=400,
                    detail="Las credenciales de Slack no están configuradas. El administrador debe configurar SLACK_CLIENT_ID y SLACK_CLIENT_SECRET en el archivo .env. Ver CONFIGURACION_OAUTH2.md para más información."
                )
    
    # Verificar si ya existe un conector de este tipo para el tenant
    existing_result = await db.execute(
        select(Connector).where(
            Connector.tenant_id == current_user.tenant_id,
            Connector.type == request.type,
            Connector.is_active == True
        )
    )
    existing = existing_result.scalar_one_or_none()
    
    if existing:
        # Si ya existe y está activo, retornar info existente
        return {
            'connector_id': str(existing.id),
            'oauth_url': None,
            'state': None,
            'message': f'Conector {request.type} ya está instalado y activo'
        }
    
    # Crear nuevo conector
    connector = Connector(
        id=uuid.uuid4(),
        tenant_id=current_user.tenant_id,
        type=request.type,
        name=f"{request.type.replace('_', ' ').title()} Connector",
        config=request.config or {},
        is_active=False  # No activo hasta completar OAuth
    )
    db.add(connector)
    await db.commit()
    await db.refresh(connector)
    
    # Si es conector 'file', activarlo directamente (no requiere OAuth)
    if request.type == 'file':
        connector.is_active = True
        await db.commit()
        return {
            'connector_id': str(connector.id),
            'oauth_url': None,
            'state': None,
            'message': 'Conector file instalado correctamente (no requiere OAuth)'
        }
    
    # Para otros conectores, generar URL OAuth2
    try:
        connector_instance = get_connector(
            request.type,
            str(current_user.tenant_id),
            str(connector.id),
            connector.config
        )
        
        # Generar state token para seguridad CSRF
        state = generate_state_token(
            connector_id=str(connector.id),
            tenant_id=str(current_user.tenant_id),
            expires_in=600  # 10 minutos
        )
        
        # Guardar state en config del conector
        connector.config['oauth_state'] = state
        await db.commit()
        
        # Generar URL OAuth2
        oauth_url = await connector_instance.get_oauth_url()
        
        # Agregar state a la URL si no está incluido
        if 'state=' not in oauth_url:
            from urllib.parse import urlencode
            separator = '&' if '?' in oauth_url else '?'
            oauth_url = f"{oauth_url}{separator}state={state}"
        
        return {
            'connector_id': str(connector.id),
            'oauth_url': oauth_url,
            'state': state,
            'message': f'Conector {request.type} creado. Redirige al usuario a oauth_url para autorizar.'
        }
        
    except Exception as e:
        # Si hay error, eliminar conector creado
        await db.delete(connector)
        await db.commit()
        raise HTTPException(
            status_code=500,
            detail=f"Error instalando conector: {str(e)}"
        )


@router.get("/callback")
async def oauth_callback(
    code: str = Query(..., description="Código de autorización OAuth2"),
    state: Optional[str] = Query(None, description="State token para validación CSRF"),
    error: Optional[str] = Query(None, description="Error de OAuth2 si hubo"),
    db: AsyncSession = Depends(get_db)
):
    """
    Callback OAuth2 después de autorización.
    
    Este endpoint es llamado por el proveedor OAuth2 después de que el usuario autoriza.
    Intercambia el código por tokens y guarda la configuración del conector.
    """
    # Si hay error del proveedor OAuth2
    if error:
        raise HTTPException(
            status_code=400,
            detail=f"Error en autorización OAuth2: {error}"
        )
    
    if not code:
        raise HTTPException(
            status_code=400,
            detail="Código de autorización requerido"
        )
    
    if not state:
        raise HTTPException(
            status_code=400,
            detail="State token requerido para seguridad"
        )
    
    # Validar y consumir state token
    state_data = consume_state_token(state)
    if not state_data:
        raise HTTPException(
            status_code=401,
            detail="State token inválido o expirado"
        )
    
    connector_id = state_data['connector_id']
    tenant_id = state_data['tenant_id']
    
    # Obtener conector de BD
    connector = await db.get(Connector, uuid.UUID(connector_id))
    if not connector:
        raise HTTPException(
            status_code=404,
            detail="Conector no encontrado"
        )
    
    # Verificar que el state en BD coincida (doble validación)
    if connector.config.get('oauth_state') != state:
        raise HTTPException(
            status_code=401,
            detail="State token no coincide con el conector"
        )
    
    try:
        # Obtener instancia del conector
        connector_instance = get_connector(
            connector.type,
            tenant_id,
            connector_id,
            connector.config
        )
        
        # Intercambiar código por tokens
        tokens = await connector_instance.handle_oauth_callback(code, state)
        
        if not tokens or 'access_token' not in tokens:
            raise ValueError("No se obtuvieron tokens válidos")
        
        # Calcular expires_at
        expires_in = tokens.get('expires_in', 3600)  # Default 1 hora
        from datetime import datetime, timedelta
        expires_at = datetime.utcnow() + timedelta(seconds=expires_in)
        
        # Encriptar y guardar tokens
        connector.oauth_token = {
            'access_token': encrypt_token(tokens['access_token']),
            'refresh_token': encrypt_token(tokens.get('refresh_token', '')) if tokens.get('refresh_token') else None,
            'expires_at': expires_at.isoformat(),
            'token_type': tokens.get('token_type', 'Bearer')
        }
        
        # Activar conector
        connector.is_active = True
        
        # Limpiar state de config
        connector.config.pop('oauth_state', None)
        
        await db.commit()
        
        # Retornar respuesta (puede ser HTML redirect o JSON)
        return JSONResponse(
            status_code=200,
            content={
                'connector_id': str(connector.id),
                'status': 'connected',
                'message': f'Conector {connector.type} conectado exitosamente',
                'connector_type': connector.type
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        # Marcar conector como error
        connector.is_active = False
        connector.sync_status = 'error'
        await db.commit()
        
        raise HTTPException(
            status_code=500,
            detail=f"Error procesando callback OAuth2: {str(e)}"
        )


@router.get("/")
async def list_connectors(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Listar todos los conectores del tenant.
    
    Returns:
        Lista de conectores con su estado, última sincronización, etc.
    """
    result = await db.execute(
        select(Connector)
        .where(Connector.tenant_id == current_user.tenant_id)
        .order_by(Connector.created_at.desc())
    )
    connectors = result.scalars().all()
    
    return {
        "connectors": [
            {
                "id": str(connector.id),
                "type": connector.type,
                "name": connector.name,
                "is_active": connector.is_active,
                "sync_status": connector.sync_status,
                "last_sync_at": connector.last_sync_at.isoformat() if connector.last_sync_at else None,
                "created_at": connector.created_at.isoformat() if connector.created_at else None,
                "has_oauth": connector.oauth_token is not None
            }
            for connector in connectors
        ],
        "total": len(connectors)
    }


@router.delete("/{connector_id}")
async def delete_connector(
    connector_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    delete_documents: bool = Query(False, description="Si True, elimina documentos asociados")
):
    """
    Eliminar un conector.
    
    Args:
        connector_id: ID del conector a eliminar
        delete_documents: Si True, elimina también los documentos asociados
    
    Returns:
        Estado de eliminación
    """
    try:
        connector_uuid = uuid.UUID(connector_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de conector inválido")
    
    # Obtener conector
    connector = await db.get(Connector, connector_uuid)
    if not connector:
        raise HTTPException(status_code=404, detail="Conector no encontrado")
    
    # Verificar que pertenece al tenant del usuario
    if connector.tenant_id != current_user.tenant_id:
        raise HTTPException(status_code=403, detail="No tienes permiso para eliminar este conector")
    
    # Si delete_documents, eliminar documentos asociados
    if delete_documents:
        from backend.src.database.models import Document
        documents_result = await db.execute(
            select(Document).where(Document.connector_id == connector_uuid)
        )
        documents = documents_result.scalars().all()
        
        # Eliminar documentos (cascada eliminará chunks automáticamente)
        for document in documents:
            await db.delete(document)
    
    # Eliminar conector
    await db.delete(connector)
    await db.commit()
    
    return {
        "status": "deleted",
        "connector_id": connector_id,
        "message": "Conector eliminado exitosamente"
    }

