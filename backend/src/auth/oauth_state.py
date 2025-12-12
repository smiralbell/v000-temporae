"""Utilidades para generar y validar state tokens OAuth2 (CSRF protection)."""
import secrets
import hashlib
from datetime import datetime, timedelta
from typing import Optional
import json

# Almacenar states temporalmente (en producción usar Redis)
_oauth_states = {}


def generate_state_token(connector_id: str, tenant_id: str, expires_in: int = 600) -> str:
    """
    Generar state token para OAuth2 (protección CSRF).
    
    Args:
        connector_id: ID del conector
        tenant_id: ID del tenant
        expires_in: Tiempo de expiración en segundos (default: 10 minutos)
    
    Returns:
        State token (string aleatorio)
    """
    # Generar token aleatorio
    state_token = secrets.token_urlsafe(32)
    
    # Guardar metadata del state
    expires_at = datetime.utcnow() + timedelta(seconds=expires_in)
    _oauth_states[state_token] = {
        'connector_id': connector_id,
        'tenant_id': tenant_id,
        'expires_at': expires_at.isoformat()
    }
    
    return state_token


def validate_state_token(state: str) -> Optional[dict]:
    """
    Validar state token OAuth2.
    
    Args:
        state: State token a validar
    
    Returns:
        Dict con connector_id y tenant_id si es válido, None si no
    """
    if not state:
        return None
    
    state_data = _oauth_states.get(state)
    if not state_data:
        return None
    
    # Verificar expiración
    expires_at = datetime.fromisoformat(state_data['expires_at'])
    if datetime.utcnow() > expires_at:
        # State expirado, eliminarlo
        _oauth_states.pop(state, None)
        return None
    
    # State válido, retornar datos
    return {
        'connector_id': state_data['connector_id'],
        'tenant_id': state_data['tenant_id']
    }


def consume_state_token(state: str) -> Optional[dict]:
    """
    Validar y consumir state token (usar una sola vez).
    
    Args:
        state: State token a consumir
    
    Returns:
        Dict con connector_id y tenant_id si es válido, None si no
    """
    state_data = validate_state_token(state)
    if state_data:
        # Eliminar state después de usar (one-time use)
        _oauth_states.pop(state, None)
    return state_data


def cleanup_expired_states():
    """Limpiar states expirados (llamar periódicamente)."""
    now = datetime.utcnow()
    expired = [
        state for state, data in _oauth_states.items()
        if datetime.fromisoformat(data['expires_at']) < now
    ]
    for state in expired:
        _oauth_states.pop(state, None)

