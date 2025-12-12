"""
Módulo: Configuration Management
Propósito: Gestión centralizada de todas las configuraciones del sistema
Dependencias: pydantic-settings, python-dotenv
Expone: Settings (clase principal de configuración), get_settings (singleton)

Este módulo maneja todas las variables de entorno y configuraciones del sistema
usando Pydantic para validación automática de tipos y valores.

Características:
- Validación automática de tipos y rangos
- Carga desde .env automática
- Valores por defecto seguros
- Validación estricta de seguridad (JWT, claves, CORS)

Ejemplo de uso:
    from backend.src.config import get_settings
    
    settings = get_settings()
    print(settings.database_url)
    print(settings.openrouter_api_key)
"""
from pydantic_settings import BaseSettings
from pydantic import Field, field_validator
from typing import Optional
import os
import secrets
import logging

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    """
    Configuración principal de la aplicación con validación Pydantic.
    
    Todas las variables de entorno se cargan automáticamente desde .env.
    Los valores se validan según tipos y constraints definidos.
    
    Categorías de configuración:
    - Base de datos (PostgreSQL)
    - Vector DB (Qdrant)
    - Redis (caché)
    - JWT y seguridad
    - OAuth2 (Google, Notion, Slack)
    - Embeddings y LLM (OpenRouter, OpenAI)
    - Storage
    - Logging
    - API y CORS
    - Rate limiting
    - Workers
    
    Ver docs/config.md para documentación completa.
    """
    
    # Database - NO valores por defecto inseguros
    database_url: Optional[str] = Field(
        default=None,
        description="PostgreSQL async connection URL"
    )
    database_sync_url: Optional[str] = Field(
        default=None,
        description="PostgreSQL sync connection URL"
    )
    
    # Vector DB
    qdrant_url: str = Field(
        default="http://localhost:6333",
        description="Qdrant server URL"
    )
    use_pgvector: bool = False
    
    # Redis
    redis_url: Optional[str] = Field(
        default="redis://localhost:6379/0",
        description="Redis connection URL"
    )
    
    # JWT - Validación estricta
    jwt_secret_key: Optional[str] = Field(
        default=None,
        description="JWT secret key (minimum 32 characters, required in production)"
    )
    jwt_algorithm: str = Field(
        default="HS256",
        description="JWT algorithm"
    )
    jwt_expiration_hours: int = Field(
        default=24,
        ge=1,
        le=168,  # Max 1 week
        description="JWT expiration in hours"
    )
    
    # OAuth2 - Google
    google_client_id: Optional[str] = None
    google_client_secret: Optional[str] = None
    google_redirect_uri: Optional[str] = None
    
    # OAuth2 - Notion
    notion_client_id: Optional[str] = None
    notion_client_secret: Optional[str] = None
    notion_redirect_uri: Optional[str] = None
    
    # OAuth2 - Slack
    slack_client_id: Optional[str] = None
    slack_client_secret: Optional[str] = None
    slack_redirect_uri: Optional[str] = None
    
    # Embeddings - OpenRouter (Recomendado)
    openrouter_api_key: Optional[str] = None
    openrouter_embedding_model: str = "openai/text-embedding-3-small"
    # Modelos de chat - Optimizados para velocidad y calidad
    openrouter_chat_model: str = "google/gemini-flash-2.5"  # Modelo rápido y de alta calidad (recomendado - versión 2.5)
    openrouter_chat_model_fast: str = "google/gemini-flash-2.5"  # Modelo ultra rápido (versión 2.5)
    openrouter_chat_model_quality: str = "openai/gpt-4o-mini"  # Modelo para máxima calidad
    
    # Embeddings - OpenAI (Alternativa)
    openai_api_key: Optional[str] = None
    
    # Storage
    storage_path: str = Field(
        default="./storage",
        description="Local storage path"
    )
    storage_type: str = Field(
        default="local",
        description="Storage type: local | s3"
    )
    
    # Logging
    log_level: str = Field(
        default="INFO",
        description="Logging level: DEBUG, INFO, WARNING, ERROR, CRITICAL"
    )
    log_json: bool = Field(
        default=False,
        description="Use JSON format for logs (production)"
    )
    
    # API
    api_host: str = Field(
        default="0.0.0.0",
        description="API host"
    )
    api_port: int = Field(
        default=8000,
        ge=1,
        le=65535,
        description="API port"
    )
    
    # CORS - SEGURIDAD CRÍTICA
    cors_origins: str = Field(
        default="http://localhost:5173,http://localhost:3000",
        description="Comma-separated list of allowed CORS origins"
    )
    cors_allow_credentials: bool = Field(
        default=True,
        description="Allow credentials in CORS"
    )
    
    # Workers
    worker_concurrency: int = Field(
        default=4,
        ge=1,
        le=32,
        description="Worker concurrency"
    )
    
    # Token Encryption
    token_encryption_key: Optional[str] = Field(
        default=None,
        description="Fernet key for token encryption (generate with: python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\")"
    )
    
    # Rate Limiting
    rate_limit_per_minute: int = Field(
        default=60,
        ge=1,
        description="Rate limit: requests per minute per IP"
    )
    rate_limit_per_hour: int = Field(
        default=1000,
        ge=1,
        description="Rate limit: requests per hour per IP"
    )
    
    # Environment
    environment: str = Field(
        default="development",
        description="Environment: development | staging | production"
    )
    
    @field_validator("jwt_secret_key")
    @classmethod
    def validate_jwt_secret_key(cls, v: Optional[str], info) -> str:
        """Validar que JWT secret key sea fuerte."""
        environment = info.data.get("environment", "development")
        
        if not v:
            if environment == "production":
                raise ValueError("JWT_SECRET_KEY is required in production")
            # En desarrollo, generar uno aleatorio
            logger.warning("JWT_SECRET_KEY not set, generating random key for development")
            return secrets.token_urlsafe(32)
        
        if len(v) < 32:
            raise ValueError("JWT_SECRET_KEY must be at least 32 characters long")
        
        if environment == "production" and v == "dev-secret-key-change-in-production-minimo-32-caracteres":
            raise ValueError("JWT_SECRET_KEY must be changed from default value in production")
        
        return v
    
    @field_validator("database_url", "database_sync_url")
    @classmethod
    def validate_database_urls(cls, v: Optional[str], info) -> str:
        """Validar URLs de base de datos."""
        if not v:
            environment = info.data.get("environment", "development")
            if environment == "production":
                raise ValueError("Database URL is required in production")
            # En desarrollo, usar valores por defecto locales
            if "database_url" in info.field_name:
                return "postgresql+asyncpg://pipeshub:pipeshub_password@localhost:5432/pipeshub"
            else:
                return "postgresql://pipeshub:pipeshub_password@localhost:5432/pipeshub"
        
        # Validar que no tenga credenciales débiles en producción
        if "production" in v.lower() or info.data.get("environment") == "production":
            if "pipeshub_password" in v or "password" in v.lower():
                logger.warning("Database URL contains default password - change in production")
        
        return v
    
    @property
    def cors_origins_list(self) -> list:
        """Obtener lista de origins permitidos para CORS."""
        if self.cors_origins == "*":
            if self.environment == "production":
                logger.warning("CORS allows all origins in production - security risk!")
            return ["*"]
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]
    
    class Config:
        env_file = ".env"
        case_sensitive = False
        extra = "ignore"  # Ignorar variables extra no definidas


settings = Settings()


def get_settings() -> Settings:
    """
    Get settings singleton instance.
    
    Returns:
        Settings instance
    """
    return settings
