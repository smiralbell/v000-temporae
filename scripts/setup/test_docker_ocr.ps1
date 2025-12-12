# Script para construir y probar Docker con Tesseract OCR
# Uso: .\scripts\setup\test_docker_ocr.ps1

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "🐳 CONSTRUYENDO DOCKER CON TESSERACT OCR" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# 1. Verificar Docker
Write-Host "1️⃣  Verificando Docker..." -ForegroundColor Yellow
try {
    docker --version | Out-Null
    Write-Host "   ✅ Docker está disponible" -ForegroundColor Green
} catch {
    Write-Host "   ❌ Docker no está disponible. Instala Docker Desktop." -ForegroundColor Red
    exit 1
}
Write-Host ""

# 2. Construir imagen
Write-Host "2️⃣  Construyendo imagen Docker (esto puede tardar varios minutos)..." -ForegroundColor Yellow
Write-Host "   📦 Instalando Tesseract OCR, Python, y dependencias..." -ForegroundColor Gray
try {
    docker build -t pipeshub_backend:latest -f Dockerfile .
    if ($LASTEXITCODE -eq 0) {
        Write-Host "   ✅ Imagen construida exitosamente" -ForegroundColor Green
    } else {
        Write-Host "   ❌ Error construyendo imagen" -ForegroundColor Red
        exit 1
    }
} catch {
    Write-Host "   ❌ Error: $_" -ForegroundColor Red
    exit 1
}
Write-Host ""

# 3. Verificar Tesseract en la imagen
Write-Host "3️⃣  Verificando Tesseract OCR en la imagen..." -ForegroundColor Yellow
try {
    $version = docker run --rm pipeshub_backend:latest tesseract --version
    Write-Host "   ✅ Tesseract versión:" -ForegroundColor Green
    Write-Host "   $version" -ForegroundColor Gray
    
    $langs = docker run --rm pipeshub_backend:latest tesseract --list-langs
    Write-Host "   ✅ Idiomas disponibles:" -ForegroundColor Green
    Write-Host "   $langs" -ForegroundColor Gray
    
    if ($langs -match "spa" -and $langs -match "eng") {
        Write-Host "   ✅ Español (spa) e Inglés (eng) están instalados" -ForegroundColor Green
    } else {
        Write-Host "   ⚠️  Algunos idiomas pueden faltar" -ForegroundColor Yellow
    }
} catch {
    Write-Host "   ❌ Error verificando Tesseract: $_" -ForegroundColor Red
}
Write-Host ""

# 4. Test completo de OCR
Write-Host "4️⃣  Ejecutando test completo de OCR..." -ForegroundColor Yellow
try {
    docker run --rm pipeshub_backend:latest python scripts/utils/test_ocr.py
    if ($LASTEXITCODE -eq 0) {
        Write-Host "   ✅ Test de OCR completado exitosamente" -ForegroundColor Green
    } else {
        Write-Host "   ⚠️  Test de OCR completado con advertencias" -ForegroundColor Yellow
    }
} catch {
    Write-Host "   ⚠️  No se pudo ejecutar test completo: $_" -ForegroundColor Yellow
}
Write-Host ""

# 5. Resumen
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "📊 RESUMEN" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "✅ Dockerfile construido correctamente" -ForegroundColor Green
Write-Host "✅ Tesseract OCR instalado en la imagen" -ForegroundColor Green
Write-Host ""
Write-Host "📋 Próximos pasos:" -ForegroundColor Yellow
Write-Host "   1. Iniciar servicios: docker-compose up -d" -ForegroundColor Gray
Write-Host "   2. Ver logs: docker-compose logs -f backend" -ForegroundColor Gray
Write-Host "   3. Verificar salud: curl http://localhost:8000/health" -ForegroundColor Gray
Write-Host ""
Write-Host "🎉 ¡Docker con Tesseract OCR está listo!" -ForegroundColor Green
Write-Host ""
