# 📝 Conversión a Markdown - Universal Parser

## 🎯 Objetivo

**Convertir TODOS los documentos a Markdown de alta calidad** con soporte completo de:
- ✅ **Tablas** en formato Markdown estándar
- ✅ **Imágenes** con referencias o base64
- ✅ **Headings** con niveles correctos
- ✅ **Listas** ordenadas y no ordenadas
- ✅ **Párrafos** preservando estructura

---

## 🏗️ Arquitectura

### 1. UniversalParser - Generación Automática de Markdown

El `UniversalParser` ahora **genera automáticamente Markdown** en el método `_ensure_consistent_structure()`:

```python
structured = {
    "headings": [...],
    "paragraphs": [...],
    "tables": [...],
    "lists": [...],
    "images": [...],
    "markdown": "..."  # ✅ Generado automáticamente
}
```

### 2. Método `_to_markdown()`

Convierte toda la estructura parseada a Markdown:

- **Headings**: `# Título`, `## Subtítulo`, etc.
- **Párrafos**: Texto preservando saltos de línea
- **Tablas**: Formato Markdown estándar con `|` y `---`
- **Listas**: `- item` o `1. item`
- **Imágenes**: `![alt](url)` o `![alt](data:image/png;base64,...)`

### 3. Método `_table_to_markdown()`

Convierte tablas a formato Markdown:

```markdown
| Header 1 | Header 2 | Header 3 |
| --- | --- | --- |
| Cell 1 | Cell 2 | Cell 3 |
| Cell 4 | Cell 5 | Cell 6 |
```

**Características**:
- Headers automáticos (primera fila o campo `headers`)
- Separador `---` correcto
- Limpieza de celdas (None → "", saltos de línea → espacios)
- Límite de 100 filas por tabla

### 4. Método `_image_to_markdown()`

Convierte imágenes a formato Markdown:

- **Con URL**: `![alt text](https://example.com/image.png)`
- **Con Base64**: `![alt text](data:image/png;base64,...)`
- **Solo alt**: `![alt text]`

---

## 📊 Soporte por Tipo de Archivo

### ✅ DOCX (Word)
- **Tablas**: Extraídas correctamente con headers
- **Imágenes**: Extraídas de relaciones del documento
- **Headings**: Detectados por estilos
- **Markdown**: Generado automáticamente

### ✅ PDF
- **Tablas**: Extraídas con Unstructured.io o pdfminer
- **Imágenes**: Por ahora vacías (se puede mejorar con OCR)
- **Headings**: Detectados por formato
- **Markdown**: Generado con estructura preservada

### ✅ Excel (XLS, XLSX, CSV, ODS)
- **Tablas**: Convertidas a Markdown con todas las hojas
- **Headers**: Primera fila o campo `headers`
- **Markdown**: Cada hoja como tabla separada

### ✅ HTML
- **Tablas**: Extraídas de `<table>`, `<thead>`, `<tbody>`
- **Imágenes**: Extraídas de `<img>` con `src` y `alt`
- **Headings**: `<h1>` a `<h6>`
- **Markdown**: Generado preservando estructura

### ✅ PowerPoint (PPTX)
- **Imágenes**: Extraídas de formas con imágenes
- **Slides**: Convertidos a secciones
- **Markdown**: Generado con estructura de diapositivas

### ✅ Otros Formatos
- **RTF, ODT, LaTeX, JSON, XML**: Convertidos a Markdown básico
- **Imágenes**: Extraídas cuando es posible

---

## 🔄 Flujo de Procesamiento

```
1. Parser extrae estructura:
   {
     "headings": [...],
     "paragraphs": [...],
     "tables": [...],
     "images": [...]
   }

2. _ensure_consistent_structure() genera:
   {
     ...estructura...,
     "markdown": "# Título\n\nPárrafo...\n\n| Tabla | ..."
   }

3. IngestionService usa markdown:
   - Si hay markdown → lo usa directamente
   - Si no → genera desde paragraphs (fallback)

4. ChunkerService:
   - Si hay markdown → chunking por secciones preservando tablas/imágenes
   - Si no → chunking tradicional por paragraphs
```

---

## 📝 Ejemplo de Markdown Generado

```markdown
# Título Principal

Este es un párrafo de texto normal.

## Subtítulo

Otro párrafo con información importante.

### Tabla de Datos

| Nombre | Edad | Ciudad |
| --- | --- | --- |
| Juan | 25 | Madrid |
| María | 30 | Barcelona |

![Diagrama](https://example.com/diagram.png)

- Item de lista 1
- Item de lista 2
- Item de lista 3
```

---

## ✅ Mejoras Implementadas

### 1. Extracción de Tablas Mejorada

**DOCX**:
- Headers detectados automáticamente
- Filas limpiadas (saltos de línea → espacios)
- Metadata de tabla (índice, número de filas/columnas)

**Excel**:
- Múltiples hojas como tablas separadas
- Headers de primera fila
- Límite de 100 filas por tabla

**HTML**:
- Tablas parseadas con BeautifulSoup
- `<thead>` y `<tbody>` respetados
- Headers automáticos

**Unstructured.io**:
- Tablas desde HTML interno
- Conversión a estructura de filas/headers

### 2. Extracción de Imágenes

**DOCX**:
- Imágenes desde relaciones del documento
- Metadata de posición (página)

**HTML**:
- Imágenes desde `<img>` tags
- URLs y texto alternativo preservados

**PowerPoint**:
- Imágenes desde formas
- Metadata de slide

**Unstructured.io**:
- Imágenes desde elementos Image/Figure
- URLs y metadata preservados

### 3. Chunking Mejorado

**Nuevo método `_chunk_markdown()`**:
- Chunking por secciones (headings)
- Preserva formato Markdown completo
- Tablas e imágenes incluidas en chunks
- Metadata de `has_tables` y `has_images`

**Método `_chunk_tables()` mejorado**:
- Tablas convertidas a Markdown antes de chunking
- Headers incluidos en cada chunk si se divide
- Metadata de formato: `format: 'markdown'`

---

## 🔍 Verificación

Para verificar que el markdown se está generando correctamente:

1. **Logs del parser**:
   ```
   [PARSER] Estructura finalizada: X headings, Y paragraphs, Z tables, W images, N chars markdown
   ```

2. **Logs del ingestion**:
   ```
   [INGESTION] [STEP 1] Usando markdown generado (N caracteres)
   ```

3. **Logs del chunker**:
   ```
   [CHUNKER] Usando markdown generado (N caracteres)
   ```

---

## 📋 Checklist de Formatos

- [x] PDF → Markdown con tablas
- [x] DOCX → Markdown con tablas e imágenes
- [x] Excel → Markdown con tablas (múltiples hojas)
- [x] HTML → Markdown con tablas e imágenes
- [x] PowerPoint → Markdown con imágenes
- [x] CSV → Markdown con tablas
- [x] RTF → Markdown básico
- [x] ODT → Markdown básico
- [x] JSON → Markdown estructurado
- [x] XML → Markdown estructurado
- [x] LaTeX → Markdown con headings
- [x] Markdown → Markdown preservado
- [x] Texto plano → Markdown básico

---

## 🚀 Resultado

**Ahora TODOS los documentos se convierten a Markdown de alta calidad** con:
- ✅ Tablas en formato estándar Markdown
- ✅ Imágenes con referencias correctas
- ✅ Estructura preservada (headings, párrafos, listas)
- ✅ Chunking que preserva formato Markdown
- ✅ Almacenamiento en PostgreSQL/JSON con Markdown completo

---

**Última actualización**: 2025-01-XX
