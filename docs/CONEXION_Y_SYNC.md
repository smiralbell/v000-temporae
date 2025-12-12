# Conexión de Herramientas y Proceso de Sync (Resumen Compacto)

## 1. Conexión de una Herramienta

### Desde el Frontend
- Usuario selecciona herramienta (Google Drive, Gmail, Notion, etc.)
- Frontend llama `POST /api/connectors/connect` con `{type: "google_drive", config: {}}`

### En el Backend
- **Endpoint**: `backend/src/api/routers/connectors_v2.py` → `@router.post("/connect")`
- **Servicio**: `ConnectorService.connect()` crea registro en tabla `connectors`
- **OAuth**: Genera URL de autorización con `state` token (CSRF protection)

### Almacenamiento en PostgreSQL
- **Tabla**: `connectors`
- **Campos guardados**:
  - `id` (connector_id, UUID)
  - `tenant_id` (UUID)
  - `type` (google_drive, gmail, notion, etc.)
  - `oauth_token` (JSONB encriptado con `encrypt_token()`)
  - `is_active` (boolean)
  - `config` (JSONB con configuración)

### Protección de Tokens
- `access_token` y `refresh_token` se encriptan antes de guardar
- Función: `backend/src/auth/token_encryption.py` → `encrypt_token()`
- Al cargar: `TokenManagerV2.load_token()` desencripta automáticamente

### OAuth Callback
- Proveedor redirige a `GET /api/connectors/callback?code=...&state=...`
- Backend valida `state`, intercambia `code` por tokens
- Guarda tokens encriptados vía `TokenManagerV2.save_token()`
- Activa conector: `is_active = true`

### Desconexión
- Endpoint: `POST /api/connectors/{connector_id}/disconnect`
- Acción: `is_active = false`, `oauth_token = null`
- No elimina registros históricos (documents, chunks, sync logs)

---

## 2. Arquitectura Universal (Resumen)

### Tablas Universales
- **`universal_documents`**: Archivos (PDF, DOCX, Google Docs, Notion pages)
- **`universal_messages`**: Emails (Gmail), mensajes (Slack)
- **`universal_records`**: Registros estructurados (CRM, tickets)
- **`universal_events`**: Eventos de calendario (Google Calendar)

### Por qué es Universal
- Mismo formato de metadata para todas las fuentes
- Clave única: `(tenant_id, external_id, source)`
- Upsert idempotente: no crea duplicados
- Metadata rica en campo `payload` (JSONB)

### Metadata Mínima Obligatoria
- `tenant_id`: Aislamiento multi-tenant
- `external_id`: ID del item en la herramienta externa
- `source`: Nombre de la fuente (gmail, google_drive, notion)
- `connector_type`: Tipo de conector usado
- `status_general`: Estado (active, archived, deleted)

### Implementación
- **Upsert**: `backend/src/universal/repository.py` → `upsert_universal_document()`
- **Mappers**: `backend/src/universal/mappers.py` → transforma datos externos a formato universal

---

*[Documento completo - ver versión anterior para contenido completo]*
