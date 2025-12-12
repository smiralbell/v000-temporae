"""Profile router - User profile management."""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from backend.src.auth.jwt import get_current_user
from backend.src.database.connection import get_db
from backend.src.database.models import User, Tenant
from backend.src.api.routers.auth import hash_password, verify_password

router = APIRouter()


class UpdateCompanyNameRequest(BaseModel):
    company_name: str


class UpdateProfileRequest(BaseModel):
    name: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


@router.patch("/company")
async def update_company_name(
    request: UpdateCompanyNameRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Update tenant (company) name."""
    if not request.company_name or not request.company_name.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Company name cannot be empty"
        )
    
    # Get tenant
    tenant = await db.scalar(
        select(Tenant).where(Tenant.id == current_user.tenant_id)
    )
    
    if not tenant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tenant not found"
        )
    
    # Update tenant name
    tenant.name = request.company_name.strip()
    await db.commit()
    await db.refresh(tenant)
    
    return {
        "message": "Company name updated successfully",
        "tenant_name": tenant.name
    }


@router.patch("/")
async def update_profile(
    request: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Update user profile (name)."""
    if not request.name or not request.name.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Name cannot be empty"
        )
    
    # Update user name
    current_user.name = request.name.strip()
    await db.commit()
    await db.refresh(current_user)
    
    # Get tenant for response
    tenant = await db.scalar(
        select(Tenant).where(Tenant.id == current_user.tenant_id)
    )
    
    return {
        "message": "Profile updated successfully",
        "user": {
            "id": str(current_user.id),
            "email": current_user.email,
            "name": current_user.name,
            "role": current_user.role,
            "tenant_id": str(current_user.tenant_id),
            "tenant_name": tenant.name if tenant else None
        }
    }


@router.patch("/password")
async def change_password(
    request: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Change user password."""
    if not request.current_password or not request.new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password and new password are required"
        )
    
    if len(request.new_password) < 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be at least 6 characters long"
        )
    
    # Verify current password
    if not current_user.password_hash:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User does not have a password set (OAuth only account)"
        )
    
    if not verify_password(request.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Current password is incorrect"
        )
    
    # Update password
    current_user.password_hash = hash_password(request.new_password)
    await db.commit()
    
    return {
        "message": "Password updated successfully"
    }

