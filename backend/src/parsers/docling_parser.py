"""Docling parser implementation with OCR support."""
from typing import Dict, Any, Optional
import io
import re

# Para parsing básico mientras no tenemos Docling
try:
    import PyPDF2
    HAS_PDF = True
except ImportError:
    HAS_PDF = False

try:
    from docx import Document as DocxDocument
    HAS_DOCX = True
except ImportError:
    HAS_DOCX = False

# OCR support
try:
    from backend.src.parsers.ocr_service import OCRService
    HAS_OCR = True
except ImportError:
    HAS_OCR = False
    OCRService = None


class DoclingParser:
    """Parser using Docling for semantic document parsing with OCR support."""
    
    def __init__(self):
        # TODO: Initialize Docling converter when available
        # from docling.document_converter import DocumentConverter
        # self.converter = DocumentConverter()
        self.ocr_service = OCRService() if HAS_OCR else None
    
    async def parse(self, content: bytes, mime_type: Optional[str] = None) -> Dict[str, Any]:
        """
        Parse document content into structured format.
        Supports OCR for images and scanned documents.
        
        Returns:
            {
                "headings": [...],
                "paragraphs": [...],
                "tables": [...],
                "lists": [...],
                "metadata": {...}
            }
        """
        # Detectar MIME type si no se proporciona
        if not mime_type:
            mime_type = self._detect_mime_type(content)
        
        # Verificar si es imagen y necesita OCR
        if self.ocr_service and self.ocr_service.is_image_file(mime_type):
            print(f"📸 Imagen detectada ({mime_type}), usando OCR...")
            text = await self.ocr_service.extract_text_from_image(content)
            if text:
                paragraphs = [{"text": para.strip()} for para in text.split("\n\n") if para.strip()]
                return {
                    "headings": [],
                    "paragraphs": paragraphs,
                    "tables": [],
                    "lists": [],
                    "metadata": {"type": "image", "mime_type": mime_type, "used_ocr": True}
                }
        
        # Determinar tipo de archivo
        if mime_type:
            if "pdf" in mime_type.lower():
                return await self._parse_pdf(content)
            elif "word" in mime_type.lower() or "document" in mime_type.lower() or mime_type.endswith("docx"):
                return await self._parse_docx(content)
            elif "excel" in mime_type.lower() or "spreadsheet" in mime_type.lower():
                return await self._parse_excel(content)
            elif "powerpoint" in mime_type.lower() or "presentation" in mime_type.lower():
                return await self._parse_pptx(content)
            elif "text" in mime_type.lower() or "plain" in mime_type.lower():
                return await self._parse_text(content)
        
        # Intentar detectar por contenido
        if content.startswith(b"%PDF"):
            return await self._parse_pdf(content)
        elif content.startswith(b"PK") and b"word/" in content[:2000]:
            return await self._parse_docx(content)
        elif content.startswith(b"PK") and b"xl/" in content[:2000]:
            return await self._parse_excel(content)
        elif content.startswith(b"PK") and b"ppt/" in content[:2000]:
            return await self._parse_pptx(content)
        else:
            # Intentar como texto
            return await self._parse_text(content)
    
    def _detect_mime_type(self, content: bytes) -> str:
        """Detect MIME type from content magic bytes."""
        if content.startswith(b'%PDF'):
            return "application/pdf"
        elif content.startswith(b'\x89PNG'):
            return "image/png"
        elif content.startswith(b'\xff\xd8\xff'):
            return "image/jpeg"
        elif content.startswith(b'PK\x03\x04'):
            # Podría ser DOCX, XLSX, PPTX, etc.
            if b'word/' in content[:2000]:
                return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            elif b'xl/' in content[:2000]:
                return "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            elif b'ppt/' in content[:2000]:
                return "application/vnd.openxmlformats-officedocument.presentationml.presentation"
            return "application/zip"
        return "application/octet-stream"
    
    async def _parse_excel(self, content: bytes) -> Dict[str, Any]:
        """Parse Excel files."""
        try:
            import openpyxl
            workbook = openpyxl.load_workbook(io.BytesIO(content))
            paragraphs = []
            for sheet_name in workbook.sheetnames:
                sheet = workbook[sheet_name]
                paragraphs.append({"text": f"--- Hoja: {sheet_name} ---"})
                for row in sheet.iter_rows(values_only=True):
                    row_text = " | ".join([str(cell) if cell else "" for cell in row])
                    if row_text.strip():
                        paragraphs.append({"text": row_text})
            return {
                "headings": [],
                "paragraphs": paragraphs,
                "tables": [],
                "lists": [],
                "metadata": {"type": "excel"}
            }
        except ImportError:
            print("⚠️  openpyxl no instalado. Instala con: pip install openpyxl")
            return await self._parse_text(content)
        except Exception as e:
            print(f"Error parseando Excel: {e}")
            return await self._parse_text(content)
    
    async def _parse_pptx(self, content: bytes) -> Dict[str, Any]:
        """Parse PowerPoint files."""
        try:
            from pptx import Presentation
            prs = Presentation(io.BytesIO(content))
            paragraphs = []
            for i, slide in enumerate(prs.slides):
                paragraphs.append({"text": f"--- Diapositiva {i+1} ---"})
                for shape in slide.shapes:
                    if hasattr(shape, "text") and shape.text:
                        paragraphs.append({"text": shape.text})
            return {
                "headings": [],
                "paragraphs": paragraphs,
                "tables": [],
                "lists": [],
                "metadata": {"type": "pptx"}
            }
        except ImportError:
            print("⚠️  python-pptx no instalado. Instala con: pip install python-pptx")
            return await self._parse_text(content)
        except Exception as e:
            print(f"Error parseando PowerPoint: {e}")
            return await self._parse_text(content)
    
    async def _parse_pdf(self, content: bytes) -> Dict[str, Any]:
        """Parse PDF file with OCR support for scanned PDFs."""
        # Verificar si necesita OCR (PDF escaneado)
        if self.ocr_service and self.ocr_service.needs_ocr("application/pdf", content):
            print("📸 PDF escaneado detectado, usando OCR...")
            text = await self.ocr_service.extract_text_from_pdf_images(content)
            if text:
                paragraphs = [{"text": para.strip()} for para in text.split("\n\n") if para.strip()]
                return {
                    "headings": [],
                    "paragraphs": paragraphs,
                    "tables": [],
                    "lists": [],
                    "metadata": {"type": "pdf", "used_ocr": True}
                }
        
        # Parsing normal de PDF con texto
        if not HAS_PDF:
            # Fallback: extraer texto básico
            return await self._parse_text(content)
        
        try:
            pdf_file = io.BytesIO(content)
            pdf_reader = PyPDF2.PdfReader(pdf_file)
            
            paragraphs = []
            for page_num, page in enumerate(pdf_reader.pages):
                text = page.extract_text()
                if text.strip():
                    paragraphs.append({
                        "text": text,
                        "page": page_num + 1
                    })
            
            # Si hay muy poco texto, intentar OCR
            total_text = " ".join([p["text"] for p in paragraphs])
            if len(total_text.strip()) < 100 and self.ocr_service:
                print("⚠️  PDF con poco texto, intentando OCR...")
                ocr_text = await self.ocr_service.extract_text_from_pdf_images(content)
                if ocr_text and len(ocr_text) > len(total_text):
                    paragraphs = [{"text": para.strip()} for para in ocr_text.split("\n\n") if para.strip()]
                    return {
                        "headings": [],
                        "paragraphs": paragraphs,
                        "tables": [],
                        "lists": [],
                        "metadata": {"type": "pdf", "used_ocr": True, "pages": len(pdf_reader.pages)}
                    }
            
            return {
                "headings": [],
                "paragraphs": paragraphs,
                "tables": [],
                "lists": [],
                "metadata": {"type": "pdf", "pages": len(pdf_reader.pages), "used_ocr": False}
            }
        except Exception as e:
            # Si falla, intentar OCR como último recurso
            if self.ocr_service:
                print(f"Error parseando PDF, intentando OCR: {e}")
                text = await self.ocr_service.extract_text_from_pdf_images(content)
                if text:
                    paragraphs = [{"text": para.strip()} for para in text.split("\n\n") if para.strip()]
                    return {
                        "headings": [],
                        "paragraphs": paragraphs,
                        "tables": [],
                        "lists": [],
                        "metadata": {"type": "pdf", "used_ocr": True, "error": str(e)}
                    }
            # Fallback a texto
            return await self._parse_text(content)
    
    async def _parse_docx(self, content: bytes) -> Dict[str, Any]:
        """Parse DOCX file."""
        if not HAS_DOCX:
            return await self._parse_text(content)
        
        try:
            docx_file = io.BytesIO(content)
            doc = DocxDocument(docx_file)
            
            paragraphs = []
            headings = []
            
            for para in doc.paragraphs:
                text = para.text.strip()
                if not text:
                    continue
                
                # Detectar headings por estilo
                if para.style and "Heading" in para.style.name:
                    headings.append({
                        "text": text,
                        "level": int(para.style.name.split()[-1]) if para.style.name.split()[-1].isdigit() else 1
                    })
                else:
                    paragraphs.append({"text": text})
            
            return {
                "headings": headings,
                "paragraphs": paragraphs,
                "tables": [],
                "lists": [],
                "metadata": {"type": "docx"}
            }
        except Exception as e:
            return await self._parse_text(content)
    
    async def _parse_text(self, content: bytes) -> Dict[str, Any]:
        """Parse plain text file."""
        try:
            # Intentar diferentes encodings
            text = None
            for encoding in ['utf-8', 'latin-1', 'cp1252']:
                try:
                    text = content.decode(encoding)
                    break
                except UnicodeDecodeError:
                    continue
            
            if text is None:
                text = content.decode('utf-8', errors='ignore')
            
            # Dividir en párrafos
            paragraphs = []
            for para in text.split('\n\n'):
                para = para.strip().replace('\n', ' ')
                if para:
                    paragraphs.append({"text": para})
            
            # Detectar headings simples (líneas que terminan sin punto)
            headings = []
            for para in paragraphs:
                text = para["text"]
                if len(text) < 100 and not text.endswith('.') and not text.endswith(','):
                    headings.append({"text": text, "level": 1})
            
            return {
                "headings": headings,
                "paragraphs": paragraphs,
                "tables": [],
                "lists": [],
                "metadata": {"type": "text"}
            }
        except Exception as e:
            return {
                "headings": [],
                "paragraphs": [{"text": str(content[:1000], errors='ignore')}],
                "tables": [],
                "lists": [],
                "metadata": {"type": "unknown", "error": str(e)}
            }
