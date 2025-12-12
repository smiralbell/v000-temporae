"""
Documents router - Professional version with proper authentication and error handling.
"""
import asyncio
import uuid
import hashlib
import os
import logging
from datetime import datetime
from typing import Dict, Any, Optional
from concurrent.futures import ThreadPoolExecutor

from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, status, Header
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from backend.src.database.connection import get_db, AsyncSessionLocal
from backend.src.database.models import Document, User, Tenant, Connector, Chunk, Job
from backend.src.auth.dependencies import get_current_user
from backend.src.ingestion.service import IngestionService
from backend.src.storage.service import StorageService
from backend.src.config import settings
from backend.src.utils.logging import get_logger, sanitize_for_logging
from backend.src.utils.constants import (
    MAX_FILE_SIZE, MAX_FILE_SIZE_MB, MIN_FILE_SIZE,
    ALLOWED_EXTENSIONS, ALLOWED_MIME_TYPES, BLOCKED_EXTENSIONS
)

logger = get_logger(__name__)
router = APIRouter()

# Ejecutor para background tasks (CPU-bound)
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="doc_proc")


@router.get("/test")
async def test_endpoint():
    """Test endpoint."""
    return {"message": "Documents router working", "status": "ok"}


@router.post("/upload")
async def upload_document(
    file: UploadFile = File(...),
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Upload document with proper authentication and validation.
    
    Args:
        file: Uploaded file
        authorization: Optional authorization header
        db: Database session
        current_user: Authenticated user (from dependency)
    
    Returns:
        JSON response with document ID and status
    """
    logger.info("[UPLOAD] ========================================")
    logger.info("[UPLOAD] Upload endpoint called - START")
    logger.info(f"[UPLOAD] Filename: {file.filename}")
    logger.info(f"[UPLOAD] Content type: {file.content_type}")
    
    try:
        logger.info(
            f"[UPLOAD] Processing upload from user: {current_user.email} (tenant: {current_user.tenant_id})",
            extra={"user_id": str(current_user.id), "tenant_id": str(current_user.tenant_id)}
        )
        
        # 2. Validar archivo
        logger.info("[UPLOAD] Step 1: Validating file...")
        if not file.filename:
            logger.warning("[UPLOAD] Upload attempt without filename")
            raise HTTPException(status_code=400, detail="No filename provided")
        
        # Validar extensión (seguridad)
        file_extension = os.path.splitext(file.filename)[1].lower() if file.filename else ""
        if file_extension in BLOCKED_EXTENSIONS:
            logger.warning(f"[UPLOAD] Blocked file extension: {file_extension}")
            raise HTTPException(
                status_code=400,
                detail=f"File type not allowed: {file_extension}. Executable files are not permitted."
            )
        
        if file_extension and file_extension not in ALLOWED_EXTENSIONS:
            logger.warning(f"[UPLOAD] Unsupported file extension: {file_extension}")
            # No rechazar inmediatamente, puede ser un formato con fallback
        
        # Validar MIME type (seguridad)
        mime_type = file.content_type or "application/octet-stream"
        if mime_type not in ALLOWED_MIME_TYPES and mime_type != "application/octet-stream":
            logger.warning(f"[UPLOAD] Unsupported MIME type: {mime_type}")
            # Permitir pero registrar - puede tener fallback a texto
        
        logger.info(f"[UPLOAD] Step 2: Reading file content...")
        try:
            content = await file.read()
            file_size = len(content)
            logger.info(f"[UPLOAD] File read successfully: {file_size} bytes")
        except Exception as e:
            logger.error(f"[UPLOAD] Error reading file: {e}", exc_info=True)
            raise HTTPException(status_code=400, detail=f"Error reading file: {str(e)}")
        
        if file_size < MIN_FILE_SIZE:
            logger.warning(f"[UPLOAD] Upload attempt with empty or too small file: {file_size} bytes")
            raise HTTPException(status_code=400, detail="File is empty or too small")
        
        if file_size > MAX_FILE_SIZE:
            logger.warning(
                f"[UPLOAD] File too large: {file_size / 1024 / 1024:.2f} MB (max: {MAX_FILE_SIZE_MB} MB)"
            )
            raise HTTPException(
                status_code=400,
                detail=f"File too large: {file_size / 1024 / 1024:.2f} MB. Maximum: {MAX_FILE_SIZE_MB} MB"
            )
        
        # Validar nombre de archivo (seguridad - path traversal)
        if file.filename:
            # Normalizar path y verificar que no hay path traversal
            normalized = os.path.normpath(file.filename)
            if '..' in normalized or normalized.startswith('/') or '\\' in normalized:
                logger.warning(f"[UPLOAD] Suspicious filename detected: {file.filename}")
                raise HTTPException(status_code=400, detail="Invalid filename: path traversal not allowed")
        
        # 3. Hash
        logger.info("[UPLOAD] Step 3: Calculating content hash...")
        content_hash = hashlib.sha256(content).hexdigest()
        logger.info(f"[UPLOAD] Content hash: {content_hash[:16]}...")
        
        # 4. Verificar si existe (puede haber múltiples con el mismo hash)
        logger.info("[UPLOAD] Step 4: Checking if document already exists...")
        existing_result = await db.execute(
            select(Document).where(
                Document.tenant_id == current_user.tenant_id,
                Document.content_hash == content_hash
            ).order_by(Document.created_at.desc()).limit(1)
        )
        existing = existing_result.scalar_one_or_none()
        
        if existing and existing.processing_status == "completed":
            return JSONResponse(
                status_code=200,
                content={
                    "message": "Document exists",
                    "document_id": str(existing.id),
                    "status": "completed"
                }
            )
        
        # 5. Connector
        logger.info("[UPLOAD] Step 5: Getting or creating connector...")
        connector = await db.execute(
            select(Connector).where(
                Connector.tenant_id == current_user.tenant_id,
                Connector.type == "file"
            )
        )
        connector = connector.scalar_one_or_none()
        
        if not connector:
            connector = Connector(
                id=uuid.uuid4(),
                tenant_id=current_user.tenant_id,
                type="file",
                name="File Upload",
                config={},
                is_active=True
            )
            db.add(connector)
            await db.commit()
            await db.refresh(connector)
        
        # 6. Guardar archivo
        logger.info("[UPLOAD] Step 6: Saving file to storage...")
        storage_service = StorageService()
        file_id = str(uuid.uuid4())
        file_extension = os.path.splitext(file.filename)[1] if file.filename else ""
        logger.info(f"[UPLOAD] File ID: {file_id}, Extension: {file_extension}")
        
        try:
            stored_path = await storage_service.save_document(
                tenant_id=str(current_user.tenant_id),
                document_id=file_id,
                content=content,
                extension=file_extension
            )
            file_url = storage_service.get_document_url(
                tenant_id=str(current_user.tenant_id),
                document_id=file_id,
                extension=file_extension
            )
        except Exception as e:
            logger.exception(f"[ERROR] Error guardando archivo en storage: {e}")
            raise HTTPException(status_code=500, detail=f"Error saving: {e}")
        
        # 7. Crear documento
        logger.info("[UPLOAD] Step 7: Creating document record in database...")
        document = Document(
            id=uuid.uuid4(),
            tenant_id=current_user.tenant_id,
            connector_id=connector.id,
            source_id=file_id,
            source_type="file",
            title=file.filename or "Untitled",
            file_path=stored_path,
            file_url=file_url,
            mime_type=file.content_type or "application/octet-stream",
            file_size=file_size,
            content_hash=content_hash,
            processing_status="processing",
            document_metadata={
                "uploaded_by": str(current_user.id),
                "uploaded_by_email": current_user.email,
                "file_name": file.filename  # Cambiado de 'filename' a 'file_name' porque 'filename' es reservado en LogRecord
            }
        )
        
        db.add(document)
        await db.commit()
        await db.refresh(document)
        
        # 8. Job
        logger.info("[UPLOAD] Step 8: Creating job record...")
        job = Job(
            id=uuid.uuid4(),
            tenant_id=current_user.tenant_id,
            document_id=document.id,
            job_type="ingest",
            status="pending"
        )
        db.add(job)
        await db.commit()
        await db.refresh(job)
        
        # 9. PROCESAR EN BACKGROUND con manejo robusto de errores
        from backend.src.utils.background_tasks import run_background_task
        
        logger.info(
            f"[UPLOAD] Creating background task for document processing",
            extra={
                "document_id": str(document.id),
                "tenant_id": str(current_user.tenant_id),
                "user_id": str(current_user.id),
                "file_size": file_size,
                "file_name": file.filename  # Cambiado de 'filename' a 'file_name' porque 'filename' es reservado en LogRecord
            }
        )
        
        # Crear coroutine primero
        process_coro = process_doc(
            document_id=str(document.id),
            tenant_id=str(current_user.tenant_id),
            file_content=content,
            mime_type=file.content_type or "application/octet-stream",
            filename=file.filename or "Untitled",
            user_id=str(current_user.id),
            job_id=str(job.id)
        )
        
        # Crear task con wrapper seguro que captura errores
        task = await run_background_task(
            process_coro,
            task_name=f"process_document_{document.id}"
        )
        logger.info(f"[UPLOAD] Background processing task created and started: task_id={id(task)}")
        
        # 10. Responder
        logger.info(f"[UPLOAD] Step 10: Returning response for document {document.id}")
        logger.info("[UPLOAD] ========================================")
        return JSONResponse(
            status_code=202,
            content={
                "message": "Document uploaded, processing",
                "document_id": str(document.id),
                "status": "processing"
            }
        )
    except HTTPException:
        # Re-lanzar HTTPExceptions (errores de validación)
        raise
    except HTTPException:
        # Re-lanzar HTTPExceptions (errores de validación)
        logger.error("[UPLOAD] HTTPException raised")
        raise
    except Exception as e:
        # Capturar cualquier otro error y loguearlo
        logger.exception(f"[UPLOAD] [ERROR CRITICO] Error en upload_document: {e}")
        logger.error("[UPLOAD] ========================================")
        raise HTTPException(
            status_code=500,
            detail=f"Error interno del servidor: {str(e)}. Revisa los logs del backend para más detalles."
        )


async def process_doc(
    document_id: str,
    tenant_id: str,
    file_content: bytes,
    mime_type: str,
    filename: str,
    user_id: str,
    job_id: str
):
    """
    Process document in background with full pipeline.
    
    This function runs asynchronously and handles all errors internally,
    updating document and job status accordingly.
    
    Args:
        document_id: Document UUID
        tenant_id: Tenant UUID
        file_content: File content as bytes
        mime_type: MIME type of the file
        filename: Original filename
        user_id: User ID who uploaded the document
        job_id: Job UUID for tracking
    """
    logger.info(
        f"[PROCESS_DOC] ========================================"
    )
    logger.info(
        f"[PROCESS_DOC] Starting document processing",
        extra={
            "document_id": document_id,
            "tenant_id": tenant_id,
            "user_id": user_id,
            "file_name": filename,  # Cambiado de 'filename' a 'file_name' porque 'filename' es reservado en LogRecord
            "file_size_bytes": len(file_content),
            "file_size_mb": round(len(file_content) / 1024 / 1024, 2),
            "mime_type": mime_type,
            "job_id": job_id
        }
    )
    logger.info(f"[PROCESS_DOC] ========================================")
    
    try:
        # 1. Inicializar
        logger.info("[PROCESS_DOC] Step 0: Initializing IngestionService...")
        ingestion_service = IngestionService(tenant_id)
        logger.info("[PROCESS_DOC] Step 0: IngestionService initialized successfully")
        
        # 2. Procesar
        logger.info("[PROCESS_DOC] Step 1: Starting document ingestion pipeline...")
        result = await ingestion_service.ingest_document(
            document_id=document_id,
            file_content=file_content,
            mime_type=mime_type,
            metadata={
                "file_name": filename,  # Usar 'file_name' en lugar de 'filename' para evitar conflictos con LogRecord
                "uploaded_by": user_id,
                "tenant_id": tenant_id,
                "acl": {
                    "users": [user_id],
                    "groups": [],
                    "roles": []
                }
            }
        )
        
        chunks_created = result.get('chunks_created', 0)
        embeddings_generated = result.get('embeddings_generated', 0)
        status = result.get('status', 'unknown')
        processing_time = result.get('processing_time_seconds', 0)
        
        logger.info(
            f"[PROCESS_DOC] ========================================"
        )
        logger.info(
            f"[PROCESS_DOC] Document processing completed",
            extra={
                "document_id": document_id,
                "chunks_created": chunks_created,
                "embeddings_generated": embeddings_generated,
                "status": status,
                "processing_time_seconds": processing_time
            }
        )
        logger.info(f"[PROCESS_DOC] Chunks: {chunks_created}, Embeddings: {embeddings_generated}, Status: {status}")
        logger.info(f"[PROCESS_DOC] ========================================")
        
        # 3. Actualizar estado en BD
        logger.info("[PROCESS_DOC] Step 2: Updating document and job status in database...")
        async with AsyncSessionLocal() as db_session:
            from backend.src.database.models import Document, Job
            
            # Documento
            doc_result = await db_session.execute(
                select(Document).where(Document.id == uuid.UUID(document_id))
            )
            doc = doc_result.scalar_one_or_none()
            
            if doc:
                if chunks_created > 0:
                    doc.processing_status = "completed"
                    doc.processed_at = datetime.utcnow()
                    logger.info(
                        f"[PROCESS_DOC] Document marked as 'completed' (chunks: {chunks_created}, embeddings: {embeddings_generated})",
                        extra={"document_id": document_id, "chunks_created": chunks_created, "embeddings_generated": embeddings_generated}
                    )
                else:
                    doc.processing_status = "failed"
                    logger.warning(
                        f"[PROCESS_DOC] Document marked as 'failed' (no chunks created)",
                        extra={"document_id": document_id, "status": status, "result": result}
                    )
                await db_session.commit()
                logger.info("[PROCESS_DOC] Document status updated in database successfully")
            else:
                logger.error(f"[PROCESS_DOC] ERROR: Document {document_id} not found in database")
            
            # Job
            job_result = await db_session.execute(
                select(Job).where(Job.id == uuid.UUID(job_id))
            )
            job = job_result.scalar_one_or_none()
            if job:
                if chunks_created > 0:
                    job.status = "completed"
                    logger.info(f"[PROCESS_DOC] Job marked as 'completed' (chunks: {chunks_created}, embeddings: {embeddings_generated})")
                else:
                    job.status = "failed"
                    job.error_message = result.get('error', f'No chunks created (status: {status})')[:500]
                    logger.warning(f"[PROCESS_DOC] Job marked as 'failed': {job.error_message}")
                await db_session.commit()
                logger.info("[PROCESS_DOC] Job status updated in database successfully")
            else:
                logger.error(f"[PROCESS_DOC] ERROR: Job {job_id} not found in database")
        
        logger.info(f"[PROCESS_DOC] ========================================")
        logger.info(f"[PROCESS_DOC] Document processing completed successfully")
        logger.info(f"[PROCESS_DOC] Final result: chunks={chunks_created}, embeddings={embeddings_generated}, status={status}")
        logger.info(f"[PROCESS_DOC] ========================================")
        return result
        
    except Exception as e:
        logger.error(
            f"[PROCESS_DOC] ========================================"
        )
        logger.error(
            f"[PROCESS_DOC] CRITICAL ERROR in process_doc: {e}",
            exc_info=True,
            extra={
                "document_id": document_id,
                "tenant_id": tenant_id,
                "user_id": user_id,
                "job_id": job_id,
                "file_name": filename,  # Cambiado de 'filename' a 'file_name' porque 'filename' es reservado en LogRecord
                "error_type": type(e).__name__
            }
        )
        logger.error(f"[PROCESS_DOC] ========================================")
        
        # Marcar fallido en BD
        try:
            async with AsyncSessionLocal() as db_session:
                from backend.src.database.models import Document, Job
                
                doc_result = await db_session.execute(
                    select(Document).where(Document.id == uuid.UUID(document_id))
                )
                doc = doc_result.scalar_one_or_none()
                if doc:
                    doc.processing_status = "failed"
                    await db_session.commit()
                    logger.info(f"Document marked as 'failed' in database")
                
                job_result = await db_session.execute(
                    select(Job).where(Job.id == uuid.UUID(job_id))
                )
                job = job_result.scalar_one_or_none()
                if job:
                    job.status = "failed"
                    job.error_message = str(e)[:500]
                    await db_session.commit()
                    logger.info(f"Job marked as 'failed' in database")
        except Exception as db_error:
            logger.error(
                f"Error updating status in database: {db_error}",
                exc_info=True
            )
        
        # NO re-lanzar la excepción - ya fue logueada y el estado fue actualizado
        # Esto previene que el error se propague y rompa el event loop


@router.get("/")
async def list_documents(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    List all documents for the current user's tenant.
    
    OPTIMIZACIÓN: Usa join para evitar queries N+1.
    
    Args:
        db: Database session
        current_user: Authenticated user (from dependency)
    
    Returns:
        List of documents with metadata
    """
    try:
        # Query simple - obtener documentos primero
        docs_result = await db.execute(
            select(Document)
            .where(Document.tenant_id == current_user.tenant_id)
            .order_by(Document.created_at.desc())
        )
        
        docs_list = []
        for doc in docs_result.scalars().all():
            # Contar chunks y embeddings por separado para cada documento
            try:
                chunks_result = await db.execute(
                    select(func.count(Chunk.id))
                    .where(Chunk.document_id == doc.id)
                )
                chunks_count = chunks_result.scalar() or 0
                
                embeddings_result = await db.execute(
                    select(func.count(Chunk.id))
                    .where(Chunk.document_id == doc.id, Chunk.has_embedding == True)
                )
                embeddings_count = embeddings_result.scalar() or 0
            except Exception:
                chunks_count = 0
                embeddings_count = 0
            
            docs_list.append({
                "id": str(doc.id),
                "title": doc.title,
                "mime_type": doc.mime_type,
                "file_size": doc.file_size,
                "processing_status": doc.processing_status,
                "chunks_count": chunks_count,
                "embeddings_count": embeddings_count,
                "created_at": doc.created_at.isoformat() if doc.created_at else None,
                "processed_at": doc.processed_at.isoformat() if doc.processed_at else None,
            })
        
        logger.info(
            f"Listed {len(docs_list)} documents for tenant {current_user.tenant_id}",
            extra={"tenant_id": str(current_user.tenant_id), "count": len(docs_list)}
        )
        return {
            "documents": docs_list,
            "total": len(docs_list)
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error listing documents: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error listing documents: {str(e)}")


@router.get("/{document_id}")
async def get_document(
    document_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Get document by ID with proper authentication and tenant isolation.
    
    Args:
        document_id: Document UUID
        db: Database session
        current_user: Authenticated user (from dependency)
    
    Returns:
        Document metadata with chunk and embedding counts
    """
    # Validar document_id primero
    try:
        doc_uuid = uuid.UUID(document_id)
    except ValueError:
        logger.warning(f"Invalid document ID format: {document_id}")
        raise HTTPException(status_code=400, detail="Invalid document ID format")
    
    # Inicializar variables para evitar UnboundLocalError
    chunks_count = 0
    embeddings_count = 0
    doc = None
    
    try:
        # Buscar documento con verificación de tenant
        doc_result = await db.execute(
            select(Document).where(
                Document.id == doc_uuid,
                Document.tenant_id == current_user.tenant_id  # SEGURIDAD: Filtrar por tenant
            )
        )
        doc = doc_result.scalar_one_or_none()
        
        if not doc:
            logger.warning(
                f"Document {document_id} not found or access denied for tenant {current_user.tenant_id}"
            )
            raise HTTPException(status_code=404, detail=f"Document not found: {document_id}")
        
        # Contar chunks y embeddings
        try:
            chunks_result = await db.execute(
                select(func.count(Chunk.id))
                .where(Chunk.document_id == doc.id)
            )
            chunks_count = chunks_result.scalar() or 0
            
            embeddings_result = await db.execute(
                select(func.count(Chunk.id))
                .where(Chunk.document_id == doc.id, Chunk.has_embedding == True)
            )
            embeddings_count = embeddings_result.scalar() or 0
        except Exception as count_error:
            logger.warning(f"Error counting chunks/embeddings: {count_error}", exc_info=True)
            chunks_count = 0
            embeddings_count = 0
        
        logger.info(
            f"Document {document_id} retrieved: status={doc.processing_status}, "
            f"chunks={chunks_count}, embeddings={embeddings_count}",
            extra={"document_id": document_id, "status": doc.processing_status}
        )
        
        return {
            "id": str(doc.id),
            "title": doc.title,
            "mime_type": doc.mime_type,
            "file_size": doc.file_size,
            "processing_status": doc.processing_status,
            "chunks_count": chunks_count,
            "embeddings_count": embeddings_count,
            "created_at": doc.created_at.isoformat() if doc.created_at else None,
            "processed_at": doc.processed_at.isoformat() if doc.processed_at else None,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting document {document_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error retrieving document: {str(e)}")

