# Script de instalación automática de Tesseract OCR para Windows
# Uso: .\scripts\setup\install_tesseract.ps1

$ErrorActionPreference = "Continue"

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "INSTALACIÓN DE TESSERACT OCR" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# Verificar si ya está instalado
Write-Host "1. Verificando si Tesseract ya está instalado..." -ForegroundColor Yellow
try {
    $version = tesseract --version 2>&1
    if ($LASTEXITCODE -eq 0) {
        Write-Host "   ✅ Tesseract ya está instalado: $($version[0])" -ForegroundColor Green
        Write-Host ""
        Write-Host "   Verificando integración con Python..." -ForegroundColor Yellow
        python scripts/utils/verify_tesseract.py
        exit 0
    }
} catch {
    Write-Host "   ⚠️  Tesseract no encontrado, procediendo con instalación..." -ForegroundColor Yellow
}
Write-Host ""

# Método 1: Intentar con Chocolatey
Write-Host "2. Intentando instalación con Chocolatey..." -ForegroundColor Yellow
try {
    $chocoVersion = choco --version 2>&1
    if ($LASTEXITCODE -eq 0) {
        Write-Host "   ✅ Chocolatey encontrado: $chocoVersion" -ForegroundColor Green
        Write-Host "   📦 Instalando Tesseract con Chocolatey..." -ForegroundColor Yellow
        
        # Instalar Tesseract con idiomas español e inglés
        choco install tesseract --params '/Language:spa+eng' -y
        
        if ($LASTEXITCODE -eq 0) {
            Write-Host "   ✅ Tesseract instalado exitosamente con Chocolatey" -ForegroundColor Green
            Write-Host ""
            
            # Refrescar PATH
            $env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User")
            
            Write-Host "3. Verificando instalación..." -ForegroundColor Yellow
            Start-Sleep -Seconds 2
            python scripts/utils/verify_tesseract.py
            
            exit 0
        } else {
            Write-Host "   ⚠️  Chocolatey falló, intentando método alternativo..." -ForegroundColor Yellow
        }
    }
} catch {
    Write-Host "   ⚠️  Chocolatey no disponible, usando método alternativo..." -ForegroundColor Yellow
}
Write-Host ""

# Método 2: Instalación manual con instrucciones
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "INSTALACIÓN MANUAL REQUERIDA" -ForegroundColor Yellow
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Chocolatey no está disponible. Sigue estos pasos:" -ForegroundColor Yellow
Write-Host ""
Write-Host "OPCIÓN A: Instalar Chocolatey primero" -ForegroundColor Cyan
Write-Host "   Ejecuta en PowerShell (como Administrador):" -ForegroundColor White
Write-Host '   Set-ExecutionPolicy Bypass -Scope Process -Force; [System.Net.ServicePointManager]::SecurityProtocol = [System.Net.ServicePointManager]::SecurityProtocol -bor 3072; iex ((New-Object System.Net.WebClient).DownloadString("https://community.chocolatey.org/install.ps1"))' -ForegroundColor Gray
Write-Host ""
Write-Host "   Luego ejecuta este script nuevamente." -ForegroundColor White
Write-Host ""
Write-Host "OPCIÓN B: Instalación manual" -ForegroundColor Cyan
Write-Host "   1. Descarga Tesseract desde:" -ForegroundColor White
Write-Host "      https://github.com/UB-Mannheim/tesseract/wiki" -ForegroundColor Blue
Write-Host ""
Write-Host "   2. Ejecuta el instalador (.exe)" -ForegroundColor White
Write-Host ""
Write-Host "   3. IMPORTANTE: Durante la instalación, selecciona:" -ForegroundColor Yellow
Write-Host "      ✅ Spanish language data" -ForegroundColor Green
Write-Host "      ✅ English language data" -ForegroundColor Green
Write-Host ""
Write-Host "   4. Instala en la ubicación por defecto" -ForegroundColor White
Write-Host "      (normalmente: C:\Program Files\Tesseract-OCR)" -ForegroundColor Gray
Write-Host ""
Write-Host "   5. Después de instalar, ejecuta:" -ForegroundColor White
Write-Host "      python scripts/utils/verify_tesseract.py" -ForegroundColor Gray
Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# Intentar abrir el navegador con el link de descarga
$response = Read-Host "¿Quieres abrir el navegador para descargar Tesseract? (S/N)"
if ($response -eq "S" -or $response -eq "s" -or $response -eq "Y" -or $response -eq "y") {
    Start-Process "https://github.com/UB-Mannheim/tesseract/wiki"
    Write-Host "   ✅ Navegador abierto" -ForegroundColor Green
}

Write-Host ""
Write-Host "📖 Para más información, consulta: docs/INSTALACION_TESSERACT.md" -ForegroundColor Cyan
Write-Host ""
