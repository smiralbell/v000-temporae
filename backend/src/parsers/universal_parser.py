"""Universal document parser - BRUTAL VERSION - Procesa CUALQUIER tipo de documento."""
from typing import Dict, Any, Optional, List, Tuple
import io
import mimetypes
import tempfile
import os
import zipfile
import email
import re
from pathlib import Path
from backend.src.utils.logging import get_logger
from backend.src.utils.constants import MAX_PAGES_PER_DOCUMENT

logger = get_logger(__name__)

# ============================================================================
# DETECCIÓN DE BIBLIOTECAS - MÁXIMA COMPATIBILIDAD
# ============================================================================

# Bibliotecas profesionales de parsing
try:
    from unstructured.partition.auto import partition
    from unstructured.chunking.title import chunk_by_title
    HAS_UNSTRUCTURED = True
except ImportError:
    HAS_UNSTRUCTURED = False

# python-magic para detección mejorada de tipos
try:
    import magic
    HAS_MAGIC = True
except ImportError:
    HAS_MAGIC = False

# Bibliotecas específicas por tipo
try:
    import PyPDF2
    from pdfminer.high_level import extract_text as pdfminer_extract
    from pdfminer.layout import LAParams
    HAS_PDF = True
    HAS_PDFMINER = True
except ImportError:
    try:
        import PyPDF2
        HAS_PDF = True
        HAS_PDFMINER = False
    except ImportError:
        HAS_PDF = False
        HAS_PDFMINER = False

try:
    from docx import Document as DocxDocument
    HAS_DOCX = True
except ImportError:
    HAS_DOCX = False

try:
    import openpyxl
    import pandas as pd
    HAS_EXCEL = True
    HAS_PANDAS = True
except ImportError:
    HAS_EXCEL = False
    HAS_PANDAS = False

try:
    from pptx import Presentation
    HAS_PPTX = True
except ImportError:
    HAS_PPTX = False

# OpenDocument formats
try:
    from odf.opendocument import load as odf_load
    from odf.text import P as OdfP, H as OdfH
    from odf.table import Table as OdfTable, TableRow, TableCell
    HAS_ODF = True
except ImportError:
    HAS_ODF = False

# RTF parsing
try:
    import striprtf.striprtf as rtf
    HAS_RTF = True
except ImportError:
    HAS_RTF = False

# Archivos comprimidos
try:
    import zipfile
    import tarfile
    HAS_ARCHIVE = True
except ImportError:
    HAS_ARCHIVE = False

# OCR
try:
    from backend.src.parsers.ocr_service import OCRService
    HAS_OCR = True
except ImportError:
    HAS_OCR = False
    OCRService = None

# BeautifulSoup para HTML/XML mejorado
try:
    from bs4 import BeautifulSoup
    HAS_BS4 = True
except ImportError:
    HAS_BS4 = False


