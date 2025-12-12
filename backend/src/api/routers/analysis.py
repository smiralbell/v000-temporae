"""
Analysis Router.

Endpoint para enviar análisis a la API de Eliseo.
"""
from typing import Optional
from uuid import UUID
from datetime import datetime, date
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, validator
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
import httpx
import os

from backend.src.database.connection import get_db
from backend.src.database.models import CompanySettings, Document, UniversalDocument
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/api/analysis", tags=["Analysis"])

# URL de la API de Eliseo (configurable por env)
ELISEO_API_URL = os.getenv("ELISEO_API_URL", "https://api.elisoe.com/v1/analyze")


# ============================================================================
# Pydantic Models
# ============================================================================

class AnalysisRequest(BaseModel):
    """Modelo para solicitar análisis."""
    tenant_id: UUID
    user_id: str = Field(..., description="ID del usuario")
    start_date: date = Field(..., description="Fecha de inicio del análisis")
    end_date: date = Field(..., description="Fecha de fin del análisis")
    
    @validator('end_date')
    def validate_date_range(cls, v, values):
        if 'start_date' in values and v < values['start_date']:
            raise ValueError("end_date debe ser mayor o igual a start_date")
        
        # Validar que no sea fecha futura
        today = date.today()
        if v > today:
            raise ValueError("end_date no puede ser una fecha futura")
        
        # Validar rango máximo (90 días)
        if 'start_date' in values:
            delta = (v - values['start_date']).days
            if delta > 90:
                raise ValueError("El rango máximo permitido es de 90 días")
        
        return v


class AnalysisResponse(BaseModel):
    """Modelo de respuesta del análisis."""
    success: bool
    message: str
    analysis_id: Optional[str] = None
    submitted_at: str


# ============================================================================
# Endpoints
# ============================================================================

@router.post("/submit", response_model=AnalysisResponse)
async def submit_analysis(
    request: AnalysisRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Enviar análisis a la API de Eliseo.
    
    Valida:
    1. Que existe configuración de empresa
    2. Que hay datos disponibles en el rango de fechas
    3. Envía petición a Eliseo con toda la información
    
    Args:
        request: Datos del análisis
        
    Returns:
        Respuesta del análisis
    """
    try:
        # 1. Verificar que existe configuración de empresa
        company_result = await db.execute(
            select(CompanySettings).where(CompanySettings.tenant_id == request.tenant_id)
        )
        company_settings = company_result.scalar_one_or_none()
        
        if not company_settings:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No se encontró configuración de empresa. Por favor, completa la información en Settings."
            )
        
        # 2. Verificar que hay datos disponibles en el rango de fechas
        # Buscar documentos en el rango (usando created_at o updated_at)
        start_datetime = datetime.combine(request.start_date, datetime.min.time())
        end_datetime = datetime.combine(request.end_date, datetime.max.time())
        
        # Verificar en Document
        doc_count_result = await db.execute(
            select(func.count(Document.id)).where(
                Document.tenant_id == request.tenant_id,
                Document.created_at >= start_datetime,
                Document.created_at <= end_datetime
            )
        )
        doc_count = doc_count_result.scalar_one()
        
        # Verificar en UniversalDocument
        universal_doc_count_result = await db.execute(
            select(func.count(UniversalDocument.id)).where(
                UniversalDocument.tenant_id == request.tenant_id,
                UniversalDocument.created_at >= start_datetime,
                UniversalDocument.created_at <= end_datetime
            )
        )
        universal_doc_count = universal_doc_count_result.scalar_one()
        
        total_docs = doc_count + universal_doc_count
        
        if total_docs == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"No hay datos disponibles para el rango seleccionado ({request.start_date} a {request.end_date})."
            )
        
        # 3. Preparar payload para Eliseo
        company_info = {
            "objetivo": company_settings.objetivo,
            "departamentos": company_settings.departamentos or [],
            "num_empleados": company_settings.num_empleados,
            "sector": company_settings.sector,
            "pais": company_settings.pais,
            "tamano_empresa": company_settings.tamano_empresa
        }
        
        # Eliminar campos None del company_info
        company_info = {k: v for k, v in company_info.items() if v is not None}
        
        payload = {
            "tenant_id": str(request.tenant_id),
            "user_id": request.user_id,
            "analysis_range": {
                "start_date": request.start_date.isoformat(),
                "end_date": request.end_date.isoformat()
            },
            "company_info": company_info
        }
        
        # 4. Enviar a la API de Eliseo
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    ELISEO_API_URL,
                    json=payload,
                    headers={
                        "Content-Type": "application/json",
                        # Añadir headers de autenticación si es necesario
                        # "Authorization": f"Bearer {ELISEO_API_KEY}"
                    }
                )
                response.raise_for_status()
                
                response_data = response.json()
                
                logger.info(
                    f"Análisis enviado exitosamente a Eliseo para tenant {request.tenant_id}",
                    extra={
                        "tenant_id": str(request.tenant_id),
                        "user_id": request.user_id,
                        "date_range": f"{request.start_date} to {request.end_date}",
                        "documents_count": total_docs
                    }
                )
                
                return AnalysisResponse(
                    success=True,
                    message="Análisis enviado exitosamente",
                    analysis_id=response_data.get("analysis_id"),
                    submitted_at=datetime.utcnow().isoformat()
                )
        except httpx.HTTPStatusError as e:
            logger.error(
                f"Error HTTP al enviar análisis a Eliseo: {e.response.status_code} - {e.response.text}",
                exc_info=True
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Error al comunicarse con la API de análisis: {e.response.status_code}"
            )
        except httpx.RequestError as e:
            logger.error(f"Error de conexión al enviar análisis a Eliseo: {e}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="No se pudo conectar con la API de análisis. Por favor, intenta más tarde."
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error enviando análisis: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error interno al procesar el análisis: {str(e)}"
        )


@router.get("/check-data")
async def check_data_availability(
    tenant_id: UUID,
    start_date: date,
    end_date: date,
    db: AsyncSession = Depends(get_db)
):
    """
    Verificar disponibilidad de datos en un rango de fechas.
    
    Args:
        tenant_id: ID del tenant
        start_date: Fecha de inicio
        end_date: Fecha de fin
        
    Returns:
        Información sobre disponibilidad de datos
    """
    try:
        start_datetime = datetime.combine(start_date, datetime.min.time())
        end_datetime = datetime.combine(end_date, datetime.max.time())
        
        # Contar documentos
        doc_count_result = await db.execute(
            select(func.count(Document.id)).where(
                Document.tenant_id == tenant_id,
                Document.created_at >= start_datetime,
                Document.created_at <= end_datetime
            )
        )
        doc_count = doc_count_result.scalar_one()
        
        # Contar universal documents
        universal_doc_count_result = await db.execute(
            select(func.count(UniversalDocument.id)).where(
                UniversalDocument.tenant_id == tenant_id,
                UniversalDocument.created_at >= start_datetime,
                UniversalDocument.created_at <= end_datetime
            )
        )
        universal_doc_count = universal_doc_count_result.scalar_one()
        
        total_docs = doc_count + universal_doc_count
        
        return {
            "has_data": total_docs > 0,
            "document_count": total_docs,
            "date_range": {
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat()
            }
        }
    except Exception as e:
        logger.error(f"Error verificando disponibilidad de datos: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error verificando datos: {str(e)}"
        )
