# 🐳 Docker con Tesseract OCR

## ✅ Tesseract OCR Instalado en Docker

El **Dockerfile** ahora incluye **Tesseract OCR** con los idiomas español e inglés preinstalados.

---

## 🚀 Uso Rápido

### Construir y ejecutar

```bash
# Construir la imagen
docker-compose build

# Iniciar todos los servicios (incluyendo backend con OCR)
docker-compose up -d

# Ver logs del backend
docker-compose logs -f backend
```

### Modo desarrollo (con hot-reload)

```bash
# Usar docker-compose.dev.yml
docker-compose -f docker-compose.dev.yml up --build
```

---

## 📋 Verificar que Tesseract funciona

### Dentro del contenedor

```bash
# Entrar al contenedor
docker exec -it pipeshub_backend bash

# Verificar Tesseract
tesseract --version

# Verificar idiomas
tesseract --list-langs

# Debe mostrar: eng, osd, spa (y otros)
```

### Desde el host

```bash
# Ejecutar script de diagnóstico
docker exec pipeshub_backend python scripts/utils/test_ocr.py
```

---

## 🏗️ Estructura del Dockerfile

El Dockerfile incluye:

1. **Base**: Python 3.11-slim
2. **Tesseract OCR**: Instalado con apt-get
3. **Idiomas**: Español (spa) e Inglés (eng)
4. **Poppler**: Para pdf2image (conversión PDF → imagen)
5. **Dependencias del sistema**: libmagic, libjpeg, etc.
6. **Dependencias Python**: Desde requirements.txt

---

## 🔧 Configuración

### Variables de entorno

El backend en Docker usa estas variables (desde `.env` o docker-compose.yml):

```env
DATABASE_URL=postgresql+asyncpg://pipeshub:pipeshub_password@postgres:5432/pipeshub
DATABASE_SYNC_URL=postgresql://pipeshub:pipeshub_password@postgres:5432/pipeshub
QDRANT_URL=http://qdrant:6333
REDIS_URL=redis://redis:6379/0
JWT_SECRET_KEY=tu-secret-key
TOKEN_ENCRYPTION_KEY=tu-encryption-key
OPENROUTER_API_KEY=tu-api-key
CORS_ORIGINS=http://localhost:5173
```

### Volúmenes

- `./backend:/app/backend` - Código del backend (para desarrollo)
- `./logs:/app/logs` - Logs de la aplicación

---

## 🐛 Solución de Problemas

### Problema: "Tesseract no encontrado"

**Solución**: Reconstruir la imagen:
```bash
docker-compose build --no-cache backend
docker-compose up -d backend
```

### Problema: "Idiomas no disponibles"

**Solución**: Verificar en el contenedor:
```bash
docker exec pipeshub_backend tesseract --list-langs
```

Si faltan idiomas, el Dockerfile los instala. Si no aparecen, reconstruir:
```bash
docker-compose build --no-cache backend
```

### Problema: "OCR muy lento"

**Solución**: 
- El OCR es inherentemente lento
- Para desarrollo, considera ejecutar el backend fuera de Docker
- Para producción, el OCR funciona correctamente en Docker

### Problema: "Backend no inicia"

**Solución**:
1. Verificar logs: `docker-compose logs backend`
2. Verificar que los servicios dependientes estén listos:
   ```bash
   docker-compose ps
   ```
3. Verificar variables de entorno en `.env`

---

## 📊 Comandos Útiles

### Ver logs
```bash
docker-compose logs -f backend
```

### Reiniciar backend
```bash
docker-compose restart backend
```

### Reconstruir backend
```bash
docker-compose build backend
docker-compose up -d backend
```

### Ejecutar comandos en el contenedor
```bash
# Migraciones
docker exec pipeshub_backend alembic upgrade head

# Crear admin
docker exec pipeshub_backend python scripts/utils/create_admin.py

# Test OCR
docker exec pipeshub_backend python scripts/utils/test_ocr.py
```

### Verificar salud del servicio
```bash
curl http://localhost:8000/health
```

---

## 🎯 Desarrollo vs Producción

### Desarrollo

**Opción 1**: Ejecutar backend fuera de Docker (recomendado para desarrollo)
```bash
# Solo servicios de base de datos
docker-compose up -d postgres qdrant redis

# Backend localmente
uvicorn backend.src.api.main:app --reload
```

**Opción 2**: Usar docker-compose.dev.yml (con hot-reload)
```bash
docker-compose -f docker-compose.dev.yml up
```

### Producción

```bash
# Construir imagen optimizada
docker-compose build backend

# Iniciar todos los servicios
docker-compose up -d

# Verificar que todo funciona
docker-compose ps
docker-compose logs backend
```

---

## ✅ Verificación Final

Después de construir y ejecutar:

1. **Verificar Tesseract**:
   ```bash
   docker exec pipeshub_backend tesseract --version
   ```

2. **Verificar idiomas**:
   ```bash
   docker exec pipeshub_backend tesseract --list-langs
   ```

3. **Test OCR**:
   ```bash
   docker exec pipeshub_backend python scripts/utils/test_ocr.py
   ```

4. **Verificar API**:
   ```bash
   curl http://localhost:8000/health
   ```

5. **Probar OCR con un documento**:
   - Sube una imagen o PDF escaneado
   - Verifica los logs: `docker-compose logs -f backend`
   - Debe mostrar: `[OCR] ✅ Texto extraído: X caracteres`

---

## 🎉 Resultado

**Ahora Tesseract OCR está completamente integrado en Docker**:
- ✅ Instalado automáticamente al construir la imagen
- ✅ Idiomas español e inglés incluidos
- ✅ Funciona sin configuración adicional
- ✅ Listo para desarrollo y producción

**No necesitas instalar Tesseract en tu sistema host** - todo está en Docker.

---

**Última actualización**: 2025-01-XX
