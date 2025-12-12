"""Database connection and session management."""
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy import create_engine
from sqlalchemy.pool import QueuePool, NullPool
from typing import AsyncGenerator
import logging

from backend.src.config import settings
from backend.src.utils.constants import DB_POOL_SIZE, DB_MAX_OVERFLOW, DB_POOL_TIMEOUT

logger = logging.getLogger(__name__)

# Base para los modelos (también exportado desde models.py)
Base = declarative_base()

# Async engine for FastAPI - OPTIMIZADO con connection pooling
# Para motores asíncronos, no se especifica poolclass (usa NullPool por defecto)
# o se puede usar NullPool explícitamente y configurar pool_size
async_engine = create_async_engine(
    settings.database_url,
    echo=False,
    future=True,
    # No especificar poolclass para async - SQLAlchemy maneja esto automáticamente
    pool_size=DB_POOL_SIZE,
    max_overflow=DB_MAX_OVERFLOW,
    pool_timeout=DB_POOL_TIMEOUT,
    pool_pre_ping=True,  # Verificar conexiones antes de usar
    pool_recycle=3600,  # Reciclar conexiones cada hora
)

# Sync engine for Alembic and workers - OPTIMIZADO
sync_engine = create_engine(
    settings.database_sync_url,
    echo=False,
    poolclass=QueuePool,
    pool_size=DB_POOL_SIZE,
    max_overflow=DB_MAX_OVERFLOW,
    pool_timeout=DB_POOL_TIMEOUT,
    pool_pre_ping=True,
    pool_recycle=3600,
)

# Session factories
AsyncSessionLocal = async_sessionmaker(
    async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)

SessionLocal = sessionmaker(
    sync_engine,
    autocommit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Dependency for FastAPI to get database session."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


def get_db_session():
    """Get sync database session for workers."""
    return SessionLocal()

