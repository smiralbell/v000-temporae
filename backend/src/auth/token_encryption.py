"""Encriptación segura de tokens OAuth."""
from cryptography.fernet import Fernet
from backend.src.config import settings
import base64
import os
import logging

logger = logging.getLogger(__name__)


def get_encryption_key() -> bytes:
    """
    Obtener clave de encriptación.
    
    Si no existe en settings, genera una nueva (solo para desarrollo).
    En producción, debe estar en variable de entorno.
    """
    key = getattr(settings, 'token_encryption_key', None)
    
    if not key:
        # Generar clave si no existe (solo para desarrollo)
        key = Fernet.generate_key().decode()
        logger.warning(
            f"⚠️  No se encontró TOKEN_ENCRYPTION_KEY. "
            f"Clave generada (solo para desarrollo): {key[:20]}..."
        )
        logger.warning("⚠️  En producción, configura TOKEN_ENCRYPTION_KEY en .env")
    
    # Si es string, convertir a bytes
    if isinstance(key, str):
        return key.encode()
    
    return key


def encrypt_token(token: str) -> str:
    """
    Encriptar token OAuth.
    
    Args:
        token: Token en texto plano
    
    Returns:
        Token encriptado (string base64)
    """
    if not token:
        return ""
    
    try:
        f = Fernet(get_encryption_key())
        encrypted = f.encrypt(token.encode())
        return encrypted.decode()
    except Exception as e:
        logger.error(f"Error encriptando token: {e}")
        raise


def decrypt_token(encrypted_token: str) -> str:
    """
    Desencriptar token OAuth.
    
    Args:
        encrypted_token: Token encriptado (string base64)
    
    Returns:
        Token en texto plano
    """
    if not encrypted_token:
        return ""
    
    try:
        f = Fernet(get_encryption_key())
        decrypted = f.decrypt(encrypted_token.encode())
        return decrypted.decode()
    except Exception as e:
        logger.error(f"Error desencriptando token: {e}")
        raise


def generate_encryption_key() -> str:
    """
    Generar nueva clave de encriptación.
    
    Returns:
        Clave en formato string (para guardar en .env)
    """
    return Fernet.generate_key().decode()