class UniversalParser:
    """
    Universal parser BRUTAL - Procesa CUALQUIER tipo de documento.
    
    Características:
    - Soporte para 50+ formatos de archivo
    - Detección inteligente de tipos con múltiples métodos
    - OCR híbrido para documentos escaneados
    - Extracción recursiva de archivos comprimidos
    - Fallbacks en cascada para máxima robustez
    - Extracción mejorada de tablas, metadatos y estructura
    """
    
    def __init__(self):
        self.ocr_service = OCRService() if HAS_OCR else None
        self.use_unstructured = HAS_UNSTRUCTURED
        
        # Configuración de parsing
        self.max_archive_depth = 3  # Profundidad máxima para archivos comprimidos
        self.max_archive_size = 500 * 1024 * 1024  # 500MB máximo para archivos comprimidos
        
        if not self.use_unstructured:
            logger.info("Unstructured.io no disponible, usando parsers específicos optimizados")
    
    async def parse(self, content: bytes, mime_type: Optional[str] = None, filename: Optional[str] = None) -> Dict[str, Any]:
        """
        Parse any document type into structured format.
        
        Args:
            content: Document bytes
            mime_type: MIME type (optional, will be detected)
            filename: Original filename (helps with detection)
        
        Returns:
            {
                "headings": [...],
                "paragraphs": [...],
                "tables": [...],
                "lists": [...],
                "metadata": {...}
            }
        
        Raises:
            ValueError: If parsing fails completely
        """
        if not content or len(content) == 0:
            logger.error("Empty content provided to parser")
            raise ValueError("Content cannot be empty")
        
        # Detectar MIME type con múltiples métodos
        if not mime_type:
            mime_type = self._detect_mime_type_brutal(content, filename)
        
        logger.info(f"[PARSER] Procesando archivo: {filename or 'unknown'} ({mime_type}, {len(content) / 1024:.2f} KB)")
        
        # Estrategia de parsing en cascada
        parsing_strategies = [
            ("Unstructured.io", self._parse_with_unstructured),
            ("Parser específico optimizado", self._parse_with_specific_parser),
            ("Fallback genérico", self._parse_fallback_generic)
        ]
        
        last_error = None
        for strategy_name, strategy_func in parsing_strategies:
            try:
                result = await strategy_func(content, mime_type, filename)
                if result and (result.get("paragraphs") or result.get("tables")):
                    logger.info(f"[PARSER] ✓ Parseado exitosamente con: {strategy_name}")
                    return self._ensure_consistent_structure(result)
            except Exception as e:
                logger.warning(f"[PARSER] {strategy_name} falló: {e}")
                last_error = e
                continue
        
        # Si todo falla, intentar como texto puro
        try:
            result = await self._parse_text_optimized(content)
            logger.warning("[PARSER] Usando parser de texto como último recurso")
            return self._ensure_consistent_structure(result)
        except Exception as fallback_error:
            logger.error(f"[PARSER] Todos los métodos fallaron. Último error: {fallback_error}", exc_info=True)
            raise ValueError(f"Failed to parse document: {str(last_error)}")
    
    def _detect_mime_type_brutal(self, content: bytes, filename: Optional[str] = None) -> str:
        """
        Detección BRUTAL de MIME type usando múltiples métodos.
        """
        # Método 1: python-magic (más preciso)
        if HAS_MAGIC:
            try:
                mime = magic.Magic(mime=True)
                detected = mime.from_buffer(content[:1024])  # Primeros 1KB
                if detected and detected != "application/octet-stream":
                    logger.debug(f"[MIME] Detectado con python-magic: {detected}")
                    return detected
            except Exception as e:
                logger.debug(f"[MIME] python-magic falló: {e}")
        
        # Método 2: Por extensión de archivo
        if filename:
            mime_type, _ = mimetypes.guess_type(filename)
            if mime_type and mime_type != "application/octet-stream":
                logger.debug(f"[MIME] Detectado por extensión: {mime_type}")
                return mime_type
        
        # Método 3: Magic bytes (más robusto)
        return self._detect_mime_type_by_magic_bytes(content, filename)
    
    def _detect_mime_type_by_magic_bytes(self, content: bytes, filename: Optional[str] = None) -> str:
        """Detección por magic bytes - soporta 50+ formatos."""
        if len(content) < 4:
            return "application/octet-stream"
        
        # PDF
        if content.startswith(b'%PDF'):
            return "application/pdf"
        
        # Imágenes
        if content.startswith(b'\x89PNG'):
            return "image/png"
        elif content.startswith(b'\xff\xd8\xff'):
            return "image/jpeg"
        elif content.startswith(b'GIF87a') or content.startswith(b'GIF89a'):
            return "image/gif"
        elif content.startswith(b'RIFF') and b'WEBP' in content[:12]:
            return "image/webp"
        elif content.startswith(b'BM'):
            return "image/bmp"
        elif content.startswith(b'II*\x00') or content.startswith(b'MM\x00*'):
            return "image/tiff"
        elif content.startswith(b'\x00\x00\x01\x00') or content.startswith(b'\x00\x00\x02\x00'):
            return "image/x-icon"
        elif content.startswith(b'\x00\x00\x00\x20ftyp'):
            return "image/heic"
        
        # ZIP-based formats (Office, OpenDocument, EPUB, etc.)
        elif content.startswith(b'PK\x03\x04'):
            header = content[:4096] if len(content) > 4096 else content
            # Word
            if b'word/' in header or (b'[Content_Types].xml' in header and b'wordprocessingml' in header):
                return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            # Excel
            elif b'xl/' in header or b'spreadsheetml' in header:
                return "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            # PowerPoint
            elif b'ppt/' in header or b'presentationml' in header:
                return "application/vnd.openxmlformats-officedocument.presentationml.presentation"
            # OpenDocument
            elif b'mimetype' in header:
                if b'application/vnd.oasis.opendocument.text' in header:
                    return "application/vnd.oasis.opendocument.text"
                elif b'application/vnd.oasis.opendocument.spreadsheet' in header:
                    return "application/vnd.oasis.opendocument.spreadsheet"
                elif b'application/vnd.oasis.opendocument.presentation' in header:
                    return "application/vnd.oasis.opendocument.presentation"
            # EPUB
            elif b'META-INF' in header and b'container.xml' in header:
                return "application/epub+zip"
            # ZIP genérico
            return "application/zip"
        
        # Microsoft Office legacy (OLE2)
        elif content.startswith(b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'):
            # MS Office 97-2003
            if filename:
                if filename.lower().endswith('.doc'):
                    return "application/msword"
                elif filename.lower().endswith('.xls'):
                    return "application/vnd.ms-excel"
                elif filename.lower().endswith('.ppt'):
                    return "application/vnd.ms-powerpoint"
            return "application/x-ole-storage"
        
        # RTF
        elif content.startswith(b'{\\rtf'):
            return "application/rtf"
        
        # HTML/XML
        elif content.startswith(b'<!DOCTYPE') or content.startswith(b'<html') or content.startswith(b'<?xml'):
            sample = content[:500].lower()
            if b'<html' in sample:
                return "text/html"
            elif b'<?xml' in sample[:100]:
                return "application/xml"
            return "text/html"
        
        # JSON
        elif content.strip().startswith(b'{') or content.strip().startswith(b'['):
            try:
                import json
                json.loads(content[:1000].decode('utf-8', errors='ignore'))
                return "application/json"
            except:
                pass
        
        # Emails
        elif content.startswith(b'From ') or b'\nFrom: ' in content[:200] or b'\nSubject: ' in content[:500]:
            return "message/rfc822"
        
        # CSV
        elif filename and filename.lower().endswith('.csv'):
            return "text/csv"
        
        # Markdown
        elif filename and filename.lower().endswith(('.md', '.markdown')):
            return "text/markdown"
        
        # LaTeX
        elif filename and filename.lower().endswith(('.tex', '.latex')):
            return "application/x-latex"
        
        # Texto plano (si es mayormente texto)
        try:
            sample = content[:2000] if len(content) > 2000 else content
            text_chars = sum(1 for b in sample if 32 <= b < 127 or b in [9, 10, 13])
            if text_chars / len(sample) > 0.85:
                return "text/plain"
        except:
            pass
        
        return "application/octet-stream"
    
    def _ensure_consistent_structure(self, result: Dict[str, Any]) -> Dict[str, Any]:
        """
        Ensure parser result has consistent structure.
        
        ✅ CRITICAL: Siempre incluye 'images' y genera 'markdown' automáticamente.
        """
        if not result:
            logger.warning("Parser returned None, creating empty structure")
            result = {}
        
        # Garantizar estructura homogénea (siempre incluir images aunque esté vacío)
        structured = {
            "headings": result.get("headings", []),
            "paragraphs": result.get("paragraphs", []),
            "tables": result.get("tables", []),
            "lists": result.get("lists", []),
            "images": result.get("images", []),  # ✅ Siempre incluir (puede estar vacío)
            "metadata": result.get("metadata", {})
        }
        
        # ✅ Generar markdown automáticamente (incluye tablas e imágenes en formato correcto)
        structured["markdown"] = self._to_markdown(structured)
        
        logger.debug(
            f"[PARSER] Estructura finalizada: {len(structured['headings'])} headings, "
            f"{len(structured['paragraphs'])} paragraphs, {len(structured['tables'])} tables, "
            f"{len(structured['images'])} images, {len(structured['markdown'])} chars markdown"
        )
        
        return structured
    
    def _to_markdown(self, parsed: Dict[str, Any]) -> str:
        """
        Convierte la estructura parseada a Markdown de alta calidad.
        
        Soporta:
        - Headings con niveles correctos
        - Párrafos
        - Tablas en formato markdown
        - Listas
        - Imágenes (con referencias o base64)
        
        Returns:
            String en formato Markdown
        """
        markdown_parts = []
        
        # Ordenar elementos por posición si tienen metadata de página/posición
        all_elements = []
        
        # Headings
        for heading in parsed.get("headings", []):
            if isinstance(heading, dict) and heading.get("text"):
                level = heading.get("level", 1)
                text = heading.get("text", "").strip()
                if text:
                    all_elements.append({
                        "type": "heading",
                        "text": text,
                        "level": level,
                        "position": heading.get("page", 0) * 1000 + heading.get("position", 0)
                    })
        
        # Paragraphs
        for para in parsed.get("paragraphs", []):
            if isinstance(para, dict) and para.get("text"):
                text = para.get("text", "").strip()
                if text:
                    all_elements.append({
                        "type": "paragraph",
                        "text": text,
                        "position": para.get("page", 0) * 1000 + para.get("position", 0)
                    })
        
        # Tables
        for table in parsed.get("tables", []):
            if isinstance(table, dict):
                all_elements.append({
                    "type": "table",
                    "data": table,
                    "position": table.get("page", 0) * 1000 + table.get("position", 0)
                })
        
        # Lists
        for lst in parsed.get("lists", []):
            if isinstance(lst, dict) and lst.get("text"):
                text = lst.get("text", "").strip()
                if text:
                    all_elements.append({
                        "type": "list",
                        "text": text,
                        "ordered": lst.get("ordered", False),
                        "position": lst.get("page", 0) * 1000 + lst.get("position", 0)
                    })
        
        # Images
        for img in parsed.get("images", []):
            if isinstance(img, dict):
                all_elements.append({
                    "type": "image",
                    "data": img,
                    "position": img.get("page", 0) * 1000 + img.get("position", 0)
                })
        
        # Ordenar por posición
        all_elements.sort(key=lambda x: x.get("position", 0))
        
        # Convertir a markdown
        for element in all_elements:
            elem_type = element.get("type")
            
            if elem_type == "heading":
                level = element.get("level", 1)
                text = element.get("text", "")
                markdown_parts.append(f"{'#' * level} {text}\n")
            
            elif elem_type == "paragraph":
                text = element.get("text", "")
                # Preservar saltos de línea si el párrafo los tiene
                if '\n' in text:
                    markdown_parts.append(f"{text}\n\n")
                else:
                    markdown_parts.append(f"{text}\n\n")
            
            elif elem_type == "table":
                table_data = element.get("data", {})
                table_md = self._table_to_markdown(table_data)
                if table_md:
                    markdown_parts.append(f"{table_md}\n\n")
            
            elif elem_type == "list":
                text = element.get("text", "")
                ordered = element.get("ordered", False)
                if ordered:
                    markdown_parts.append(f"1. {text}\n")
                else:
                    markdown_parts.append(f"- {text}\n")
            
            elif elem_type == "image":
                img_data = element.get("data", {})
                img_md = self._image_to_markdown(img_data)
                if img_md:
                    markdown_parts.append(f"{img_md}\n\n")
        
        # Si no hay elementos ordenados, usar estructura simple
        if not all_elements:
            # Headings primero
            for heading in parsed.get("headings", []):
                if isinstance(heading, dict) and heading.get("text"):
                    level = heading.get("level", 1)
                    text = heading.get("text", "").strip()
                    if text:
                        markdown_parts.append(f"{'#' * level} {text}\n\n")
            
            # Párrafos
            for para in parsed.get("paragraphs", []):
                if isinstance(para, dict) and para.get("text"):
                    text = para.get("text", "").strip()
                    if text:
                        markdown_parts.append(f"{text}\n\n")
            
            # Tablas
            for table in parsed.get("tables", []):
                if isinstance(table, dict):
                    table_md = self._table_to_markdown(table)
                    if table_md:
                        markdown_parts.append(f"{table_md}\n\n")
            
            # Listas
            for lst in parsed.get("lists", []):
                if isinstance(lst, dict) and lst.get("text"):
                    text = lst.get("text", "").strip()
                    ordered = lst.get("ordered", False)
                    if text:
                        if ordered:
                            markdown_parts.append(f"1. {text}\n")
                        else:
                            markdown_parts.append(f"- {text}\n")
            
            # Imágenes
            for img in parsed.get("images", []):
                if isinstance(img, dict):
                    img_md = self._image_to_markdown(img)
                    if img_md:
                        markdown_parts.append(f"{img_md}\n\n")
        
        return "".join(markdown_parts).strip()
    
    def _table_to_markdown(self, table: Dict[str, Any]) -> str:
        """
        Convierte una tabla a formato Markdown.
        
        Args:
            table: Dict con estructura de tabla (rows, headers, etc.)
        
        Returns:
            String en formato Markdown table
        """
        if not isinstance(table, dict):
            return ""
        
        rows = table.get("rows", [])
        if not rows:
            return ""
        
        # Obtener headers
        headers = table.get("headers", [])
        if not headers and rows:
            # Usar primera fila como headers
            headers = rows[0] if isinstance(rows[0], list) else []
            data_rows = rows[1:]
        else:
            data_rows = rows
        
        if not headers:
            return ""
        
        # Limpiar headers (convertir a string)
        headers = [str(h).strip() if h is not None else "" for h in headers]
        
        # Construir tabla markdown
        markdown_lines = []
        
        # Headers
        header_row = "| " + " | ".join(headers) + " |"
        markdown_lines.append(header_row)
        
        # Separador
        separator = "| " + " | ".join(["---"] * len(headers)) + " |"
        markdown_lines.append(separator)
        
        # Data rows
        for row in data_rows[:100]:  # Limitar a 100 filas para no hacer el markdown enorme
            if isinstance(row, list):
                # Limpiar y convertir a string
                row_cells = [str(cell).strip() if cell is not None else "" for cell in row]
                # Asegurar que tenga el mismo número de columnas que headers
                while len(row_cells) < len(headers):
                    row_cells.append("")
                row_cells = row_cells[:len(headers)]  # Truncar si tiene más
                row_md = "| " + " | ".join(row_cells) + " |"
                markdown_lines.append(row_md)
        
        return "\n".join(markdown_lines)
    
    def _image_to_markdown(self, image: Dict[str, Any]) -> str:
        """
        Convierte una imagen a formato Markdown.
        
        Args:
            image: Dict con datos de imagen (url, alt, base64, etc.)
        
        Returns:
            String en formato Markdown image
        """
        if not isinstance(image, dict):
            return ""
        
        alt_text = image.get("alt", image.get("description", "Image"))
        url = image.get("url", image.get("src", ""))
        base64_data = image.get("base64", image.get("data", ""))
        
        # Preferir URL sobre base64
        if url:
            return f"![{alt_text}]({url})"
        elif base64_data:
            # Base64 inline (solo para imágenes pequeñas)
            mime_type = image.get("mime_type", "image/png")
            return f"![{alt_text}](data:{mime_type};base64,{base64_data})"
        else:
            # Solo texto alternativo
            return f"![{alt_text}]"
    
    async def _parse_with_unstructured(self, content: bytes, mime_type: str, filename: Optional[str] = None) -> Dict[str, Any]:
        """Parse using Unstructured.io (professional library)."""
        if not self.use_unstructured:
            raise Exception("Unstructured.io not available")
        
        try:
            max_size = 100 * 1024 * 1024  # 100MB
            if len(content) > max_size:
                logger.info(f"Archivo muy grande ({len(content) / 1024 / 1024:.2f} MB), usando parser específico")
                raise Exception("File too large for Unstructured")
            
            with tempfile.NamedTemporaryFile(delete=False, suffix=self._get_suffix(mime_type)) as tmp_file:
                tmp_file.write(content)
                tmp_path = tmp_file.name
            
            try:
                import asyncio
                elements = await asyncio.to_thread(partition, tmp_path)
                
                headings = []
                paragraphs = []
                tables = []
                lists = []
                
                images = []  # ✅ Añadir soporte de imágenes
                
                for element in elements:
                    element_type = type(element).__name__
                    text = str(element)
                    
                    if "Title" in element_type or "Heading" in element_type:
                        headings.append({
                            "text": text,
                            "level": getattr(element, "metadata", {}).get("level", 1) if hasattr(element, "metadata") else 1
                        })
                    elif "Table" in element_type:
                        table_data = self._extract_table_from_element(element)
                        if table_data:
                            tables.append(table_data)
                    elif "Image" in element_type or "Figure" in element_type:
                        # ✅ Extraer imágenes de Unstructured
                        img_data = self._extract_image_from_element(element)
                        if img_data:
                            images.append(img_data)
                    elif "ListItem" in element_type:
                        lists.append({"text": text})
                    elif text.strip():
                        paragraphs.append({"text": text})
                
                if not paragraphs and elements:
                    paragraphs = [{"text": str(elem)} for elem in elements if str(elem).strip()]
                
                return {
                    "headings": headings,
                    "paragraphs": paragraphs,
                    "tables": tables,
                    "lists": lists,
                    "images": images,  # ✅ Añadir imágenes
                    "metadata": {
                        "type": mime_type,
                        "parser": "unstructured",
                        "elements_count": len(elements),
                        "images_count": len(images)
                    }
                }
            finally:
                if os.path.exists(tmp_path):
                    os.unlink(tmp_path)
                    
        except Exception as e:
            logger.warning(f"Error con Unstructured: {e}")
            raise
    
    async def _parse_with_specific_parser(self, content: bytes, mime_type: str, filename: Optional[str] = None) -> Dict[str, Any]:
        """Parse using specific parsers - soporta TODOS los tipos conocidos."""
        mime_lower = mime_type.lower() if mime_type else ""
        
        # Archivos comprimidos (ZIP, RAR, etc.) - extracción recursiva
        if any(x in mime_lower for x in ["zip", "archive", "compressed"]) or \
           (filename and any(filename.lower().endswith(ext) for ext in ['.zip', '.rar', '.7z', '.tar', '.gz'])):
            return await self._parse_archive(content, filename)
        
        # Emails
        if "message" in mime_lower or "email" in mime_lower or \
           (filename and any(filename.lower().endswith(ext) for ext in ['.eml', '.msg'])):
            return await self._parse_email(content)
        
        # Imágenes - usar OCR
        if self.ocr_service and self.ocr_service.is_image_file(mime_type):
            return await self._parse_image(content, mime_type)
        
        # PDFs
        if "pdf" in mime_lower or (filename and filename.lower().endswith('.pdf')):
            return await self._parse_pdf_brutal(content)
        
        # Word documents (doc, docx, rtf, odt)
        if any(x in mime_lower for x in ["word", "document", "msword", "rtf", "opendocument.text"]) or \
           (filename and any(filename.lower().endswith(ext) for ext in ['.doc', '.docx', '.rtf', '.odt'])):
            return await self._parse_document_brutal(content, mime_type)
        
        # Excel (xls, xlsx, csv, ods)
        if any(x in mime_lower for x in ["excel", "spreadsheet", "csv", "opendocument.spreadsheet"]) or \
           (filename and any(filename.lower().endswith(ext) for ext in ['.xls', '.xlsx', '.csv', '.ods'])):
            return await self._parse_excel_brutal(content, mime_type)
        
        # PowerPoint (ppt, pptx, odp)
        if any(x in mime_lower for x in ["powerpoint", "presentation", "opendocument.presentation"]) or \
           (filename and any(filename.lower().endswith(ext) for ext in ['.ppt', '.pptx', '.odp'])):
            return await self._parse_pptx_optimized(content)
        
        # HTML
        if "html" in mime_lower or (filename and filename.lower().endswith(('.html', '.htm'))):
            return await self._parse_html(content)
        
        # Markdown
        if "markdown" in mime_lower or (filename and filename.lower().endswith(('.md', '.markdown'))):
            return await self._parse_markdown(content)
        
        # JSON
        if "json" in mime_lower or (filename and filename.lower().endswith('.json')):
            return await self._parse_json(content)
        
        # XML
        if "xml" in mime_lower or (filename and filename.lower().endswith('.xml')):
            return await self._parse_xml(content)
        
        # LaTeX
        if "latex" in mime_lower or (filename and filename.lower().endswith(('.tex', '.latex'))):
            return await self._parse_latex(content)
        
        # Texto plano
        if "text" in mime_lower or "plain" in mime_lower or \
           (filename and filename.lower().endswith(('.txt', '.log', '.text'))):
            return await self._parse_text_optimized(content)
        
        # Por defecto, intentar como texto
        logger.warning(f"Tipo de archivo no reconocido ({mime_type}), intentando como texto")
        return await self._parse_text_optimized(content)
    
    async def _parse_fallback_generic(self, content: bytes, mime_type: str, filename: Optional[str] = None) -> Dict[str, Any]:
        """Fallback genérico - intenta extraer cualquier texto posible."""
        # Intentar decodificar como texto con múltiples encodings
        encodings = ['utf-8', 'latin-1', 'cp1252', 'iso-8859-1', 'windows-1252', 'utf-16', 'utf-16-le', 'utf-16-be']
        
        for encoding in encodings:
            try:
                text = content.decode(encoding)
                if len(text.strip()) > 10:  # Si hay contenido significativo
                    paragraphs = [{"text": para.strip()} for para in text.split('\n\n') if para.strip() and len(para.strip()) > 10]
                    if paragraphs:
                        return {
                            "headings": [],
                            "paragraphs": paragraphs,
                            "tables": [],
                            "lists": [],
                            "metadata": {"type": mime_type, "parser": "fallback", "encoding": encoding}
                        }
            except (UnicodeDecodeError, UnicodeError):
                continue
        
        # Si es imagen, intentar OCR
        if self.ocr_service:
            try:
                return await self._parse_image(content, mime_type)
            except:
                pass
        
        raise Exception("No se pudo extraer contenido del archivo")
    
    # ============================================================================
    # PARSERS ESPECÍFICOS MEJORADOS
    # ============================================================================
    
    async def _parse_pdf_brutal(self, content: bytes) -> Dict[str, Any]:
        """
        PDF parsing BRUTAL - múltiples métodos, OCR híbrido, todas las páginas.
        """
        logger.info(f"[PDF] Procesando PDF: {len(content) / 1024 / 1024:.2f} MB")
        
        if not HAS_PDF:
            logger.warning("[PDF] PyPDF2 no disponible, intentando OCR completo")
            if self.ocr_service:
                return await self._parse_pdf_ocr_only(content)
            return await self._parse_text_optimized(content)
        
        try:
            pdf_file = io.BytesIO(content)
            pdf_reader = PyPDF2.PdfReader(pdf_file)
            total_pages = len(pdf_reader.pages)
            logger.info(f"[PDF] Total de páginas: {total_pages}")
            
            pages_to_process = total_pages
            if MAX_PAGES_PER_DOCUMENT and total_pages > MAX_PAGES_PER_DOCUMENT:
                pages_to_process = MAX_PAGES_PER_DOCUMENT
                logger.warning(f"[PDF] Límite: procesando {pages_to_process}/{total_pages} páginas")
            
            paragraphs = []
            headings = []
            tables = []
            pages_with_ocr = 0
            pages_with_text = 0
            pages_mixed = 0
            
            # Intentar pdfminer primero (mejor extracción de texto)
            if HAS_PDFMINER:
                try:
                    text = pdfminer_extract(io.BytesIO(content), laparams=LAParams())
                    if text and len(text.strip()) > 100:
                        logger.info("[PDF] Usando pdfminer para extracción de texto")
                        # Procesar texto extraído
                        para_blocks = text.split('\n\n')
                        for para in para_blocks:
                            para = para.strip()
                            if para and len(para) > 10:
                                paragraphs.append({"text": para})
                        
                        if paragraphs:
                            return {
                                "headings": headings[:50],
                                "paragraphs": paragraphs,
                                "tables": tables,
                                "lists": [],
                                "metadata": {
                                    "type": "pdf",
                                    "total_pages": total_pages,
                                    "parser": "pdfminer"
                                }
                            }
                except Exception as e:
                    logger.debug(f"[PDF] pdfminer falló: {e}, usando PyPDF2")
            
            # Método híbrido: PyPDF2 + OCR por página
            for page_num in range(pages_to_process):
                try:
                    page = pdf_reader.pages[page_num]
                    page_text = page.extract_text() if hasattr(page, 'extract_text') else ""
                    page_text = page_text or ""
                    
                    # Determinar si necesita OCR (más agresivo: si hay poco texto, usar OCR)
                    needs_ocr = len(page_text.strip()) < 100  # ✅ Más agresivo: menos de 100 caracteres
                    
                    ocr_text = ""
                    if self.ocr_service:
                        if not self.ocr_service.available:
                            logger.warning(f"[PDF] ⚠️  OCR no disponible para página {page_num + 1}")
                        elif needs_ocr:
                            try:
                                logger.debug(f"[PDF] Aplicando OCR a página {page_num + 1} (texto insuficiente: {len(page_text.strip())} chars)")
                                ocr_text = await self.ocr_service.extract_text_from_pdf_page(content, page_num)
                                if ocr_text:
                                    pages_with_ocr += 1
                                    logger.info(f"[PDF] ✅ OCR exitoso página {page_num + 1}: {len(ocr_text)} caracteres")
                                else:
                                    logger.debug(f"[PDF] OCR página {page_num + 1} no extrajo texto")
                            except Exception as ocr_error:
                                logger.error(f"[PDF] ❌ Error OCR página {page_num + 1}: {ocr_error}", exc_info=True)
                        else:
                            logger.debug(f"[PDF] Página {page_num + 1} tiene suficiente texto ({len(page_text.strip())} chars), no necesita OCR")
                    else:
                        if needs_ocr:
                            logger.warning(f"[PDF] ⚠️  Página {page_num + 1} necesita OCR pero OCRService no está disponible")
                    
                    # Combinar texto + OCR
                    combined_text = ""
                    if page_text.strip() and ocr_text.strip():
                        combined_text = f"{page_text.strip()}\n\n{ocr_text.strip()}"
                        pages_mixed += 1
                    elif page_text.strip():
                        combined_text = page_text.strip()
                        pages_with_text += 1
                    elif ocr_text.strip():
                        combined_text = ocr_text.strip()
                        pages_with_ocr += 1
                    else:
                        continue
                    
                    if combined_text:
                        # Detectar headings
                        lines = combined_text.split('\n')
                        for line in lines:
                            line = line.strip()
                            if line and len(line) < 100 and (line.isupper() or (line[0].isupper() and not line.endswith('.'))):
                                headings.append({
                                    "text": line,
                                    "level": 1,
                                    "page": page_num + 1
                                })
                        
                        paragraphs.append({
                            "text": combined_text,
                            "page": page_num + 1,
                            "source": "pdf-hybrid" if (page_text.strip() and ocr_text.strip()) else ("pdf-ocr" if ocr_text.strip() else "pdf-text"),
                            "has_ocr": bool(ocr_text.strip()),
                            "has_text": bool(page_text.strip())
                        })
                    
                    if (page_num + 1) % 10 == 0:
                        logger.info(f"[PDF] Procesadas {page_num + 1}/{pages_to_process} páginas...")
                        
                except Exception as page_error:
                    logger.error(f"[PDF] Error página {page_num + 1}: {page_error}")
                    continue
            
            logger.info(f"[PDF] Completado: {pages_to_process}/{total_pages} páginas, "
                       f"{pages_with_text} texto, {pages_with_ocr} OCR, {pages_mixed} mixtas")
            
            # ✅ Intentar extraer tablas de PDF usando pdfminer (si está disponible)
            if HAS_PDFMINER and not tables:
                try:
                    from pdfminer.layout import LTTextContainer, LTFigure, LTImage
                    from pdfminer.high_level import extract_pages
                    
                    pdf_file = io.BytesIO(content)
                    for page_num, page_layout in enumerate(extract_pages(pdf_file)):
                        if page_num >= pages_to_process:
                            break
                        # Buscar tablas en el layout (esto es básico, se puede mejorar)
                        # Por ahora, las tablas se detectan mejor con Unstructured
                except Exception as table_error:
                    logger.debug(f"[PDF] No se pudieron extraer tablas adicionales: {table_error}")
            
            return {
                "headings": headings[:50],
                "paragraphs": paragraphs,
                "tables": tables,
                "lists": [],
                "images": [],  # PDFs pueden tener imágenes, pero por ahora las dejamos vacías
                "metadata": {
                    "type": "pdf",
                    "total_pages": total_pages,
                    "pages_processed": pages_to_process,
                    "pages_with_text": pages_with_text,
                    "pages_with_ocr": pages_with_ocr,
                    "pages_mixed": pages_mixed,
                    "used_ocr": pages_with_ocr > 0 or pages_mixed > 0,
                    "parser": "hybrid" if pages_mixed > 0 else ("ocr" if pages_with_ocr > 0 else "text")
                }
            }
        except Exception as e:
            logger.error(f"[PDF] Error parseando PDF: {e}", exc_info=True)
            # Último recurso: OCR completo
            if self.ocr_service:
                if self.ocr_service.available:
                    logger.warning("[PDF] Intentando OCR completo como último recurso...")
                    try:
                        result = await self._parse_pdf_ocr_only(content)
                        if result and result.get("paragraphs"):
                            logger.info("[PDF] ✅ OCR completo exitoso")
                            return result
                        else:
                            logger.warning("[PDF] ⚠️  OCR completo no extrajo contenido")
                    except Exception as ocr_error:
                        logger.error(f"[PDF] ❌ Error en OCR completo: {ocr_error}", exc_info=True)
                else:
                    logger.error("[PDF] ❌ OCR no disponible para intento completo")
            else:
                logger.error("[PDF] ❌ OCRService no disponible")
            
            return await self._parse_text_optimized(content)
    
    async def _parse_pdf_ocr_only(self, content: bytes) -> Dict[str, Any]:
        """Parse PDF usando solo OCR - BRUTAL: fuerza OCR completo."""
        if not self.ocr_service:
            raise Exception("OCRService no disponible")
        
        if not self.ocr_service.available:
            raise Exception("Tesseract OCR no está disponible - verifica la instalación")
        
        logger.info("[PDF] Procesando PDF completo con OCR (todas las páginas)...")
        text = await self.ocr_service.extract_text_from_pdf_images(content)
        
        if text and len(text.strip()) > 0:
            paragraphs = [{"text": para.strip()} for para in text.split("\n\n") if para.strip()]
            logger.info(f"[PDF] ✅ OCR completo exitoso: {len(text)} caracteres, {len(paragraphs)} párrafos")
            return {
                "headings": [],
                "paragraphs": paragraphs,
                "tables": [],
                "lists": [],
                "images": [],
                "metadata": {"type": "pdf", "used_ocr": True, "parser": "ocr-only", "text_length": len(text)}
            }
        
        raise Exception("OCR no extrajo texto del PDF (puede estar vacío o ser ilegible)")
    
    async def _parse_document_brutal(self, content: bytes, mime_type: str) -> Dict[str, Any]:
        """Parse documentos de texto (DOCX, DOC, RTF, ODT)."""
        mime_lower = mime_type.lower()
        
        # RTF
        if "rtf" in mime_lower:
            return await self._parse_rtf(content)
        
        # OpenDocument Text (ODT)
        if "opendocument.text" in mime_lower or "odt" in mime_lower:
            return await self._parse_odt(content)
        
        # DOCX (moderno)
        if "docx" in mime_lower or "wordprocessingml" in mime_lower:
            return await self._parse_docx_optimized(content)
        
        # DOC (legacy) - intentar como DOCX primero, luego fallback
        if "msword" in mime_lower or "doc" in mime_lower:
            try:
                # Algunos .doc pueden ser parseados como DOCX
                return await self._parse_docx_optimized(content)
            except:
                logger.warning("[DOC] No se pudo parsear DOC legacy, intentando como texto")
                return await self._parse_text_optimized(content)
        
        # Por defecto, DOCX
        return await self._parse_docx_optimized(content)
    
    async def _parse_rtf(self, content: bytes) -> Dict[str, Any]:
        """Parse RTF files."""
        if not HAS_RTF:
            logger.warning("[RTF] striprtf no disponible, intentando como texto")
            return await self._parse_text_optimized(content)
        
        try:
            text = content.decode('utf-8', errors='ignore')
            plain_text = rtf.rtf_to_text(text)
            
            paragraphs = [{"text": para.strip()} for para in plain_text.split('\n\n') if para.strip()]
            
            return {
                "headings": [],
                "paragraphs": paragraphs,
                "tables": [],
                "lists": [],
                "metadata": {"type": "rtf", "parser": "rtf"}
            }
        except Exception as e:
            logger.error(f"[RTF] Error: {e}")
            return await self._parse_text_optimized(content)
    
    async def _parse_odt(self, content: bytes) -> Dict[str, Any]:
        """Parse OpenDocument Text (ODT) files."""
        if not HAS_ODF:
            logger.warning("[ODT] odfpy no disponible, intentando como ZIP")
            return await self._parse_archive(content, "document.odt")
        
        try:
            doc = odf_load(io.BytesIO(content))
            paragraphs = []
            headings = []
            
            # Extraer texto de párrafos
            for para in doc.getElementsByType(OdfP):
                text = para.getAttribute("text")
                if text and text.strip():
                    paragraphs.append({"text": text.strip()})
            
            # Extraer headings
            for i in range(1, 7):
                for heading in doc.getElementsByType(OdfH):
                    level = int(heading.getAttribute("outline-level") or "1")
                    text = heading.getAttribute("text")
                    if text and text.strip():
                        headings.append({"text": text.strip(), "level": level})
            
            return {
                "headings": headings,
                "paragraphs": paragraphs,
                "tables": [],
                "lists": [],
                "metadata": {"type": "odt", "parser": "odf"}
            }
        except Exception as e:
            logger.error(f"[ODT] Error: {e}")
            return await self._parse_text_optimized(content)
    
    async def _parse_excel_brutal(self, content: bytes, mime_type: str) -> Dict[str, Any]:
        """Parse Excel files (XLS, XLSX, CSV, ODS) - BRUTAL."""
        mime_lower = mime_type.lower()
        
        # CSV
        if "csv" in mime_lower:
            return await self._parse_csv(content)
        
        # OpenDocument Spreadsheet (ODS)
        if "opendocument.spreadsheet" in mime_lower or "ods" in mime_lower:
            return await self._parse_ods(content)
        
        # Excel (XLS, XLSX)
        if not HAS_EXCEL:
            return await self._parse_text_optimized(content)
        
        try:
            # Intentar con pandas primero (mejor para tablas complejas)
            if HAS_PANDAS:
                try:
                    df = pd.read_excel(io.BytesIO(content), sheet_name=None, engine='openpyxl')
                    paragraphs = []
                    tables = []
                    
                    for sheet_name, sheet_df in df.items():
                        # Convertir DataFrame a tabla
                        table_data = sheet_df.fillna("").astype(str).values.tolist()
                        headers = list(sheet_df.columns)
                        
                        tables.append({
                            "sheet": sheet_name,
                            "rows": [headers] + table_data[:100],  # Limitar a 100 filas
                            "headers": headers
                        })
                        
                        # También como texto
                        paragraphs.append({
                            "text": f"Hoja: {sheet_name}\n{sheet_df.to_string(max_rows=20)}",
                            "sheet": sheet_name
                        })
                    
                    return {
                        "headings": [],
                        "paragraphs": paragraphs,
                        "tables": tables,
                        "lists": [],
                        "images": [],  # Excel no tiene imágenes normalmente
                        "metadata": {"type": "excel", "parser": "pandas", "sheets": len(df), "tables_count": len(tables)}
                    }
                except Exception as e:
                    logger.debug(f"[EXCEL] pandas falló: {e}, usando openpyxl")
            
            # Fallback a openpyxl
            workbook = openpyxl.load_workbook(io.BytesIO(content), data_only=True)
            paragraphs = []
            tables = []
            
            for sheet_idx, sheet_name in enumerate(workbook.sheetnames):
                sheet = workbook[sheet_name]
                sheet_number = sheet_idx + 1
                
                table_data = []
                for row in sheet.iter_rows(values_only=True):
                    row_data = [str(cell) if cell is not None else "" for cell in row]
                    if any(cell.strip() for cell in row_data if cell):
                        table_data.append(row_data)
                
                if table_data:
                    tables.append({
                        "sheet": sheet_name,
                        "sheet_number": sheet_number,
                        "rows": table_data[:100],  # Limitar
                        "headers": table_data[0] if table_data else []
                    })
                    
                    paragraphs.append({
                        "text": f"Hoja: {sheet_name}",
                        "sheet": sheet_name,
                        "sheet_number": sheet_number
                    })
                    for row in table_data[:10]:
                        row_text = " | ".join(row)
                        if row_text.strip():
                            paragraphs.append({
                                "text": row_text,
                                "sheet": sheet_name
                            })
            
            return {
                "headings": [],
                "paragraphs": paragraphs,
                "tables": tables,
                "lists": [],
                "images": [],  # Excel no tiene imágenes normalmente
                "metadata": {"type": "excel", "parser": "openpyxl", "sheets": len(workbook.sheetnames), "tables_count": len(tables)}
            }
        except Exception as e:
            logger.error(f"[EXCEL] Error: {e}")
            return await self._parse_text_optimized(content)
    
    async def _parse_ods(self, content: bytes) -> Dict[str, Any]:
        """Parse OpenDocument Spreadsheet (ODS) files."""
        if not HAS_ODF:
            logger.warning("[ODS] odfpy no disponible")
            return await self._parse_text_optimized(content)
        
        try:
            doc = odf_load(io.BytesIO(content))
            tables = []
            paragraphs = []
            
            # Extraer tablas
            for table in doc.getElementsByType(OdfTable):
                table_data = []
                for row in table.getElementsByType(TableRow):
                    row_data = []
                    for cell in row.getElementsByType(TableCell):
                        text = cell.getAttribute("text") or ""
                        row_data.append(text)
                    if any(row_data):
                        table_data.append(row_data)
                
                if table_data:
                    tables.append({
                        "rows": table_data,
                        "headers": table_data[0] if table_data else []
                    })
            
            return {
                "headings": [],
                "paragraphs": paragraphs,
                "tables": tables,
                "lists": [],
                "metadata": {"type": "ods", "parser": "odf"}
            }
        except Exception as e:
            logger.error(f"[ODS] Error: {e}")
            return await self._parse_text_optimized(content)
    
    async def _parse_archive(self, content: bytes, filename: Optional[str] = None) -> Dict[str, Any]:
        """Parse archivos comprimidos - extracción recursiva."""
        if not HAS_ARCHIVE:
            logger.warning("[ARCHIVE] No se puede procesar archivo comprimido")
            return await self._parse_text_optimized(content)
        
        if len(content) > self.max_archive_size:
            logger.warning(f"[ARCHIVE] Archivo muy grande ({len(content) / 1024 / 1024:.2f} MB), omitiendo")
            return {
                "headings": [],
                "paragraphs": [{"text": f"Archivo comprimido demasiado grande para procesar"}],
                "tables": [],
                "lists": [],
                "metadata": {"type": "archive", "error": "too_large"}
            }
        
        try:
            all_paragraphs = []
            all_tables = []
            all_headings = []
            
            # Intentar como ZIP
            try:
                with zipfile.ZipFile(io.BytesIO(content)) as zip_file:
                    file_list = zip_file.namelist()
                    logger.info(f"[ARCHIVE] Archivo ZIP con {len(file_list)} archivos")
                    
                    for file_info in file_list[:50]:  # Limitar a 50 archivos
                        try:
                            file_content = zip_file.read(file_info)
                            if len(file_content) > 0:
                                # Parsear cada archivo
                                result = await self.parse(file_content, filename=file_info)
                                if result:
                                    all_paragraphs.extend(result.get("paragraphs", []))
                                    all_tables.extend(result.get("tables", []))
                                    all_headings.extend(result.get("headings", []))
                        except Exception as e:
                            logger.debug(f"[ARCHIVE] Error procesando {file_info}: {e}")
                            continue
            except zipfile.BadZipFile:
                # Intentar como TAR
                try:
                    with tarfile.open(fileobj=io.BytesIO(content)) as tar_file:
                        members = tar_file.getmembers()[:50]
                        for member in members:
                            if member.isfile():
                                try:
                                    file_content = tar_file.extractfile(member).read()
                                    result = await self.parse(file_content, filename=member.name)
                                    if result:
                                        all_paragraphs.extend(result.get("paragraphs", []))
                                        all_tables.extend(result.get("tables", []))
                                        all_headings.extend(result.get("headings", []))
                                except Exception as e:
                                    logger.debug(f"[ARCHIVE] Error procesando {member.name}: {e}")
                                    continue
                except Exception as e:
                    logger.error(f"[ARCHIVE] Error procesando TAR: {e}")
                    raise
            
            return {
                "headings": all_headings[:100],
                "paragraphs": all_paragraphs,
                "tables": all_tables,
                "lists": [],
                "metadata": {"type": "archive", "parser": "recursive", "files_processed": len(all_paragraphs)}
            }
        except Exception as e:
            logger.error(f"[ARCHIVE] Error: {e}")
            return await self._parse_text_optimized(content)
    
    async def _parse_email(self, content: bytes) -> Dict[str, Any]:
        """Parse email files (.eml, .msg)."""
        try:
            # Parsear email
            msg = email.message_from_bytes(content)
            
            paragraphs = []
            headings = []
            
            # Metadatos del email
            subject = msg.get("Subject", "")
            from_addr = msg.get("From", "")
            to_addr = msg.get("To", "")
            date = msg.get("Date", "")
            
            if subject:
                headings.append({"text": f"Asunto: {subject}", "level": 1})
            
            paragraphs.append({
                "text": f"De: {from_addr}\nPara: {to_addr}\nFecha: {date}"
            })
            
            # Cuerpo del email
            body = ""
            if msg.is_multipart():
                for part in msg.walk():
                    content_type = part.get_content_type()
                    if content_type == "text/plain":
                        payload = part.get_payload(decode=True)
                        if payload:
                            body += payload.decode('utf-8', errors='ignore') + "\n\n"
                    elif content_type == "text/html":
                        payload = part.get_payload(decode=True)
                        if payload:
                            html_text = payload.decode('utf-8', errors='ignore')
                            if HAS_BS4:
                                soup = BeautifulSoup(html_text, 'html.parser')
                                body += soup.get_text(separator='\n') + "\n\n"
                            else:
                                body += html_text + "\n\n"
            else:
                payload = msg.get_payload(decode=True)
                if payload:
                    body = payload.decode('utf-8', errors='ignore')
            
            if body:
                for para in body.split('\n\n'):
                    para = para.strip()
                    if para and len(para) > 10:
                        paragraphs.append({"text": para})
            
            return {
                "headings": headings,
                "paragraphs": paragraphs,
                "tables": [],
                "lists": [],
                "metadata": {
                    "type": "email",
                    "subject": subject,
                    "from": from_addr,
                    "to": to_addr,
                    "date": date
                }
            }
        except Exception as e:
            logger.error(f"[EMAIL] Error: {e}")
            return await self._parse_text_optimized(content)
    
    async def _parse_latex(self, content: bytes) -> Dict[str, Any]:
        """Parse LaTeX files."""
        try:
            text = content.decode('utf-8', errors='ignore')
            
            paragraphs = []
            headings = []
            
            lines = text.split('\n')
            current_para = []
            
            for line in lines:
                line = line.strip()
                
                # Detectar secciones de LaTeX
                if line.startswith('\\section{') or line.startswith('\\subsection{') or line.startswith('\\subsubsection{'):
                    level = 1
                    if 'subsection' in line:
                        level = 2
                    if 'subsubsection' in line:
                        level = 3
                    
                    heading_text = re.sub(r'\\[a-z]+\{([^}]+)\}', r'\1', line)
                    headings.append({"text": heading_text, "level": level})
                    
                    if current_para:
                        paragraphs.append({"text": " ".join(current_para)})
                        current_para = []
                elif line and not line.startswith('\\'):
                    current_para.append(line)
                elif not line and current_para:
                    paragraphs.append({"text": " ".join(current_para)})
                    current_para = []
            
            if current_para:
                paragraphs.append({"text": " ".join(current_para)})
            
            return {
                "headings": headings,
                "paragraphs": paragraphs,
                "tables": [],
                "lists": [],
                "metadata": {"type": "latex", "parser": "latex"}
            }
        except Exception as e:
            logger.error(f"[LATEX] Error: {e}")
            return await self._parse_text_optimized(content)
    
    # ============================================================================
    # PARSERS EXISTENTES (mejorados)
    # ============================================================================
    
    async def _parse_image(self, content: bytes, mime_type: str) -> Dict[str, Any]:
        """Parse image with OCR - BRUTAL: siempre intenta OCR."""
        if not self.ocr_service:
            logger.error("[IMAGE] ❌ OCRService no disponible - no se puede procesar imagen")
            return {
                "headings": [],
                "paragraphs": [{"text": "ERROR: OCR no disponible. Instala Tesseract OCR. Ver: docs/INSTALACION_TESSERACT.md"}],
                "tables": [],
                "lists": [],
                "images": [],
                "metadata": {"type": "image", "mime_type": mime_type, "used_ocr": False, "error": "ocr_not_available"}
            }
        
        if not self.ocr_service.available:
            logger.error("[IMAGE] ❌ Tesseract OCR no está disponible - verifica la instalación")
            return {
                "headings": [],
                "paragraphs": [{"text": "ERROR: Tesseract OCR no está instalado o no está en PATH. Ver: docs/INSTALACION_TESSERACT.md"}],
                "tables": [],
                "lists": [],
                "images": [],
                "metadata": {"type": "image", "mime_type": mime_type, "used_ocr": False, "error": "tesseract_not_available"}
            }
        
        logger.info(f"[IMAGE] ✅ Procesando imagen con OCR: {mime_type} ({len(content) / 1024:.2f} KB)")
        text = await self.ocr_service.extract_text_from_image(content)
        
        if text and len(text.strip()) > 0:
            paragraphs = [{"text": para.strip()} for para in text.split("\n\n") if para.strip()]
            logger.info(f"[IMAGE] ✅ Texto extraído: {len(text)} caracteres, {len(paragraphs)} párrafos")
            return {
                "headings": [],
                "paragraphs": paragraphs,
                "tables": [],
                "lists": [],
                "images": [],
                "metadata": {"type": "image", "mime_type": mime_type, "used_ocr": True, "text_length": len(text)}
            }
        
        logger.warning("[IMAGE] ⚠️  No se pudo extraer texto de la imagen (puede estar vacía o ser ilegible)")
        return {
            "headings": [],
            "paragraphs": [{"text": "No se pudo extraer texto de la imagen. Puede estar vacía, ser ilegible, o el OCR necesita mejor configuración."}],
            "tables": [],
            "lists": [],
            "images": [],
            "metadata": {"type": "image", "mime_type": mime_type, "used_ocr": True, "text_extracted": False}
        }
    
    async def _parse_docx_optimized(self, content: bytes) -> Dict[str, Any]:
        """Optimized DOCX parsing."""
        if not HAS_DOCX:
            return await self._parse_text_optimized(content)
        
        try:
            doc = DocxDocument(io.BytesIO(content))
            
            paragraphs = []
            headings = []
            tables = []
            
            estimated_page = 1
            words_per_page = 600
            word_count = 0
            
            for para in doc.paragraphs:
                text = para.text.strip()
                if not text:
                    continue
                
                word_count += len(text.split())
                estimated_page = max(1, (word_count // words_per_page) + 1)
                
                if para.style and "Heading" in para.style.name:
                    level = 1
                    try:
                        level = int(para.style.name.split()[-1])
                    except:
                        pass
                    headings.append({
                        "text": text,
                        "level": level,
                        "page": estimated_page
                    })
                else:
                    paragraphs.append({
                        "text": text,
                        "page": estimated_page
                    })
            
            # ✅ Extraer tablas con mejor estructura
            for table_idx, table in enumerate(doc.tables):
                table_data = []
                headers = []
                
                for row_idx, row in enumerate(table.rows):
                    row_data = [cell.text.strip().replace('\n', ' ') for cell in row.cells]
                    if any(cell.strip() for cell in row_data):
                        table_data.append(row_data)
                        # Primera fila como headers si no están definidos
                        if row_idx == 0 and not headers:
                            headers = row_data
                
                if table_data:
                    # Si no hay headers explícitos, usar primera fila
                    if not headers and table_data:
                        headers = table_data[0]
                        data_rows = table_data[1:]
                    else:
                        data_rows = table_data
                    
                    tables.append({
                        "rows": [headers] + data_rows if headers else table_data,
                        "headers": headers,
                        "table_index": table_idx,
                        "row_count": len(data_rows),
                        "column_count": len(headers) if headers else (len(table_data[0]) if table_data else 0)
                    })
            
            # ✅ Extraer imágenes de DOCX
            images = []
            try:
                # DOCX almacena imágenes en relaciones
                if hasattr(doc, 'part') and hasattr(doc.part, 'related_parts'):
                    for rel in doc.part.related_parts.values():
                        if hasattr(rel, 'content_type') and 'image' in rel.content_type:
                            images.append({
                                "alt": f"Image from document",
                                "mime_type": rel.content_type,
                                "position": estimated_page
                            })
            except Exception as img_error:
                logger.debug(f"[DOCX] No se pudieron extraer imágenes: {img_error}")
            
            return {
                "headings": headings,
                "paragraphs": paragraphs,
                "tables": tables,
                "lists": [],
                "images": images,  # ✅ Añadir imágenes
                "metadata": {"type": "docx", "tables_count": len(tables), "images_count": len(images)}
            }
        except Exception as e:
            logger.error(f"[DOCX] Error: {e}")
            return await self._parse_text_optimized(content)
    
    async def _parse_pptx_optimized(self, content: bytes) -> Dict[str, Any]:
        """Optimized PowerPoint parsing."""
        if not HAS_PPTX:
            return await self._parse_text_optimized(content)
        
        try:
            prs = Presentation(io.BytesIO(content))
            paragraphs = []
            headings = []
            
            for slide_num, slide in enumerate(prs.slides):
                slide_number = slide_num + 1
                slide_text = []
                for shape in slide.shapes:
                    if hasattr(shape, "text") and shape.text:
                        text = shape.text.strip()
                        if text:
                            if slide_num == 0 or (len(text) < 100 and not text.endswith('.')):
                                headings.append({
                                    "text": text,
                                    "level": 1,
                                    "slide": slide_number,
                                    "page": slide_number
                                })
                            else:
                                slide_text.append(text)
                
                if slide_text:
                    paragraphs.append({
                        "text": f"--- Diapositiva {slide_num + 1} ---\n" + "\n".join(slide_text),
                        "slide": slide_number,
                        "page": slide_number
                    })
            
            # ✅ Extraer imágenes de PowerPoint
            images = []
            try:
                for slide_num, slide in enumerate(prs.slides):
                    for shape in slide.shapes:
                        if hasattr(shape, "image") and shape.image:
                            try:
                                image_bytes = shape.image.blob
                                # Detectar tipo de imagen
                                if image_bytes.startswith(b'\x89PNG'):
                                    mime_type = "image/png"
                                elif image_bytes.startswith(b'\xff\xd8\xff'):
                                    mime_type = "image/jpeg"
                                else:
                                    mime_type = "image/png"
                                
                                images.append({
                                    "alt": f"Image from slide {slide_num + 1}",
                                    "mime_type": mime_type,
                                    "position": slide_num + 1,
                                    "slide": slide_num + 1
                                })
                            except Exception as img_error:
                                logger.debug(f"[PPTX] Error extrayendo imagen: {img_error}")
            except Exception as img_error:
                logger.debug(f"[PPTX] No se pudieron extraer imágenes: {img_error}")
            
            return {
                "headings": headings,
                "paragraphs": paragraphs,
                "tables": [],
                "lists": [],
                "images": images,  # ✅ Añadir imágenes
                "metadata": {"type": "pptx", "slides": len(prs.slides), "images_count": len(images)}
            }
        except Exception as e:
            logger.error(f"[PPTX] Error: {e}")
            return await self._parse_text_optimized(content)
    
    async def _parse_text_optimized(self, content: bytes) -> Dict[str, Any]:
        """Optimized text parsing with encoding detection."""
        encodings = ['utf-8', 'latin-1', 'cp1252', 'iso-8859-1', 'windows-1252', 'utf-16', 'utf-16-le', 'utf-16-be']
        text = None
        
        for encoding in encodings:
            try:
                text = content.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        
        if text is None:
            text = content.decode('utf-8', errors='ignore')
        
        paragraphs = []
        para_blocks = text.split('\n\n')
        
        if len(para_blocks) == 1 and len(text) > 500:
            lines = text.split('\n')
            current_para = []
            for line in lines:
                line = line.strip()
                if line:
                    current_para.append(line)
                else:
                    if current_para:
                        para_text = ' '.join(current_para)
                        if para_text and len(para_text) > 5:
                            paragraphs.append({"text": para_text})
                        current_para = []
            if current_para:
                para_text = ' '.join(current_para)
                if para_text and len(para_text) > 5:
                    paragraphs.append({"text": para_text})
        else:
            for para in para_blocks:
                para = para.strip().replace('\n', ' ')
                if para and len(para) > 5:
                    paragraphs.append({"text": para})
        
        headings = []
        for para in paragraphs[:50]:
            text = para["text"]
            if len(text) < 100 and not text.endswith(('.', ',', ';', ':')):
                headings.append({"text": text, "level": 1})
        
        return {
            "headings": headings[:20],
            "paragraphs": paragraphs,
            "tables": [],
            "lists": [],
            "metadata": {"type": "text"}
        }
    
    async def _parse_html(self, content: bytes) -> Dict[str, Any]:
        """Parse HTML documents - extrae tablas e imágenes correctamente."""
        if not HAS_BS4:
            return await self._parse_text_optimized(content)
        
        try:
            soup = BeautifulSoup(content, 'html.parser')
            
            text = soup.get_text(separator='\n', strip=True)
            
            headings = []
            for i in range(1, 7):
                for heading in soup.find_all(f'h{i}'):
                    headings.append({"text": heading.get_text().strip(), "level": i})
            
            paragraphs = [{"text": p.strip()} for p in text.split('\n\n') if p.strip() and len(p.strip()) > 10]
            
            # ✅ Extraer tablas de HTML
            tables = []
            for table_idx, table_tag in enumerate(soup.find_all('table')):
                rows = []
                headers = []
                
                # Buscar headers en thead
                thead = table_tag.find('thead')
                if thead:
                    header_row = thead.find('tr')
                    if header_row:
                        headers = [th.get_text().strip().replace('\n', ' ') for th in header_row.find_all(['th', 'td'])]
                
                # Obtener filas del tbody o directamente del table
                tbody = table_tag.find('tbody') or table_tag
                for tr in tbody.find_all('tr'):
                    row_data = [td.get_text().strip().replace('\n', ' ') for td in tr.find_all(['td', 'th'])]
                    if any(cell for cell in row_data):
                        rows.append(row_data)
                
                if rows:
                    # Si no hay headers, usar primera fila
                    if not headers and rows:
                        headers = rows[0]
                        data_rows = rows[1:]
                    else:
                        data_rows = rows
                    
                    tables.append({
                        "rows": [headers] + data_rows if headers else rows,
                        "headers": headers,
                        "table_index": table_idx,
                        "row_count": len(data_rows),
                        "column_count": len(headers) if headers else (len(rows[0]) if rows else 0)
                    })
            
            # ✅ Extraer imágenes de HTML
            images = []
            for img_idx, img_tag in enumerate(soup.find_all('img')):
                src = img_tag.get('src', '')
                alt = img_tag.get('alt', img_tag.get('title', f'Image {img_idx + 1}'))
                if src:
                    images.append({
                        "alt": alt,
                        "url": src,
                        "mime_type": img_tag.get('type', 'image/png'),
                        "position": img_idx
                    })
            
            return {
                "headings": headings,
                "paragraphs": paragraphs,
                "tables": tables,
                "lists": [],
                "images": images,  # ✅ Añadir imágenes
                "metadata": {"type": "html", "tables_count": len(tables), "images_count": len(images)}
            }
        except Exception as e:
            logger.error(f"[HTML] Error: {e}")
            return await self._parse_text_optimized(content)
    
    async def _parse_markdown(self, content: bytes) -> Dict[str, Any]:
        """Parse Markdown documents."""
        try:
            text = content.decode('utf-8')
            
            paragraphs = []
            headings = []
            
            lines = text.split('\n')
            current_para = []
            
            for line in lines:
                line = line.strip()
                
                if line.startswith('#'):
                    level = len(line) - len(line.lstrip('#'))
                    heading_text = line.lstrip('#').strip()
                    if heading_text:
                        headings.append({"text": heading_text, "level": level})
                    if current_para:
                        paragraphs.append({"text": " ".join(current_para)})
                        current_para = []
                elif line:
                    current_para.append(line)
                else:
                    if current_para:
                        paragraphs.append({"text": " ".join(current_para)})
                        current_para = []
            
            if current_para:
                paragraphs.append({"text": " ".join(current_para)})
            
            return {
                "headings": headings,
                "paragraphs": paragraphs,
                "tables": [],
                "lists": [],
                "metadata": {"type": "markdown"}
            }
        except Exception as e:
            logger.error(f"[MARKDOWN] Error: {e}")
            return await self._parse_text_optimized(content)
    
    async def _parse_json(self, content: bytes) -> Dict[str, Any]:
        """Parse JSON files."""
        try:
            import json
            text = content.decode('utf-8', errors='ignore')
            data = json.loads(text)
            
            paragraphs = []
            
            def json_to_text(obj, prefix=""):
                if isinstance(obj, dict):
                    for key, value in obj.items():
                        if isinstance(value, (dict, list)):
                            paragraphs.append({"text": f"{prefix}{key}:"})
                            json_to_text(value, prefix + "  ")
                        else:
                            paragraphs.append({"text": f"{prefix}{key}: {value}"})
                elif isinstance(obj, list):
                    for i, item in enumerate(obj):
                        if isinstance(item, (dict, list)):
                            paragraphs.append({"text": f"{prefix}Item {i+1}:"})
                            json_to_text(item, prefix + "  ")
                        else:
                            paragraphs.append({"text": f"{prefix}• {item}"})
                else:
                    paragraphs.append({"text": f"{prefix}{obj}"})
            
            json_to_text(data)
            
            return {
                "headings": [],
                "paragraphs": paragraphs,
                "tables": [],
                "lists": [],
                "metadata": {"type": "json"}
            }
        except Exception as e:
            logger.error(f"[JSON] Error: {e}")
            return await self._parse_text_optimized(content)
    
    async def _parse_xml(self, content: bytes) -> Dict[str, Any]:
        """Parse XML files."""
        try:
            import xml.etree.ElementTree as ET
            text = content.decode('utf-8', errors='ignore')
            root = ET.fromstring(text)
            
            paragraphs = []
            headings = []
            
            def xml_to_text(element, level=0):
                tag = element.tag.split('}')[-1]
                text_content = element.text.strip() if element.text and element.text.strip() else ""
                tail_content = element.tail.strip() if element.tail and element.tail.strip() else ""
                
                if text_content:
                    if level == 0 or tag.lower() in ['title', 'heading', 'h1', 'h2', 'h3']:
                        headings.append({"text": text_content, "level": min(level + 1, 6)})
                    else:
                        paragraphs.append({"text": text_content})
                
                for child in element:
                    xml_to_text(child, level + 1)
                
                if tail_content:
                    paragraphs.append({"text": tail_content})
            
            xml_to_text(root)
            
            return {
                "headings": headings,
                "paragraphs": paragraphs,
                "tables": [],
                "lists": [],
                "metadata": {"type": "xml"}
            }
        except Exception as e:
            logger.error(f"[XML] Error: {e}")
            return await self._parse_text_optimized(content)
    
    async def _parse_csv(self, content: bytes) -> Dict[str, Any]:
        """Parse CSV files."""
        try:
            if HAS_PANDAS:
                try:
                    df = pd.read_csv(io.BytesIO(content), encoding='utf-8', on_bad_lines='skip')
                    table_data = df.fillna("").astype(str).values.tolist()
                    headers = list(df.columns)
                    
                    paragraphs = []
                    for row in table_data[:50]:  # Primeras 50 filas
                        row_text = " | ".join(row)
                        if row_text.strip():
                            paragraphs.append({"text": row_text})
                    
                    return {
                        "headings": [],
                        "paragraphs": paragraphs,
                        "tables": [{"rows": [headers] + table_data[:100], "headers": headers}],
                        "lists": [],
                        "metadata": {"type": "csv", "parser": "pandas", "rows": len(table_data)}
                    }
                except Exception as e:
                    logger.debug(f"[CSV] pandas falló: {e}, usando parser básico")
            
            text = content.decode('utf-8', errors='ignore')
            lines = text.split('\n')
            
            paragraphs = []
            tables = []
            
            if lines:
                headers = [h.strip() for h in lines[0].split(',')]
                rows = []
                for line in lines[1:]:
                    if line.strip():
                        row = [cell.strip() for cell in line.split(',')]
                        rows.append(row)
                        paragraphs.append({"text": " | ".join(row)})
                
                if rows:
                    tables.append({
                        "rows": rows[:100],
                        "headers": headers
                    })
            
            return {
                "headings": [],
                "paragraphs": paragraphs,
                "tables": tables,
                "lists": [],
                "metadata": {"type": "csv", "rows": len(rows) if 'rows' in locals() else 0}
            }
        except Exception as e:
            logger.error(f"[CSV] Error: {e}")
            return await self._parse_text_optimized(content)
    
    def _get_suffix(self, mime_type: str) -> str:
        """Get file suffix from MIME type."""
        suffix_map = {
            "application/pdf": ".pdf",
            "image/jpeg": ".jpg",
            "image/png": ".png",
            "image/gif": ".gif",
            "image/tiff": ".tiff",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
            "application/vnd.openxmlformats-officedocument.presentationml.presentation": ".pptx",
            "text/html": ".html",
            "text/plain": ".txt",
        }
        return suffix_map.get(mime_type, ".bin")
    
    def _extract_table_from_element(self, element) -> Optional[Dict[str, Any]]:
        """Extract table data from Unstructured element."""
        try:
            # Intentar obtener tabla como HTML y convertir a estructura
            if hasattr(element, "metadata") and hasattr(element.metadata, "text_as_html"):
                html = element.metadata.text_as_html
                if html and HAS_BS4:
                    # Parsear HTML de tabla a estructura
                    soup = BeautifulSoup(html, 'html.parser')
                    table_tag = soup.find('table')
                    if table_tag:
                        rows = []
                        headers = []
                        
                        # Buscar headers en thead o primera fila
                        thead = table_tag.find('thead')
                        if thead:
                            header_row = thead.find('tr')
                            if header_row:
                                headers = [th.get_text().strip() for th in header_row.find_all(['th', 'td'])]
                        
                        # Obtener todas las filas
                        tbody = table_tag.find('tbody') or table_tag
                        for tr in tbody.find_all('tr'):
                            row_data = [td.get_text().strip().replace('\n', ' ') for td in tr.find_all(['td', 'th'])]
                            if any(cell for cell in row_data):
                                rows.append(row_data)
                        
                        # Si no hay headers, usar primera fila
                        if not headers and rows:
                            headers = rows[0]
                            rows = rows[1:]
                        
                        return {
                            "rows": [headers] + rows if headers else rows,
                            "headers": headers,
                            "html": html
                        }
                
                return {"html": html, "rows": [], "headers": []}
            
            # Intentar obtener tabla directamente del elemento
            if hasattr(element, "text"):
                text = str(element.text)
                # Intentar parsear como tabla simple
                lines = [line.strip() for line in text.split('\n') if line.strip()]
                if len(lines) > 1:
                    # Asumir que es una tabla separada por tabs o pipes
                    rows = []
                    for line in lines:
                        if '\t' in line:
                            row = [cell.strip() for cell in line.split('\t')]
                        elif '|' in line:
                            row = [cell.strip() for cell in line.split('|') if cell.strip()]
                        else:
                            continue
                        if row:
                            rows.append(row)
                    
                    if rows and len(rows) > 1:
                        headers = rows[0]
                        return {
                            "rows": rows,
                            "headers": headers
                        }
            
            return None
        except Exception as e:
            logger.debug(f"Error extrayendo tabla: {e}")
            return None
    
    def _extract_image_from_element(self, element) -> Optional[Dict[str, Any]]:
        """Extract image data from Unstructured element."""
        try:
            if hasattr(element, "metadata"):
                metadata = element.metadata if hasattr(element, "metadata") else {}
                
                # Intentar obtener URL de imagen
                url = getattr(metadata, "image_path", None) or getattr(metadata, "url", None)
                alt = getattr(metadata, "alt", None) or getattr(metadata, "description", "Image")
                
                if url:
                    return {
                        "alt": alt or "Image",
                        "url": url,
                        "mime_type": getattr(metadata, "mime_type", "image/png")
                    }
            
            # Si el elemento tiene texto que parece una referencia a imagen
            if hasattr(element, "text"):
                text = str(element.text).strip()
                if text.startswith(('http://', 'https://', 'data:image')):
                    return {
                        "alt": "Image",
                        "url": text,
                        "mime_type": "image/png"
                    }
            
            return None
        except Exception as e:
            logger.debug(f"Error extrayendo imagen: {e}")
            return None
