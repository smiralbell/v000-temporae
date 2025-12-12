# PipesHub-Lite

Sistema de ingesta de documentos, procesamiento RAG y búsqueda vectorial con conectores OAuth2.

[![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.104-green.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18-blue.svg)](https://reactjs.org/)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## 🚀 Inicio Rápido

### Requisitos

**Opción 1: Docker (Recomendado - Tesseract OCR incluido)**
- Docker Desktop
- Docker Compose
- **✅ Tesseract OCR ya está incluido en Docker - no necesitas instalarlo**

**Opción 2: Instalación Local**
- Python 3.11+
- Node.js 18+
- Docker Desktop (para servicios: Postgres, Qdrant, Redis)
- Git
- **Tesseract OCR** (para procesar imágenes y PDFs escaneados)
  - Windows: Ver `docs/INSTALACION_TESSERACT.md` o ejecutar `.\scripts\setup\install_tesseract.ps1`
  - Linux: `sudo apt install tesseract-ocr tesseract-ocr-spa tesseract-ocr-eng`
  - macOS: `brew install tesseract tesseract-lang`

### Instalación

#### Opción 1: Docker (Todo incluido - Tesseract OCR preinstalado) 🐳

```bash
# 1. Clonar repositorio
git clone https://github.com/tu-usuario/microservicio_conexiones.git
cd microservicio_conexiones

# 2. Configurar variables de entorno
cp env.example .env
# Editar .env con tus valores (ver env.example)

# 3. Construir y ejecutar TODO (incluyendo backend con Tesseract OCR)
docker-compose build
docker-compose up -d

# 4. Ejecutar migraciones
docker exec pipeshub_backend alembic upgrade head

# 5. Crear usuario admin (opcional)
docker exec pipeshub_backend python scripts/utils/create_admin.py

# 6. Verificar que Tesseract funciona
docker exec pipeshub_backend python scripts/utils/test_ocr.py

# 7. Instalar dependencias frontend (localmente)
cd frontend
npm install
```

**✅ Tesseract OCR ya está instalado en Docker - no necesitas instalarlo manualmente**

Ver más detalles en: `docs/DOCKER_TESSERACT.md`

#### Opción 2: Instalación Local

```bash
# 1. Clonar repositorio
git clone https://github.com/tu-usuario/microservicio_conexiones.git
cd microservicio_conexiones

# 2. Configurar variables de entorno
cp env.example .env
# Editar .env con tus valores (ver env.example)

# 3. Iniciar servicios Docker (solo BD, Qdrant, Redis)
docker-compose up -d postgres qdrant redis

# 4. Instalar dependencias backend
python -m venv venv
venv\Scripts\activate  # Windows
# source venv/bin/activate  # Linux/Mac
pip install -r requirements.txt

# 4.5. Instalar Tesseract OCR (requerido para OCR)
# Windows:
.\scripts\setup\install_tesseract.ps1
# O ver: docs/INSTALACION_TESSERACT.md

# Verificar instalación:
python scripts/utils/verify_tesseract.py

# 5. Ejecutar migraciones
alembic upgrade head

# 6. Crear usuario admin (opcional)
python scripts/utils/create_admin.py

# 7. Instalar dependencias frontend
cd frontend
npm install
```

### Inicio

**Windows (PowerShell):**
```powershell
.\start.ps1
```

**Linux/Mac:**
```bash
./start.sh
```

**Manual:**
```bash
# Backend
uvicorn backend.src.api.main:app --reload

# Frontend (en otra terminal)
cd frontend
npm run dev
```

**URLs:**
- Frontend: http://localhost:5173
- Backend API: http://localhost:8000
- API Docs: http://localhost:8000/docs
- Qdrant Dashboard: http://localhost:6333/dashboard

---

## ✨ Características

- **Conectores OAuth2**: Google Drive, Notion, Slack
- **Procesamiento Automático**: PDFs, DOCX, Excel, PowerPoint, Google Docs/Sheets/Slides
- **Búsqueda Semántica**: RAG con embeddings (OpenRouter API)
- **Base de Datos Vectorial**: Qdrant para búsqueda por similitud
- **Multi-tenant**: Aislamiento completo por usuario
- **Sincronización Incremental**: Solo procesa documentos nuevos/modificados
- **Progreso en Tiempo Real**: Server-Sent Events (SSE) para feedback visual

---

## 📚 Documentación

- **[QUICKSTART.md](docs/QUICKSTART.md)** - Guía de inicio detallada
- **[ARCHITECTURE.md](docs/ARCHITECTURE.md)** - Arquitectura del sistema
- **[API.md](docs/API.md)** - Documentación de endpoints
- **[DEPLOYMENT.md](docs/DEPLOYMENT.md)** - Guía de despliegue
- **[TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md)** - Solución de problemas
- **env.example** - Variables de entorno (en la raíz del proyecto)

---

## 🏗️ Arquitectura

```
Frontend (React) → Backend (FastAPI) → PostgreSQL + Qdrant
```

**Stack Tecnológico:**
- **Backend**: Python 3.11 + FastAPI
- **Frontend**: React 18 + Vite
- **Database**: PostgreSQL 15
- **Vector DB**: Qdrant
- **Cache**: Redis
- **Auth**: JWT + OAuth2
- **Embeddings**: OpenRouter API (text-embedding-3-small)

---

## 🔧 Configuración

### Variables de Entorno Principales

```bash
# Base de datos
DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/pipeshub
QDRANT_URL=http://localhost:6333
REDIS_URL=redis://localhost:6379/0

# Seguridad
JWT_SECRET_KEY=<generar-con-secrets>
TOKEN_ENCRYPTION_KEY=<generar-con-fernet>

# Embeddings
OPENROUTER_API_KEY=<tu-api-key>

# OAuth2
GOOGLE_CLIENT_ID=<tu-client-id>
GOOGLE_CLIENT_SECRET=<tu-client-secret>
GOOGLE_REDIRECT_URI=http://localhost:8000/api/connectors/callback
```

Ver `env.example` para todas las variables de entorno.

---

## 🧪 Testing

```bash
# Ejecutar tests
pytest

# Con cobertura
pytest --cov=backend/src tests/
```

---

## 📦 Estructura del Proyecto

```
microservicio_conexiones/
├── backend/          # Backend FastAPI
│   └── src/
│       ├── api/      # Endpoints
│       ├── connectors/  # OAuth2 connectors
│       ├── ingestion/   # Pipeline de ingesta
│       ├── rag/         # Sistema RAG
│       └── vector/      # Qdrant integration
├── frontend/        # Frontend React
├── docs/            # Documentación
├── scripts/         # Scripts de utilidad
└── tests/           # Tests unitarios
```

---

## 🤝 Contribuir

1. Fork el proyecto
2. Crea una rama (`git checkout -b feature/AmazingFeature`)
3. Commit tus cambios (`git commit -m 'Add some AmazingFeature'`)
4. Push a la rama (`git push origin feature/AmazingFeature`)
5. Abre un Pull Request

---

## 📄 Licencia

Este proyecto está bajo la Licencia MIT - ver [LICENSE](LICENSE) para más detalles.

---

## 🙏 Agradecimientos

- [FastAPI](https://fastapi.tiangolo.com/)
- [Qdrant](https://qdrant.tech/)
- [OpenRouter](https://openrouter.ai/)
- [React](https://reactjs.org/)

---

**Versión**: 1.0.0  
**Última actualización**: 2025-01-XX
