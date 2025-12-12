"""FastAPI main application."""
import logging
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend.src.api.routers import (
    connectors, sources, query, embeddings, health, documents, auth, admin, 
    chats, stats, profile, signals, sync_progress, export, company_settings, analysis
)
# Routers adicionales que pueden no estar siempre presentes
try:
    from backend.src.api.routers import gmail as gmail_router
except ImportError:
    gmail_router = None

from backend.src.middleware.security import SecurityHeadersMiddleware
from backend.src.middleware.rate_limit import RateLimitMiddleware
from backend.src.utils.logging import setup_logging, get_logger
from backend.src.config import settings

# Debug routers - only in development
if settings.environment == "development":
    try:
        from backend.src.api.routers._debug import qdrant_test, test_background, universal_debug
    except ImportError:
        qdrant_test = None
        test_background = None
        universal_debug = None
else:
    qdrant_test = None
    test_background = None
    universal_debug = None

# Configurar logging estructurado
setup_logging(
    log_level=settings.log_level,
    use_json=settings.log_json or (settings.environment == "production")
)

logger = get_logger(__name__)

app = FastAPI(
    title="PipesHub-Lite API",
    description="Document ingestion and RAG system",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# Security Headers Middleware (primero, para aplicar a todas las respuestas)
app.add_middleware(SecurityHeadersMiddleware)

# Rate Limiting Middleware
app.add_middleware(
    RateLimitMiddleware,
    requests_per_minute=settings.rate_limit_per_minute,
    requests_per_hour=settings.rate_limit_per_hour
)

# CORS middleware - SEGURO
cors_origins = settings.cors_origins_list
logger.info(f"CORS configured with origins: {cors_origins}")

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=settings.cors_allow_credentials,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=["X-Total-Count", "X-Request-ID"],
    max_age=3600,  # Cache preflight requests for 1 hour
)

# Exception handlers globales
@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    """Manejar excepciones HTTP."""
    logger.warning(
        f"HTTP {exc.status_code} on {request.method} {request.url.path}",
        extra={"status_code": exc.status_code, "path": request.url.path}
    )
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.detail, "status_code": exc.status_code}
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """Manejar errores de validación."""
    logger.warning(
        f"Validation error on {request.method} {request.url.path}",
        extra={"errors": exc.errors(), "path": request.url.path}
    )
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"error": "Validation error", "details": exc.errors()}
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """Manejar excepciones no controladas."""
    logger.error(
        f"Unhandled exception on {request.method} {request.url.path}",
        exc_info=exc,
        extra={"path": request.url.path, "method": request.method}
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": "Internal server error",
            "message": "An unexpected error occurred. Please check server logs."
        }
    )


# Include routers
# Todos los routers con prefijo /api para consistencia con el frontend
app.include_router(health.router, prefix="/api", tags=["Health"])
app.include_router(auth.router, prefix="/api/auth", tags=["Authentication"])
app.include_router(admin.router, prefix="/api/admin", tags=["Admin"])

# New PipesHub-style connectors router (v2 endpoints: /connect, /callback, /disconnect, /status, /sync)
# IMPORTANTE: Montar PRIMERO el router v2 para que tenga prioridad sobre el legacy
try:
    from backend.src.api.routers import connectors_v2
    app.include_router(connectors_v2.router, prefix="/api/connectors", tags=["Connectors V2"])
    logger.info("Connectors V2 router loaded successfully")
except (ImportError, Exception) as e:
    logger.warning(f"Could not load connectors_v2 router: {e}")
    pass  # connectors_v2 may not exist yet or have errors

# Legacy connectors router (mantener para compatibilidad, montar DESPUES del v2)
app.include_router(connectors.router, prefix="/api/connectors", tags=["Connectors"])
app.include_router(sources.router, prefix="/api/sources", tags=["Sources"])
app.include_router(documents.router, prefix="/api/documents", tags=["Documents"])
app.include_router(query.router, prefix="/api/query", tags=["Query"])
app.include_router(embeddings.router, prefix="/api/embeddings", tags=["Embeddings"])
app.include_router(chats.router, prefix="/api/chats", tags=["Chats"])
app.include_router(stats.router, prefix="/api/stats", tags=["Stats"])
app.include_router(profile.router, prefix="/api/auth/profile", tags=["Profile"])
app.include_router(company_settings.router, tags=["Company Settings"])
app.include_router(analysis.router, tags=["Analysis"])
app.include_router(signals.router, prefix="/api/signals", tags=["Signals"])
app.include_router(sync_progress.router, prefix="/api", tags=["Sync Progress"])
app.include_router(export.router, prefix="/api", tags=["Export"])

# Router específico para consultas de Gmail (threads, mensajes, filtros)
if gmail_router is not None:
    app.include_router(gmail_router.router, prefix="/api", tags=["Gmail"])

# Debug routers - only in development environment
if settings.environment == "development":
    if qdrant_test is not None:
        app.include_router(qdrant_test.router, prefix="/api/qdrant", tags=["Qdrant Test"])
    if test_background is not None:
        app.include_router(test_background.router, prefix="/api", tags=["Test"])
    if universal_debug is not None:
        app.include_router(universal_debug.router, prefix="/api/debug", tags=["Universal Debug"])


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "message": "PipesHub-Lite API",
        "version": "1.0.0",
        "docs": "/docs",
        "environment": settings.environment
    }


@app.on_event("startup")
async def startup_event():
    """Validar configuración al iniciar."""
    logger.info("Starting PipesHub-Lite API")
    logger.info(f"Environment: {settings.environment}")
    
    # Validar configuración crítica
    if settings.environment == "production":
        if settings.jwt_secret_key == "dev-secret-key-change-in-production-minimo-32-caracteres":
            logger.critical("JWT_SECRET_KEY is using default value in production!")
            raise ValueError("JWT_SECRET_KEY must be changed in production")
        
        if "*" in settings.cors_origins:
            logger.critical("CORS allows all origins in production!")
            raise ValueError("CORS must be configured with specific origins in production")
    
    logger.info("Configuration validated successfully")


@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup al cerrar."""
    logger.info("Shutting down PipesHub-Lite API")

