# Script simple para verificar Docker
Write-Host "Verificando Docker..." -ForegroundColor Yellow

# Verificar si Docker está disponible
try {
    $dockerVersion = docker --version 2>&1
    Write-Host "Docker disponible: $dockerVersion" -ForegroundColor Green
} catch {
    Write-Host "Docker NO está disponible" -ForegroundColor Red
    exit 1
}

# Verificar si la imagen existe
Write-Host "`nVerificando imagen pipeshub_backend..." -ForegroundColor Yellow
$imageExists = docker images pipeshub_backend:latest --format "{{.Repository}}:{{.Tag}}" 2>&1
if ($imageExists -match "pipeshub_backend:latest") {
    Write-Host "✅ Imagen existe: $imageExists" -ForegroundColor Green
    
    # Verificar Tesseract
    Write-Host "`nVerificando Tesseract..." -ForegroundColor Yellow
    $tesseractVersion = docker run --rm pipeshub_backend:latest tesseract --version 2>&1
    Write-Host "Tesseract: $tesseractVersion" -ForegroundColor Green
    
    $langs = docker run --rm pipeshub_backend:latest tesseract --list-langs 2>&1
    Write-Host "Idiomas: $langs" -ForegroundColor Green
} else {
    Write-Host "❌ Imagen NO existe. Necesita construirse." -ForegroundColor Red
    Write-Host "Ejecuta: docker-compose build backend" -ForegroundColor Yellow
}
