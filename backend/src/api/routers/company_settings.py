"""
Company Settings Router.

Endpoints para gestionar la información de la empresa necesaria para análisis.
"""
from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, validator
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from backend.src.database.connection import get_db
from backend.src.database.models import CompanySettings, Tenant
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/api/settings", tags=["company-settings"])


# ============================================================================
# Pydantic Models
# ============================================================================

class CompanySettingsCreate(BaseModel):
    """Modelo para crear/actualizar configuración de empresa."""
    objetivo: str = Field(..., description="Objetivo principal de la empresa", min_length=10)
    departamentos: list[str] = Field(..., description="Lista de departamentos", min_items=1)
    num_empleados: int = Field(..., description="Número de empleados", gt=0)
    sector: Optional[str] = Field(None, description="Sector de la empresa")
    pais: Optional[str] = Field(None, description="País")
    tamano_empresa: Optional[str] = Field(None, description="Tamaño: 'startup', 'pequeña', 'mediana', 'grande'")
    
    @validator('tamano_empresa')
    def validate_tamano(cls, v):
        if v and v not in ['startup', 'pequeña', 'mediana', 'grande']:
            raise ValueError("tamano_empresa debe ser: 'startup', 'pequeña', 'mediana', 'grande'")
        return v


class CompanySettingsResponse(BaseModel):
    """Modelo de respuesta con configuración de empresa."""
    tenant_id: str
    objetivo: str
    departamentos: list[str]
    num_empleados: int
    sector: Optional[str]
    pais: Optional[str]
    tamano_empresa: Optional[str]
    created_at: str
    updated_at: str
    
    class Config:
        from_attributes = True


# ============================================================================
# Endpoints
# ============================================================================

@router.get("/company", response_model=CompanySettingsResponse)
async def get_company_settings(
    tenant_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """
    Obtener configuración de empresa para un tenant.
    
    Args:
        tenant_id: ID del tenant
        
    Returns:
        Configuración de empresa o 404 si no existe
    """
    try:
        result = await db.execute(
            select(CompanySettings).where(CompanySettings.tenant_id == tenant_id)
        )
        settings = result.scalar_one_or_none()
        
        if not settings:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No se encontró configuración de empresa para este tenant"
            )
        
        return CompanySettingsResponse(
            tenant_id=str(settings.tenant_id),
            objetivo=settings.objetivo,
            departamentos=settings.departamentos or [],
            num_empleados=settings.num_empleados,
            sector=settings.sector,
            pais=settings.pais,
            tamano_empresa=settings.tamano_empresa,
            created_at=settings.created_at.isoformat() if settings.created_at else "",
            updated_at=settings.updated_at.isoformat() if settings.updated_at else ""
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error obteniendo configuración de empresa: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error obteniendo configuración: {str(e)}"
        )


@router.post("/company", response_model=CompanySettingsResponse)
async def create_or_update_company_settings(
    tenant_id: UUID,
    settings_data: CompanySettingsCreate,
    db: AsyncSession = Depends(get_db)
):
    """
    Crear o actualizar configuración de empresa.
    
    Args:
        tenant_id: ID del tenant
        settings_data: Datos de configuración
        
    Returns:
        Configuración guardada
    """
    try:
        # Verificar que el tenant existe
        tenant_result = await db.execute(
            select(Tenant).where(Tenant.id == tenant_id)
        )
        tenant = tenant_result.scalar_one_or_none()
        
        if not tenant:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Tenant no encontrado"
            )
        
        # Buscar configuración existente
        result = await db.execute(
            select(CompanySettings).where(CompanySettings.tenant_id == tenant_id)
        )
        existing = result.scalar_one_or_none()
        
        if existing:
            # Actualizar
            existing.objetivo = settings_data.objetivo
            existing.departamentos = settings_data.departamentos
            existing.num_empleados = settings_data.num_empleados
            existing.sector = settings_data.sector
            existing.pais = settings_data.pais
            existing.tamano_empresa = settings_data.tamano_empresa
            await db.commit()
            await db.refresh(existing)
            
            logger.info(f"Configuración de empresa actualizada para tenant {tenant_id}")
            
            return CompanySettingsResponse(
                tenant_id=str(existing.tenant_id),
                objetivo=existing.objetivo,
                departamentos=existing.departamentos or [],
                num_empleados=existing.num_empleados,
                sector=existing.sector,
                pais=existing.pais,
                tamano_empresa=existing.tamano_empresa,
                created_at=existing.created_at.isoformat() if existing.created_at else "",
                updated_at=existing.updated_at.isoformat() if existing.updated_at else ""
            )
        else:
            # Crear nuevo
            new_settings = CompanySettings(
                tenant_id=tenant_id,
                objetivo=settings_data.objetivo,
                departamentos=settings_data.departamentos,
                num_empleados=settings_data.num_empleados,
                sector=settings_data.sector,
                pais=settings_data.pais,
                tamano_empresa=settings_data.tamano_empresa
            )
            db.add(new_settings)
            await db.commit()
            await db.refresh(new_settings)
            
            logger.info(f"Configuración de empresa creada para tenant {tenant_id}")
            
            return CompanySettingsResponse(
                tenant_id=str(new_settings.tenant_id),
                objetivo=new_settings.objetivo,
                departamentos=new_settings.departamentos or [],
                num_empleados=new_settings.num_empleados,
                sector=new_settings.sector,
                pais=new_settings.pais,
                tamano_empresa=new_settings.tamano_empresa,
                created_at=new_settings.created_at.isoformat() if new_settings.created_at else "",
                updated_at=new_settings.updated_at.isoformat() if new_settings.updated_at else ""
            )
    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        logger.error(f"Error guardando configuración de empresa: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error guardando configuración: {str(e)}"
        )


@router.delete("/company")
async def delete_company_settings(
    tenant_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """
    Eliminar configuración de empresa.
    
    Args:
        tenant_id: ID del tenant
    """
    try:
        result = await db.execute(
            select(CompanySettings).where(CompanySettings.tenant_id == tenant_id)
        )
        settings = result.scalar_one_or_none()
        
        if not settings:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No se encontró configuración de empresa para este tenant"
            )
        
        await db.delete(settings)
        await db.commit()
        
        logger.info(f"Configuración de empresa eliminada para tenant {tenant_id}")
        
        return {"message": "Configuración eliminada correctamente"}
    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        logger.error(f"Error eliminando configuración de empresa: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error eliminando configuración: {str(e)}"
        )
