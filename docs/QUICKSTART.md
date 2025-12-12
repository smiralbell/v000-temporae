# Guía de Inicio del Microservicio

Esta guía explica EXACTAMENTE cómo iniciar todo el microservicio desde cero, sin ayuda externa.

---

## 1. PREPARACIÓN

### Programas Necesarios

```bash
# Verificar instalaciones
python --version     # Debe ser Python 3.11+
node --version       # Debe ser Node 18+
docker --version     # Docker Desktop instalado
docker-compose --version
```

**Requisitos mínimos:**
- ✅ Python 3.11 o superior
- ✅ Node.js 18 o superior
- ✅ Docker Desktop (Windows/Mac) o Docker Engine (Linux)
- ✅ Git (para clonar/actualizar)

### Variables de Entorno

**Backend (.env en raíz del proyecto):**

```bash
# Copiar plantilla
cp env.example .env
```

Variables MÍNIMAS necesarias:

```bash
DATABASE_URL=postgresql+asyncpg://pipeshub:pipeshub_password@localhost:5432/pipeshub
DATABASE_SYNC_URL=postgresql://pipeshub:pipeshub_password@localhost:5432/pipeshub
QDRANT_URL=http://localhost:6333
REDIS_URL=redis://localhost:6379/0

JWT_SECRET_KEY=generar-con-comando-abajo
TOKEN_ENCRYPTION_KEY=generar-con-comando-abajo
OPENROUTER_API_KEY=tu-api-key-de-openrouter

CORS_ORIGINS=http://localhost:5173,http://localhost:3000
```

**Generar claves:**

```bash
# JWT Secret Key
python -c "import secrets; print(secrets.token_urlsafe(32))"

# Token Encryption Key
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

**Frontend (NO necesita .env):**
El frontend usa configuración en `frontend/src/` directamente.

### Verificar Configuración

```bash
# Verificar que todo está listo
python scripts/utils/verify_setup.py
```

Este script verifica:
- ✅ Variables de entorno configuradas
- ✅ Docker corriendo
- ✅ Dependencias instaladas

---

## 2. INICIAR LOS SERVICIOS

### OPCIÓN A: Inicio Automático (Recomendado)

**Windows PowerShell:**

```powershell
# Desde la raíz del proyecto
.\start.ps1
```

Este script:
1. Inicia Docker (PostgreSQL, Qdrant, Redis)
2. Abre ventana para Backend
3. Abre ventana para Frontend
4. Muestra logs en cada ventana

**Linux/Mac:**

```bash
# Desde la raíz del proyecto
./start.sh
```

**URLs resultantes:**
- Frontend: http://localhost:5173
- Backend: http://localhost:8000
- API Docs: http://localhost:8000/docs
- Qdrant Dashboard: http://localhost:6333/dashboard

### OPCIÓN B: Inicio Manual

**1. Iniciar Docker:**
```bash
docker-compose up -d
```

**2. Iniciar Backend:**
```bash
# Windows
venv\Scripts\activate
uvicorn backend.src.api.main:app --reload

# Linux/Mac
source venv/bin/activate
uvicorn backend.src.api.main:app --reload
```

**3. Iniciar Frontend:**
```bash
cd frontend
npm install  # Solo la primera vez
npm run dev
```

**URLs:**
- Frontend: http://localhost:5173
- API: http://localhost:8000
- API Docs: http://localhost:8000/docs
- Qdrant: http://localhost:6333/dashboard

---

## 3. PRIMER USO

### Crear Usuario Admin

```bash
python scripts/utils/create_admin.py
```

Sigue las instrucciones para crear el primer usuario administrador.

### Conectar Google Drive

1. Ve a [Google Cloud Console](https://console.cloud.google.com)
2. Crea proyecto o selecciona uno existente
3. Habilita **Google Drive API**
4. Crea credenciales OAuth 2.0:
   - Tipo: Aplicación web
   - URI de redirección: `http://localhost:8000/api/connectors/callback`
5. Copia `Client ID` y `Client Secret` a `.env`
6. Desde el frontend, ve a "Connections" y haz clic en "Connect" junto a Google Drive

---

## 4. VERIFICAR QUE TODO FUNCIONA

### Health Check

```bash
curl http://localhost:8000/health
```

Debería responder:
```json
{
  "status": "healthy",
  "services": {
    "database": "connected",
    "vector_db": "connected"
  }
}
```

### Verificar Qdrant

```bash
python scripts/utils/verify_qdrant.py
```

### Verificar Base de Datos

```bash
# Conectar a PostgreSQL
docker exec -it pipeshub_postgres psql -U pipeshub -d pipeshub

# Verificar tablas
\dt
```

---

## 5. TROUBLESHOOTING

Si algo no funciona, consulta:
- **[TROUBLESHOOTING.md](TROUBLESHOOTING.md)** - Problemas comunes y soluciones
- Ver `env.example` en la raíz del proyecto para todas las variables de entorno

---

**Última actualización**: 2025-01-XX

