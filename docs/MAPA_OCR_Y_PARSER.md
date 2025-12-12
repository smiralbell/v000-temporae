# 🗺️ Mapa Completo: OCR y Universal Parser

**Guía completa del sistema de parsing y OCR del microservicio**

---

## 📋 Índice

1. [Arquitectura General](#arquitectura-general)
2. [Universal Parser](#universal-parser)
3. [OCR Service](#ocr-service)
4. [Flujo de Procesamiento](#flujo-de-procesamiento)
5. [Formatos Soportados](#formatos-soportados)
6. [Instalación y Configuración](#instalación-y-configuración)
7. [Troubleshooting](#troubleshooting)
8. [Mejoras Futuras](#mejoras-futuras)

---

## 🏗️ Arquitectura General

```
┌─────────────────────────────────────────────────────────────┐
│                    UNIVERSAL PARSER                          │
│  (backend/src/parsers/universal_parser.py)                  │
│                                                              │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  Estrategia de Parsing en Cascada:                  │  │
│  │  1. Unstructured.io (si disponible)                 │  │
│  │  2. Parser específico optimizado                      │  │
│  │  3. Fallback genérico                                 │  │
│  │  4. Texto puro (último recurso)                      │  │
│  └──────────────────────────────────────────────────────┘  │
│                                                              │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  OCR Service (backend/src/parsers/ocr_service.py)   │  │
│  │  - Tesseract OCR (local)                              │  │
│  │  - Detección automática de path (Windows)             │  │
│  │  - Soporte multiidioma (spa + eng)                   │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

---

## 🔧 Universal Parser

### Ubicación
- **Archivo**: `backend/src/parsers/universal_parser.py`
- **Clase**: `UniversalParser`

### Características Principales

#### ✅ Detección de Tipos de Archivo
- **python-magic**: Detección precisa por magic bytes
- **Detección por extensión**: Fallback inteligente
- **Magic bytes mejorados**: Soporta 50+ formatos
- **Múltiples métodos**: Cascada de detección

#### ✅ Formatos Soportados (50+)

**Documentos de Oficina:**
- PDF (con OCR híbrido)
- DOCX, DOC (legacy)
- RTF
- ODT, ODS, ODP (OpenDocument)
- XLS, XLSX, CSV
- PPT, PPTX

**Imágenes:**
- PNG, JPEG, GIF, BMP, TIFF, WEBP, HEIC
- OCR automático con Tesseract

**Archivos Comprimidos:**
- ZIP (extracción recursiva)
- TAR, GZ
- Procesamiento de archivos dentro de comprimidos

**Emails:**
- .eml (RFC822)
- .msg (Outlook)
- Extracción de metadatos

**Formatos de Texto:**
- TXT, LOG
- HTML, XML
- Markdown (.md)
- JSON
- LaTeX (.tex)
- CSV

### Métodos Principales

```python
# Método principal
async def parse(content: bytes, mime_type: Optional[str] = None, filename: Optional[str] = None) -> Dict[str, Any]

# Parsers específicos
async def _parse_pdf_brutal(content: bytes) -> Dict[str, Any]
async def _parse_document_brutal(content: bytes, mime_type: str) -> Dict[str, Any]
async def _parse_excel_brutal(content: bytes, mime_type: str) -> Dict[str, Any]
async def _parse_archive(content: bytes, filename: Optional[str] = None) -> Dict[str, Any]
async def _parse_email(content: bytes) -> Dict[str, Any]
```

### Estructura de Salida

```python
{
    "headings": [
        {"text": "...", "level": 1, "page": 1}
    ],
    "paragraphs": [
        {"text": "...", "page": 1, "source": "pdf-text"}
    ],
    "tables": [
        {"rows": [...], "headers": [...]}
    ],
    "lists": [
        {"text": "..."}
    ],
    "metadata": {
        "type": "pdf",
        "parser": "hybrid",
        "used_ocr": True,
        "total_pages": 10
    }
}
```

---

## 🔍 OCR Service

### Ubicación
- **Archivo**: `backend/src/parsers/ocr_service.py`
- **Clase**: `OCRService`

### Características

#### ✅ Detección Automática
- Busca Tesseract en ubicaciones comunes (Windows)
- Configura path automáticamente si no está en PATH
- Verifica disponibilidad al inicializar

#### ✅ Métodos Principales

```python
# Extraer texto de imagen
async def extract_text_from_image(image_bytes: bytes) -> str

# Extraer texto de PDF completo (todas las páginas)
async def extract_text_from_pdf_images(pdf_bytes: bytes) -> str

# Extraer texto de página específica de PDF
async def extract_text_from_pdf_page(pdf_bytes: bytes, page_num: int) -> str

# Verificar si archivo necesita OCR
def needs_ocr(mime_type: str, content: bytes) -> bool
```

#### ✅ Configuración Automática (Windows)

El servicio busca Tesseract en:
1. `C:\Program Files\Tesseract-OCR\tesseract.exe`
2. `C:\Program Files (x86)\Tesseract-OCR\tesseract.exe`
3. `C:\Users\{USERNAME}\AppData\Local\Programs\Tesseract-OCR\tesseract.exe`

---

## 🔄 Flujo de Procesamiento

### PDF con Texto Nativo

```
PDF → PyPDF2/pdfminer → Extraer texto → ✅ Listo
```

### PDF Escaneado (Solo Imágenes)

```
PDF → PyPDF2 (poco texto) → Detectar necesidad OCR → 
PDF → pdf2image → Convertir a imágenes → 
Tesseract OCR → Extraer texto → ✅ Listo
```

### PDF Híbrido (Texto + Imágenes)

```
PDF → PyPDF2 (extraer texto) → 
Por cada página:
  - Si tiene texto suficiente → Usar texto
  - Si tiene poco texto → OCR de esa página
  - Combinar texto + OCR → ✅ Listo
```

### Imágenes

```
Imagen → PIL Image → Tesseract OCR → Extraer texto → ✅ Listo
```

### Archivos Comprimidos

```
ZIP/TAR → Extraer archivos → 
Por cada archivo:
  → Universal Parser (recursivo) → 
  → Combinar resultados → ✅ Listo
```

---

## 📦 Formatos Soportados

### ✅ Completamente Soportados

| Formato | Extensión | Parser | OCR | Notas |
|---------|-----------|--------|-----|-------|
| PDF | .pdf | PyPDF2, pdfminer | ✅ | Híbrido texto+OCR |
| Word | .docx | python-docx | ❌ | Estilos, tablas |
| Word Legacy | .doc | python-docx | ❌ | Intentos múltiples |
| RTF | .rtf | striprtf | ❌ | Parsing completo |
| OpenDocument | .odt, .ods, .odp | odfpy | ❌ | Formato completo |
| Excel | .xls, .xlsx | openpyxl, pandas | ❌ | Tablas estructuradas |
| PowerPoint | .ppt, .pptx | python-pptx | ❌ | Diapositivas |
| CSV | .csv | pandas | ❌ | Tablas |
| HTML | .html, .htm | BeautifulSoup | ❌ | Estructura preservada |
| XML | .xml | ElementTree | ❌ | Estructura preservada |
| Markdown | .md | Parser propio | ❌ | Headings detectados |
| JSON | .json | json | ❌ | Estructura preservada |
| LaTeX | .tex | Parser propio | ❌ | Secciones detectadas |
| Texto | .txt, .log | Encoding detection | ❌ | Múltiples encodings |
| Imágenes | .png, .jpg, .gif, .bmp, .tiff, .webp | PIL | ✅ | OCR automático |
| Email | .eml, .msg | email | ❌ | Metadatos + cuerpo |
| ZIP | .zip | zipfile | ❌ | Extracción recursiva |
| TAR | .tar, .gz | tarfile | ❌ | Extracción recursiva |

### ⚠️ Parcialmente Soportados

- **EPUB**: Detectado pero necesita parser específico
- **RAR, 7Z**: Detectados pero no extraídos (solo ZIP/TAR)

---

## 🛠️ Instalación y Configuración

### 1. Dependencias Python

```bash
pip install -r requirements.txt
```

Dependencias clave:
- `pytesseract==0.3.10` - Wrapper Python para Tesseract
- `pdf2image==1.16.3` - PDF a imagen para OCR
- `Pillow==10.1.0` - Procesamiento de imágenes
- `PyPDF2==3.0.1` - Parsing de PDFs
- `pdfminer.six==20221105` - Extracción mejorada de PDFs
- `python-docx==1.1.0` - Word documents
- `openpyxl==3.1.2` - Excel
- `pandas==2.1.3` - Excel/CSV mejorado
- `odfpy==1.4.1` - OpenDocument
- `striprtf==0.0.26` - RTF
- `beautifulsoup4==4.12.2` - HTML/XML

### 2. Instalar Tesseract OCR

#### Windows (Automático)
```powershell
.\scripts\setup\install_tesseract.ps1
```

#### Windows (Manual)
1. Descargar: https://github.com/UB-Mannheim/tesseract/wiki
2. Instalar seleccionando: Spanish + English
3. Verificar: `python scripts/utils/verify_tesseract.py`

#### Linux
```bash
sudo apt install tesseract-ocr tesseract-ocr-spa tesseract-ocr-eng
```

#### macOS
```bash
brew install tesseract tesseract-lang
```

### 3. Verificar Instalación

```bash
# Verificar Tesseract
python scripts/utils/verify_tesseract.py

# Verificar parser completo
python -c "from backend.src.parsers.universal_parser import UniversalParser; print('OK')"
```

---

## 🔍 Troubleshooting

### Problema: "TesseractNotFoundError"

**Causa**: Tesseract no está instalado o no está en PATH

**Solución**:
1. Instalar Tesseract (ver sección de instalación)
2. Verificar: `tesseract --version`
3. Si está instalado pero no en PATH, el servicio lo detectará automáticamente (Windows)

### Problema: "Error opening data file"

**Causa**: Faltan archivos de idioma (spa, eng)

**Solución**:
1. Reinstalar Tesseract
2. Asegurarse de seleccionar Spanish + English durante instalación

### Problema: PDF no extrae texto

**Causa**: PDF escaneado (solo imágenes)

**Solución**:
1. Verificar que Tesseract está instalado
2. El parser detectará automáticamente y usará OCR
3. Verificar logs: `[OCR] Tesseract OCR disponible`

### Problema: Parser falla completamente

**Causa**: Formato no soportado o archivo corrupto

**Solución**:
1. Verificar logs para ver qué método falló
2. El parser intentará múltiples métodos antes de fallar
3. Último recurso: extracción como texto puro

### Problema: Archivos comprimidos no se procesan

**Causa**: Archivo muy grande o formato no soportado

**Solución**:
1. Verificar tamaño (límite: 500MB)
2. Solo ZIP y TAR están soportados
3. RAR y 7Z no están soportados actualmente

---

## 📊 Logs y Monitoreo

### Logs del Parser

```
[PARSER] Procesando archivo: documento.pdf (application/pdf, 1024.50 KB)
[PARSER] ✓ Parseado exitosamente con: Parser específico optimizado
[PDF] Procesando PDF: 1.50 MB
[PDF] Total de páginas: 10
[PDF] Completado: 10/10 páginas, 8 texto, 2 OCR, 0 mixtas
```

### Logs del OCR

```
[OCR] Tesseract OCR disponible - versión: 5.3.0
[OCR] Tesseract encontrado en: C:\Program Files\Tesseract-OCR\tesseract.exe
[OCR] Procesando imagen con OCR: image/png
```

### Verificar Estado

```python
from backend.src.parsers.ocr_service import OCRService

ocr = OCRService()
print(f"OCR disponible: {ocr.available}")
```

---

## 🚀 Mejoras Futuras

### Corto Plazo
- [ ] Soporte para RAR y 7Z
- [ ] Mejor detección de tablas en PDFs
- [ ] Optimización de OCR para documentos grandes
- [ ] Cache de resultados de OCR

### Medio Plazo
- [ ] Integración con APIs de OCR en la nube (Google Vision, AWS Textract)
- [ ] OCR híbrido: local + nube según necesidad
- [ ] Soporte para más idiomas
- [ ] Procesamiento paralelo de páginas

### Largo Plazo
- [ ] Machine Learning para detección de estructura
- [ ] Extracción de imágenes y gráficos
- [ ] Reconocimiento de formularios
- [ ] Análisis de layout avanzado

---

## 📚 Archivos Relacionados

### Código Principal
- `backend/src/parsers/universal_parser.py` - Parser principal
- `backend/src/parsers/ocr_service.py` - Servicio OCR
- `backend/src/parsers/docling_parser.py` - Parser alternativo (legacy)

### Scripts de Utilidad
- `scripts/utils/verify_tesseract.py` - Verificar instalación OCR
- `scripts/setup/install_tesseract.ps1` - Instalación automática (Windows)

### Documentación
- `docs/INSTALACION_TESSERACT.md` - Guía de instalación OCR
- `docs/UNIVERSAL_PARSER_REDESIGN.md` - Diseño del parser
- `docs/UNIVERSAL_PARSER_REFORCE_AND_ARCHITECTURE.md` - Arquitectura

### Tests
- `tests/test_parsers.py` - Tests del parser

---

## ✅ Checklist de Verificación

Antes de usar el parser en producción:

- [ ] Tesseract OCR instalado y verificado
- [ ] Todas las dependencias Python instaladas
- [ ] Script de verificación ejecutado exitosamente
- [ ] Probar con un PDF escaneado
- [ ] Probar con una imagen con texto
- [ ] Probar con un documento de Office
- [ ] Verificar logs para confirmar funcionamiento
- [ ] Revisar límites de tamaño de archivo
- [ ] Configurar límites de páginas si es necesario

---

## 🎯 Resumen Ejecutivo

**Universal Parser** es un sistema robusto que:
- ✅ Procesa 50+ formatos de archivo
- ✅ Usa OCR híbrido para documentos escaneados
- ✅ Tiene fallbacks en cascada (nunca falla completamente)
- ✅ Extrae estructura (headings, tablas, listas)
- ✅ Preserva metadatos (páginas, hojas, diapositivas)

**OCR Service** es un componente clave que:
- ✅ Detecta Tesseract automáticamente
- ✅ Soporta múltiples idiomas (spa + eng)
- ✅ Procesa imágenes y PDFs escaneados
- ✅ Funciona de forma híbrida (texto + OCR)

**El sistema está listo para producción** una vez instalado Tesseract OCR.

---

**Última actualización**: 2025-01-XX  
**Versión del Parser**: 3.0 BRUTAL  
**Versión del OCR**: 1.0
