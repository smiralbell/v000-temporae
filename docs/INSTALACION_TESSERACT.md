# Instalación de Tesseract OCR

El Universal Parser requiere **Tesseract OCR** para procesar imágenes y documentos escaneados.

## ✅ Verificar si está instalado

```bash
# Windows (PowerShell)
tesseract --version

# Linux/Mac
tesseract --version
```

Si muestra la versión, ya está instalado. Si no, sigue las instrucciones abajo.

---

## 🪟 Windows

### Opción 1: Instalador oficial (Recomendado)

1. **Descargar instalador:**
   - https://github.com/UB-Mannheim/tesseract/wiki
   - Descargar la versión más reciente (ej: `tesseract-ocr-w64-setup-5.x.x.exe`)

2. **Instalar:**
   - Ejecutar el instalador
   - **IMPORTANTE**: Durante la instalación, seleccionar:
     - ✅ Spanish language data
     - ✅ English language data
   - Instalar en la ubicación por defecto (normalmente `C:\Program Files\Tesseract-OCR`)

3. **Agregar al PATH (si no se agregó automáticamente):**
   ```powershell
   # Verificar si está en PATH
   $env:Path -split ';' | Select-String -Pattern "Tesseract"
   
   # Si no aparece, agregar manualmente:
   [Environment]::SetEnvironmentVariable("Path", $env:Path + ";C:\Program Files\Tesseract-OCR", "User")
   ```

4. **Verificar instalación:**
   ```powershell
   tesseract --version
   # Debe mostrar: tesseract 5.x.x
   ```

### Opción 2: Chocolatey

```powershell
# Instalar Chocolatey (si no lo tienes)
Set-ExecutionPolicy Bypass -Scope Process -Force; [System.Net.ServicePointManager]::SecurityProtocol = [System.Net.ServicePointManager]::SecurityProtocol -bor 3072; iex ((New-Object System.Net.WebClient).DownloadString('https://community.chocolatey.org/install.ps1'))

# Instalar Tesseract
choco install tesseract --params '/Language:spa+eng'
```

---

## 🐧 Linux (Ubuntu/Debian)

```bash
sudo apt update
sudo apt install -y tesseract-ocr tesseract-ocr-spa tesseract-ocr-eng
```

Verificar:
```bash
tesseract --version
```

---

## 🍎 macOS

```bash
# Con Homebrew
brew install tesseract tesseract-lang

# Verificar
tesseract --version
```

---

## 🐳 Docker (Si usas Docker para el backend)

Si planeas ejecutar el backend en Docker, necesitas crear un Dockerfile que incluya Tesseract:

```dockerfile
FROM python:3.11-slim

# Instalar Tesseract y dependencias
RUN apt-get update && apt-get install -y \
    tesseract-ocr \
    tesseract-ocr-spa \
    tesseract-ocr-eng \
    poppler-utils \
    && rm -rf /var/lib/apt/lists/*

# Resto de tu Dockerfile...
```

---

## ✅ Verificar que funciona con Python

Después de instalar Tesseract, verifica que Python puede usarlo:

```python
import pytesseract
print(pytesseract.get_tesseract_version())
```

Si funciona, verás la versión. Si no, revisa:
1. Tesseract está instalado
2. Está en el PATH del sistema
3. `pytesseract` puede encontrarlo

---

## 🔧 Configuración manual del path (si es necesario)

Si `pytesseract` no encuentra Tesseract automáticamente:

```python
# En ocr_service.py o en tu código
import pytesseract

# Windows
pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'

# Linux (normalmente no necesario)
# pytesseract.pytesseract.tesseract_cmd = '/usr/bin/tesseract'
```

---

## 🚨 Problemas comunes

### "TesseractNotFoundError"
- **Causa**: Tesseract no está instalado o no está en PATH
- **Solución**: Instalar Tesseract y agregarlo al PATH

### "No such file or directory: 'tesseract'"
- **Causa**: Tesseract no está en PATH
- **Solución**: Agregar Tesseract al PATH o configurar `tesseract_cmd` manualmente

### "Error opening data file"
- **Causa**: Faltan los archivos de idioma (spa, eng)
- **Solución**: Reinstalar Tesseract asegurándote de seleccionar los idiomas

---

## 📝 Notas

- **Idiomas soportados**: Español (`spa`) + Inglés (`eng`)
- **Rendimiento**: Tesseract es más lento que APIs en la nube, pero es gratis y funciona offline
- **Alternativas**: Si necesitas mejor precisión, considera usar APIs (Google Vision, AWS Textract)

---

## ✅ Después de instalar

Una vez instalado, reinicia tu aplicación backend y el OCR debería funcionar automáticamente.

El parser detectará automáticamente si Tesseract está disponible y lo usará para:
- Imágenes (PNG, JPEG, etc.)
- PDFs escaneados
- Documentos con poco texto extraíble
