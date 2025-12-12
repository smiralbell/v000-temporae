# Problemas Comunes

## OAuth no funciona

### Error: "Redirect URI mismatch"
**Causa**: La URI en `.env` no coincide con Google Cloud Console  
**Solución**:
```bash
# Verificar en .env
GOOGLE_REDIRECT_URI=http://localhost:8000/api/connectors/callback

# Debe ser EXACTAMENTE igual en Google Cloud Console
```

### Error: "Invalid client"
**Causa**: `GOOGLE_CLIENT_ID` incorrecto  
**Solución**: Copiar correctamente desde Google Cloud Console → Credenciales

### Token expira constantemente
**Causa**: `refresh_token` no se guarda o es inválido  
**Solución**: Desconectar y volver a conectar el conector desde la UI

---

## Qdrant no responde

### Error: Connection refused port 6333
**Verificar**:
```bash
docker ps | grep qdrant
curl http://localhost:6333/health
```

**Solución**:
```bash
docker-compose restart qdrant
```

### Colección no existe
**Síntoma**: Error al buscar  
**Solución**: La colección se crea automáticamente al indexar el primer documento

---

## Chunks duplicados o vacíos

### Chunks duplicados en Qdrant
**Causa**: IDs generados en lugar de IDs reales de PostgreSQL  
**Verificación**: Los IDs de Qdrant deben coincidir con `chunks.id` en PostgreSQL  
**Solución**: Actualizar código para usar `chunk_id_map` real

### Solo se genera 1 chunk
**Causa**: Documento muy pequeño o parsing extrajo poco texto  
**Verificación**: Ver logs `[INGESTION] [STEP 2]`  
**Solución**: Verificar que el documento tenga contenido suficiente (> 100 caracteres)

---

## Sincronización falla

### Sync queda en estado "syncing"
**Causa**: Worker murió durante sync  
**Solución**:
```sql
UPDATE connectors SET sync_status = 'idle' WHERE id = 'uuid';
```

### Documentos no se procesan
**Verificar**:
1. Logs de ingestion: `grep "INGESTION" logs/*.log`
2. Estado en BD: `SELECT processing_status FROM documents;`
3. Workers corriendo: `ps aux | grep python`

**Solución**: Reiniciar workers o re-emitir evento

---

## Embeddings fallan

### Error: "OPENROUTER_API_KEY not configured"
**Solución**:
```bash
# Agregar a .env
OPENROUTER_API_KEY=sk-or-v1-...
```

### Error: Timeout en embeddings
**Causa**: Batch muy grande o API lenta  
**Solución**: Reducir `BATCH_SIZE_EMBEDDINGS` en constants.py

---

## Backend no arranca

### Error: "Database connection refused"
**Verificar**:
```bash
docker ps | grep postgres
```

**Solución**:
```bash
docker-compose up -d postgres
```

### Error: "JWT_SECRET_KEY too short"
**Solución**:
```bash
# Generar clave válida
python -c "import secrets; print(secrets.token_urlsafe(32))"

# Agregar a .env
JWT_SECRET_KEY=clave-generada-aqui
```

---

## Frontend no conecta

### Error: CORS origin not allowed
**Solución**:
```bash
# En .env
CORS_ORIGINS=http://localhost:5173,http://localhost:3000
```

### Error 502 Bad Gateway
**Causa**: Backend no está corriendo  
**Verificar**:
```bash
curl http://localhost:8000/health
```

---

## Logs útiles

```bash
# Backend
tail -f logs/backend.log | grep ERROR

# Ingestion
tail -f logs/backend.log | grep INGESTION

# Sync
tail -f logs/backend.log | grep "Sync"

# Docker logs
docker-compose logs -f qdrant
docker-compose logs -f postgres
```

---

**Última actualización**: 2025-01-XX

