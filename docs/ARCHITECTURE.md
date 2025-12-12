# Arquitectura del Sistema

## Visión General

PipesHub-Lite es un sistema de ingesta de documentos, procesamiento RAG y búsqueda vectorial con conectores OAuth2. Conecta fuentes externas (Google Drive, Notion), procesa documentos automáticamente y permite buscarlos con lenguaje natural usando RAG.

## Problema que Resuelve

- **Sin PipesHub**: Documentos dispersos en múltiples plataformas, búsqueda manual, sin contexto
- **Con PipesHub**: Documentos centralizados, búsqueda semántica, respuestas con fuentes citadas

## Arquitectura General

```
┌─────────────┐
│   Frontend  │ (React + Vite)
└──────┬──────┘
       │ HTTP/REST
┌──────┴───────────────────┐
│   Backend (FastAPI)      │
│  ┌────────────────────┐  │
│  │ API Layer          │  │
│  │  - Auth           │  │
│  │  - Connectors     │  │
│  │  - Query/RAG      │  │
│  └────────┬───────────┘  │
│  ┌────────┴───────────┐  │
│  │ Service Layer      │  │
│  │  - Sync Service   │  │
│  │  - Ingestion      │  │
│  │  - RAG Service    │  │
│  └────────┬───────────┘  │
│  ┌────────┴───────────┐  │
│  │ Core Layer         │  │
│  │  - Parsers        │  │
│  │  - Chunking       │  │
│  │  - Embeddings     │  │
│  └────────┬───────────┘  │
└───────────┼──────────────┘
            │
  ┌─────────┴──────────┐
  │                    │
┌─┴──────┐    ┌───────┴────┐
│ PostgreSQL│  │   Qdrant   │
│ (Metadata)│  │  (Vectors) │
└───────────┘  └────────────┘
```

## Componentes Principales

### API Layer
- **FastAPI**: Framework REST
- **JWT Auth**: Autenticación
- **OAuth2**: Conectores externos
- **CORS**: Configurado para frontend

### Service Layer

**SyncService**
- Sincroniza conectores
- Refresca tokens OAuth2
- Emite eventos de documentos

**IngestionService**
- Pipeline de 6 pasos
- Procesamiento asíncrono
- Manejo de errores y reintentos

**RAGService**
- Búsqueda híbrida (vector + keyword)
- Re-ranking con LLM
- Respuestas con citas

### Core Layer

**Parsers**
- UniversalParser: Múltiples formatos
- Extracción de estructura semántica

**Chunking**
- División semántica
- Metadata rica por chunk

**Embeddings**
- OpenRouter API
- Batch processing
- Caché inteligente

### Data Layer

**PostgreSQL**
- Metadatos de documentos
- Chunks con IDs reales
- Sync logs
- ACL

**Qdrant**
- Vectores de chunks
- Colección por usuario
- Búsqueda semántica

## Fuentes de Datos Soportadas

### Google Drive (Operativo)
- PDFs, DOCX, Google Docs, Sheets, Slides
- Sincronización incremental automática
- Hereda permisos de Drive

### Notion (En desarrollo)
- Páginas y bases de datos
- Conversión a Markdown
- Sincronización de cambios

### File Upload (Operativo)
- Subida directa de archivos
- Procesamiento inmediato
- Sin OAuth necesario

## Flujos Principales

### Sincronización
```
Usuario → Sync Button → Backend valida → Lista docs → Emite eventos → Workers procesan
```

### Búsqueda RAG
```
Query → Embedding → Qdrant search → Rerank → Comprimir → LLM → Response
```

### OAuth2
```
Usuario → OAuth URL → Autoriza → Callback → Tokens → Guarda encriptado
```

## Casos de Uso

- Búsqueda en documentación interna
- Knowledge base con fuentes citadas
- Asistente basado en documentos propios
- Centro de información empresarial

---

**Última actualización**: 2025-01-XX

