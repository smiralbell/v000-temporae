# API Endpoints

## Autenticación

Todos los endpoints requieren JWT excepto `/health` y callbacks OAuth2.

```bash
Authorization: Bearer <jwt_token>
```

---

## Health Check

```bash
curl http://localhost:8000/health
```

Response:
```json
{
  "status": "healthy",
  "services": {
    "database": "connected",
    "vector_db": "connected"
  }
}
```

---

## Autenticación

### Login
```bash
POST /api/auth/login
Content-Type: application/json

{
  "email": "user@example.com",
  "password": "password"
}
```

### Registro
```bash
POST /api/auth/register
Content-Type: application/json

{
  "email": "user@example.com",
  "password": "password",
  "full_name": "John Doe"
}
```

---

## Conectores

### Listar Conectores
```bash
GET /api/connectors
Authorization: Bearer <token>
```

### Conectar Google Drive
```bash
GET /api/connectors/google-drive/connect
Authorization: Bearer <token>
```

### Sincronizar
```bash
POST /api/sources/sync
Authorization: Bearer <token>
Content-Type: application/json

{
  "connector_id": "uuid",
  "sync_type": "incremental"
}
```

---

## Documentos

### Listar Documentos
```bash
GET /api/documents
Authorization: Bearer <token>
```

### Buscar Documentos
```bash
GET /api/documents?q=search_term
Authorization: Bearer <token>
```

---

## Query RAG

### Hacer Pregunta
```bash
POST /api/query
Authorization: Bearer <token>
Content-Type: application/json

{
  "query": "¿Qué dice el documento sobre devoluciones?",
  "top_k": 10
}
```

Response:
```json
{
  "response": "Las devoluciones se aceptan en 30 días [1]. Se requiere recibo [2].",
  "sources": [
    {
      "chunk_id": "uuid",
      "content": "...",
      "document_title": "Política de Devoluciones",
      "page_number": 5
    }
  ],
  "confidence": 0.92
}
```

---

## Progreso de Sincronización

### Obtener Progreso (SSE)
```bash
GET /api/sync-progress?connector_id=uuid
Authorization: Bearer <token>
Accept: text/event-stream
```

---

Para documentación completa de todos los endpoints, ver:
http://localhost:8000/docs (Swagger UI)

---

**Última actualización**: 2025-01-XX

