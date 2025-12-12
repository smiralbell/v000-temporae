# Script para iniciar TODO el sistema en ventanas PowerShell visibles
# Uso: .\start.ps1

$scriptPath = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $scriptPath

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "INICIANDO SISTEMA COMPLETO" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# 1. Verificar Docker
Write-Host "1. Verificando Docker..." -ForegroundColor Yellow
try {
    docker ps | Out-Null
    Write-Host "   [OK] Docker esta corriendo" -ForegroundColor Green
} catch {
    Write-Host "   [WARNING] Docker no responde" -ForegroundColor Yellow
}
Write-Host ""

# 2. Iniciar servicios Docker
Write-Host "2. Iniciando servicios Docker..." -ForegroundColor Yellow
docker-compose up -d
Write-Host "   [OK] Servicios Docker iniciados" -ForegroundColor Green
Write-Host ""

# 3. Esperar que los servicios estén listos
Write-Host "3. Esperando que los servicios esten listos..." -ForegroundColor Yellow
Start-Sleep -Seconds 5
Write-Host "   [OK] Servicios listos" -ForegroundColor Green
Write-Host ""

# 4. Detener procesos existentes
Write-Host "4. Deteniendo procesos existentes..." -ForegroundColor Yellow
Get-Process | Where-Object {$_.ProcessName -like "*uvicorn*"} | Stop-Process -Force -ErrorAction SilentlyContinue
Write-Host "   [OK] Procesos detenidos" -ForegroundColor Green
Write-Host ""

# 5. Abrir ventana para Backend
Write-Host "5. Abriendo ventana para BACKEND..." -ForegroundColor Yellow
Start-Sleep -Seconds 2

$tempBackendScript = Join-Path $env:TEMP "start_backend.ps1"
$backendScriptContent = @"
# Backend Startup Script
`$ErrorActionPreference = "Continue"

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "INICIANDO BACKEND (FastAPI)" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

Set-Location "$scriptPath"
Write-Host "Directorio: `$(Get-Location)" -ForegroundColor Gray
Write-Host ""

# Activar entorno virtual
Write-Host "Activando entorno virtual..." -ForegroundColor Yellow
`$venvPath = "$scriptPath\venv\Scripts\Activate.ps1"
if (Test-Path `$venvPath) {
    & `$venvPath
    Start-Sleep -Milliseconds 500
    if (`$env:VIRTUAL_ENV) {
        Write-Host "[OK] Entorno virtual activado" -ForegroundColor Green
    } else {
        `$env:VIRTUAL_ENV = "$scriptPath\venv"
        `$env:PATH = "$scriptPath\venv\Scripts;" + `$env:PATH
        Write-Host "[OK] Entorno virtual activado manualmente" -ForegroundColor Green
    }
} else {
    Write-Host "[ERROR] Entorno virtual no encontrado" -ForegroundColor Red
    Write-Host "Presiona cualquier tecla para cerrar..." -ForegroundColor Yellow
    `$null = `$Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")
    exit 1
}
Write-Host ""

# Verificar .env
if (-not (Test-Path ".env")) {
    if (Test-Path "env.example") {
        Copy-Item "env.example" ".env"
        Write-Host "[OK] Creado .env desde env.example" -ForegroundColor Green
    }
}

Write-Host "Iniciando uvicorn..." -ForegroundColor Yellow
Write-Host "Puerto: http://localhost:8000" -ForegroundColor Cyan
Write-Host "Docs: http://localhost:8000/docs" -ForegroundColor Cyan
Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

uvicorn backend.src.api.main:app --host 0.0.0.0 --port 8000 --reload

Write-Host ""
Write-Host "Backend detenido. Presiona cualquier tecla para cerrar..." -ForegroundColor Yellow
`$null = `$Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")
"@

$backendScriptContent | Out-File -FilePath $tempBackendScript -Encoding UTF8
Start-Process powershell.exe -ArgumentList "-NoExit", "-File", "`"$tempBackendScript`""
Start-Sleep -Seconds 3

# 6. Abrir ventana para Frontend
Write-Host ""
Write-Host "6. Abriendo ventana para FRONTEND..." -ForegroundColor Yellow
Start-Sleep -Seconds 2

$tempFrontendScript = Join-Path $env:TEMP "start_frontend.ps1"
$frontendScriptContent = @"
# Frontend Startup Script
`$ErrorActionPreference = "Stop"

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "INICIANDO FRONTEND (React/Vite)" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

Set-Location "$scriptPath\frontend"

if (-not (Test-Path "node_modules")) {
    Write-Host "Instalando dependencias..." -ForegroundColor Yellow
    npm install
    if (`$LASTEXITCODE -ne 0) {
        Write-Host "[ERROR] Error instalando dependencias" -ForegroundColor Red
        Write-Host "Presiona cualquier tecla para cerrar..." -ForegroundColor Yellow
        `$null = `$Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")
        exit 1
    }
    Write-Host "[OK] Dependencias instaladas" -ForegroundColor Green
    Write-Host ""
}

Write-Host "Iniciando Vite..." -ForegroundColor Yellow
Write-Host "Puerto: http://localhost:5173" -ForegroundColor Cyan
Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

npm run dev

Write-Host ""
Write-Host "Frontend detenido. Presiona cualquier tecla para cerrar..." -ForegroundColor Yellow
`$null = `$Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")
"@

$frontendScriptContent | Out-File -FilePath $tempFrontendScript -Encoding UTF8
Start-Process powershell.exe -ArgumentList "-NoExit", "-File", "`"$tempFrontendScript`""

Write-Host ""
Write-Host "========================================" -ForegroundColor Green
Write-Host "SISTEMA INICIADO" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green
Write-Host ""
Write-Host "Se han abierto 2 ventanas PowerShell:" -ForegroundColor Cyan
Write-Host "  - Una para el BACKEND (FastAPI)" -ForegroundColor White
Write-Host "  - Una para el FRONTEND (React/Vite)" -ForegroundColor White
Write-Host ""
Write-Host "URLs:" -ForegroundColor Cyan
Write-Host "  Backend:  http://localhost:8000" -ForegroundColor White
Write-Host "  Frontend: http://localhost:5173" -ForegroundColor White
Write-Host "  Docs:     http://localhost:8000/docs" -ForegroundColor White
Write-Host ""
Write-Host "Los logs apareceran en las ventanas PowerShell abiertas" -ForegroundColor Yellow
Write-Host ""

