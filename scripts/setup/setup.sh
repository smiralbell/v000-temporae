#!/bin/bash
# Script de setup para Linux/Mac
# Uso: ./scripts/setup/setup.sh

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
cd "$PROJECT_DIR"

echo "========================================"
echo "SETUP DEL PROYECTO"
echo "========================================"
echo ""

# 1. Crear venv
if [ ! -d "venv" ]; then
    echo "Creando entorno virtual..."
    python3 -m venv venv
    echo "[OK] Entorno virtual creado"
fi

# 2. Activar venv
echo "Activando entorno virtual..."
source venv/bin/activate

# 3. Instalar dependencias
echo "Instalando dependencias..."
pip install -r requirements.txt
echo "[OK] Dependencias instaladas"

# 4. Crear .env si no existe
if [ ! -f ".env" ]; then
    if [ -f "env.example" ]; then
        cp env.example .env
        echo "[OK] .env creado desde env.example"
        echo "[WARNING] Edita .env con tus valores"
    fi
fi

# 5. Iniciar Docker
echo "Iniciando Docker..."
docker-compose up -d
echo "[OK] Docker iniciado"

# 6. Migraciones
echo "Ejecutando migraciones..."
alembic upgrade head
echo "[OK] Migraciones ejecutadas"

echo ""
echo "========================================"
echo "[OK] SETUP COMPLETADO"
echo "========================================"
echo ""
