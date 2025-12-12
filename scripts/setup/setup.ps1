# Script de setup para Windows PowerShell
# Uso: .\scripts\setup\setup.ps1

$scriptPath = Split-Path -Parent $MyInvocation.MyCommand.Path
$projectPath = Split-Path -Parent $scriptPath

Set-Location $projectPath

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "SETUP DEL PROYECTO" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# 1. Crear venv
if (-not (Test-Path "venv")) {
    Write-Host "Creando entorno virtual..." -ForegroundColor Yellow
    python -m venv venv
    Write-Host "[OK] Entorno virtual creado" -ForegroundColor Green
}

# 2. Activar venv
Write-Host "Activando entorno virtual..." -ForegroundColor Yellow
& "venv\Scripts\Activate.ps1"

# 3. Instalar dependencias
Write-Host "Instalando dependencias..." -ForegroundColor Yellow
pip install -r requirements.txt
Write-Host "[OK] Dependencias instaladas" -ForegroundColor Green

# 4. Crear .env si no existe
if (-not (Test-Path ".env")) {
    if (Test-Path "env.example") {
        Copy-Item "env.example" ".env"
        Write-Host "[OK] .env creado desde env.example" -ForegroundColor Green
        Write-Host "[WARNING] Edita .env con tus valores" -ForegroundColor Yellow
    }
}

# 5. Iniciar Docker
Write-Host "Iniciando Docker..." -ForegroundColor Yellow
docker-compose up -d
Write-Host "[OK] Docker iniciado" -ForegroundColor Green

# 6. Migraciones
Write-Host "Ejecutando migraciones..." -ForegroundColor Yellow
alembic upgrade head
Write-Host "[OK] Migraciones ejecutadas" -ForegroundColor Green

Write-Host ""
Write-Host "========================================" -ForegroundColor Green
Write-Host "[OK] SETUP COMPLETADO" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green
Write-Host ""
