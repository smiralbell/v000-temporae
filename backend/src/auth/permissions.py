"""Permission helpers - Verificar roles de usuario."""
from fastapi import Depends, HTTPException, status
from backend.src.database.models import User
from backend.src.auth.jwt import get_current_user


async def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """
    Dependencia que verifica que el usuario sea administrador.
    
    Raises:
        HTTPException: Si el usuario no es admin
    """
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    return current_user


def is_admin(user: User) -> bool:
    """Verificar si un usuario es administrador."""
    return user.role == "admin"

