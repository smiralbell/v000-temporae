#!/bin/bash
# Script para iniciar TODO el sistema (Linux/Mac)
# Uso: ./start.sh

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "========================================"
echo "INICIANDO SISTEMA COMPLETO"
echo "========================================"
echo ""

# 1. Verificar Docker
echo "1. Verificando Docker..."
if docker ps > /dev/null 2>&1; then
    echo "   [OK] Docker esta corriendo"
else
    echo "   [WARNING] Docker no responde"
fi
echo ""

# 2. Iniciar servicios Docker
echo "2. Iniciando servicios Docker..."
docker-compose up -d
echo "   [OK] Servicios Docker iniciados"
echo ""

# 3. Esperar que los servicios estén listos
echo "3. Esperando que los servicios esten listos..."
sleep 5
echo "   [OK] Servicios listos"
echo ""

# 4. Detener procesos existentes
echo "4. Deteniendo procesos existentes..."
pkill -f "uvicorn" || true
pkill -f "vite" || true
echo "   [OK] Procesos detenidos"
echo ""

# 5. Iniciar Backend
echo "5. Iniciando BACKEND..."
if [ ! -d "venv" ]; then
    echo "   [ERROR] Entorno virtual no encontrado"
    echo "   Ejecuta: python -m venv venv && source venv/bin/activate && pip install -r requirements.txt"
    exit 1
fi

# Verificar .env
if [ ! -f ".env" ]; then
    if [ -f "env.example" ]; then
        cp env.example .env
        echo "   [OK] Creado .env desde env.example"
    fi
fi

# Iniciar backend en background
(
    cd "$SCRIPT_DIR"
    source venv/bin/activate
    echo "   [OK] Backend iniciado en http://localhost:8000"
    uvicorn backend.src.api.main:app --host 0.0.0.0 --port 8000 --reload
) &
BACKEND_PID=$!

sleep 3

# 6. Iniciar Frontend
echo ""
echo "6. Iniciando FRONTEND..."
cd "$SCRIPT_DIR/frontend"

if [ ! -d "node_modules" ]; then
    echo "   Instalando dependencias..."
    npm install
    echo "   [OK] Dependencias instaladas"
    echo ""
fi

# Iniciar frontend en background
(
    cd "$SCRIPT_DIR/frontend"
    echo "   [OK] Frontend iniciado en http://localhost:5173"
    npm run dev
) &
FRONTEND_PID=$!

echo ""
echo "========================================"
echo "SISTEMA INICIADO"
echo "========================================"
echo ""
echo "Backend PID: $BACKEND_PID"
echo "Frontend PID: $FRONTEND_PID"
echo ""
echo "URLs:"
echo "  Backend:  http://localhost:8000"
echo "  Frontend: http://localhost:5173"
echo "  Docs:     http://localhost:8000/docs"
echo ""
echo "Presiona Ctrl+C para detener todos los servicios"
echo ""

# Esperar señales
trap "kill $BACKEND_PID $FRONTEND_PID 2>/dev/null; exit" INT TERM
wait

