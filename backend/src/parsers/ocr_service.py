"""OCR service for extracting text from images and scanned documents."""
from typing import Optional
import io
import logging
import os
import platform
from PIL import Image
import pytesseract
from pdf2image import convert_from_bytes
import numpy as np

logger = logging.getLogger(__name__)


class OCRService:
    """Service for OCR text extraction - BRUTAL VERSION."""
    
    def __init__(self):
        self.tesseract_path = None
        self._configure_tesseract_path()
        self.available = self._check_availability()
        
        if not self.available:
            logger.error("[OCR] ⚠️  TESSERACT NO DISPONIBLE - El OCR NO funcionará")
            logger.error("[OCR] Instala Tesseract: https://github.com/UB-Mannheim/tesseract/wiki")
            logger.error("[OCR] O ejecuta: scripts/setup/install_tesseract.ps1")
        else:
            logger.info(f"[OCR] ✅ Tesseract OCR disponible y configurado correctamente")
    
    def _configure_tesseract_path(self):
        """Configure Tesseract path - BRUTAL: busca en TODAS las ubicaciones posibles."""
        # Primero intentar verificar si ya está en PATH
        try:
            version = pytesseract.get_tesseract_version()
            logger.info(f"[OCR] Tesseract encontrado en PATH - versión: {version}")
            self.tesseract_path = "PATH"
            return
        except Exception as e:
            logger.debug(f"[OCR] Tesseract no en PATH: {e}")
        
        # Windows: buscar en TODAS las ubicaciones posibles
        if platform.system() == "Windows":
            username = os.getenv("USERNAME", "")
            common_paths = [
                r"C:\Program Files\Tesseract-OCR\tesseract.exe",
                r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
                r"C:\Users\{}\AppData\Local\Programs\Tesseract-OCR\tesseract.exe".format(username),
                r"C:\Tesseract-OCR\tesseract.exe",
                r"D:\Program Files\Tesseract-OCR\tesseract.exe",
                r"D:\Tesseract-OCR\tesseract.exe",
                # Buscar en todas las unidades
            ]
            
            # También buscar en variables de entorno
            tesseract_cmd = os.getenv("TESSERACT_CMD")
            if tesseract_cmd and os.path.exists(tesseract_cmd):
                common_paths.insert(0, tesseract_cmd)
            
            for path in common_paths:
                if os.path.exists(path):
                    pytesseract.pytesseract.tesseract_cmd = path
                    self.tesseract_path = path
                    logger.info(f"[OCR] ✅ Tesseract encontrado en: {path}")
                    return
            
            # Último intento: buscar recursivamente en Program Files (solo si no encontramos nada)
            logger.warning("[OCR] Tesseract no encontrado en ubicaciones comunes, buscando...")
            for drive in ['C:', 'D:']:
                if os.path.exists(drive):
                    try:
                        for root, dirs, files in os.walk(os.path.join(drive, "Program Files")):
                            if "tesseract.exe" in files:
                                tesseract_path = os.path.join(root, "tesseract.exe")
                                pytesseract.pytesseract.tesseract_cmd = tesseract_path
                                self.tesseract_path = tesseract_path
                                logger.info(f"[OCR] ✅ Tesseract encontrado en: {tesseract_path}")
                                return
                    except Exception:
                        continue
        
        # Linux/Mac
        elif platform.system() in ["Linux", "Darwin"]:
            common_paths = [
                "/usr/bin/tesseract",
                "/usr/local/bin/tesseract",
                "/opt/homebrew/bin/tesseract",  # macOS Homebrew
            ]
            for path in common_paths:
                if os.path.exists(path):
                    pytesseract.pytesseract.tesseract_cmd = path
                    self.tesseract_path = path
                    logger.info(f"[OCR] ✅ Tesseract encontrado en: {path}")
                    return
    
    def _check_availability(self) -> bool:
        """Check if OCR dependencies are available - BRUTAL: verifica TODO."""
        try:
            # Verificar que pytesseract puede encontrar tesseract
            version = pytesseract.get_tesseract_version()
            logger.info(f"[OCR] ✅ Tesseract OCR disponible - versión: {version}")
            
            # Verificar que los idiomas están disponibles
            try:
                langs = pytesseract.get_languages()
                logger.info(f"[OCR] Idiomas disponibles: {', '.join(langs[:5])}... (total: {len(langs)})")
                if 'spa' not in langs and 'eng' not in langs:
                    logger.warning("[OCR] ⚠️  Idiomas 'spa' o 'eng' no encontrados, el OCR puede fallar")
            except Exception as lang_error:
                logger.warning(f"[OCR] No se pudieron verificar idiomas: {lang_error}")
            
            return True
        except FileNotFoundError:
            logger.error("[OCR] ❌ Tesseract no encontrado - NO está instalado o no está en PATH")
            logger.error("[OCR] Instala Tesseract:")
            if platform.system() == "Windows":
                logger.error("[OCR]   1. Descarga: https://github.com/UB-Mannheim/tesseract/wiki")
                logger.error("[OCR]   2. O ejecuta: scripts/setup/install_tesseract.ps1")
            else:
                logger.error("[OCR]   sudo apt-get install tesseract-ocr  # Ubuntu/Debian")
                logger.error("[OCR]   brew install tesseract  # macOS")
            return False
        except Exception as e:
            logger.error(f"[OCR] ❌ Error verificando Tesseract: {e}")
            logger.error(f"[OCR] Tipo de error: {type(e).__name__}")
            if self.tesseract_path and self.tesseract_path != "PATH":
                logger.error(f"[OCR] Ruta configurada: {self.tesseract_path}")
                if not os.path.exists(self.tesseract_path):
                    logger.error(f"[OCR] ❌ La ruta configurada NO existe: {self.tesseract_path}")
            return False
    
    async def extract_text_from_image(self, image_bytes: bytes) -> str:
        """
        Extract text from image using OCR - BRUTAL: múltiples intentos y mejoras.
        
        Args:
            image_bytes: Image file bytes
        
        Returns:
            Extracted text
        """
        if not self.available:
            logger.warning("[OCR] ⚠️  OCR no disponible, no se puede extraer texto de imagen")
            return ""
        
        try:
            # Abrir imagen
            image = Image.open(io.BytesIO(image_bytes))
            logger.debug(f"[OCR] Imagen abierta: {image.size}, modo: {image.mode}")
            
            # Convertir a RGB si es necesario
            if image.mode != 'RGB':
                image = image.convert('RGB')
                logger.debug(f"[OCR] Imagen convertida a RGB")
            
            # Mejorar calidad de imagen para OCR
            # Aumentar tamaño si es muy pequeño
            width, height = image.size
            if width < 300 or height < 300:
                scale = max(300 / width, 300 / height)
                new_size = (int(width * scale), int(height * scale))
                image = image.resize(new_size, Image.Resampling.LANCZOS)
                logger.debug(f"[OCR] Imagen redimensionada: {new_size}")
            
            # Intentar OCR con múltiples configuraciones
            text = ""
            
            # Configuración 1: Español + Inglés (por defecto)
            try:
                text = pytesseract.image_to_string(
                    image, 
                    lang='spa+eng',
                    config='--psm 6 --oem 3'  # PSM 6: Bloque uniforme de texto, OEM 3: LSTM
                )
                logger.debug(f"[OCR] Texto extraído (spa+eng): {len(text)} caracteres")
            except Exception as e1:
                logger.debug(f"[OCR] Error con spa+eng: {e1}, intentando solo eng...")
                try:
                    # Configuración 2: Solo inglés
                    text = pytesseract.image_to_string(
                        image,
                        lang='eng',
                        config='--psm 6 --oem 3'
                    )
                    logger.debug(f"[OCR] Texto extraído (eng): {len(text)} caracteres")
                except Exception as e2:
                    logger.debug(f"[OCR] Error con eng: {e2}, intentando sin idioma...")
                    try:
                        # Configuración 3: Sin idioma específico
                        text = pytesseract.image_to_string(
                            image,
                            config='--psm 6 --oem 3'
                        )
                        logger.debug(f"[OCR] Texto extraído (sin idioma): {len(text)} caracteres")
                    except Exception as e3:
                        logger.error(f"[OCR] ❌ Todos los intentos de OCR fallaron: {e3}")
                        raise e3
            
            text = text.strip()
            if text:
                logger.info(f"[OCR] ✅ Texto extraído de imagen: {len(text)} caracteres")
            else:
                logger.warning("[OCR] ⚠️  No se extrajo texto de la imagen (puede estar vacía o ser ilegible)")
            
            return text
        except Exception as e:
            logger.error(f"[OCR] ❌ Error en OCR de imagen: {e}", exc_info=True)
            logger.error(f"[OCR] Tipo de error: {type(e).__name__}")
            if not self.available:
                logger.error("[OCR] Tesseract no está disponible - verifica la instalación")
            return ""
    
    async def extract_text_from_pdf_images(self, pdf_bytes: bytes) -> str:
        """
        Extract text from PDF pages that are images (scanned PDFs) - BRUTAL: todas las páginas.
        
        Args:
            pdf_bytes: PDF file bytes
        
        Returns:
            Extracted text from all pages
        """
        if not self.available:
            logger.warning("[OCR] ⚠️  OCR no disponible, PDF completo sin procesar")
            return ""
        
        try:
            logger.info("[OCR] Convirtiendo PDF completo a imágenes (DPI 300)...")
            # Convertir PDF a imágenes con alta resolución
            images = convert_from_bytes(pdf_bytes, dpi=300)
            logger.info(f"[OCR] PDF convertido: {len(images)} páginas")
            
            all_text = []
            for i, image in enumerate(images):
                logger.debug(f"[OCR] Procesando página {i+1}/{len(images)}...")
                try:
                    # Usar el mismo método robusto
                    text = ""
                    try:
                        text = pytesseract.image_to_string(
                            image,
                            lang='spa+eng',
                            config='--psm 6 --oem 3'
                        )
                    except Exception:
                        try:
                            text = pytesseract.image_to_string(
                                image,
                                lang='eng',
                                config='--psm 6 --oem 3'
                            )
                        except Exception:
                            text = pytesseract.image_to_string(
                                image,
                                config='--psm 6 --oem 3'
                            )
                    
                    text = text.strip()
                    if text:
                        all_text.append(f"--- Página {i+1} ---\n{text}")
                        logger.debug(f"[OCR] ✅ Página {i+1}: {len(text)} caracteres")
                    else:
                        logger.debug(f"[OCR] ⚠️  Página {i+1}: sin texto")
                except Exception as page_error:
                    logger.error(f"[OCR] ❌ Error en página {i+1}: {page_error}")
                    continue
            
            result = "\n\n".join(all_text)
            logger.info(f"[OCR] ✅ PDF procesado: {len(all_text)}/{len(images)} páginas con texto")
            return result
        except Exception as e:
            logger.error(f"[OCR] ❌ Error en OCR de PDF completo: {e}", exc_info=True)
            return ""
    
    async def extract_text_from_pdf_page(self, pdf_bytes: bytes, page_num: int) -> str:
        """
        Extract text from a specific PDF page using OCR - BRUTAL: mejor calidad.
        
        Args:
            pdf_bytes: PDF file bytes
            page_num: Page number (0-indexed)
        
        Returns:
            Extracted text from the page
        """
        if not self.available:
            logger.warning(f"[OCR] ⚠️  OCR no disponible, página {page_num + 1} sin procesar")
            return ""
        
        try:
            logger.debug(f"[OCR] Convirtiendo PDF página {page_num + 1} a imagen (DPI 300)...")
            # Convertir PDF a imágenes con alta resolución
            images = convert_from_bytes(pdf_bytes, dpi=300, first_page=page_num + 1, last_page=page_num + 1)
            
            if not images:
                logger.warning(f"[OCR] ⚠️  No se pudo convertir página {page_num + 1} a imagen")
                return ""
            
            if page_num >= len(images):
                logger.warning(f"[OCR] ⚠️  Página {page_num + 1} fuera de rango (total: {len(images)})")
                return ""
            
            # Extraer texto de la página específica
            image = images[0]  # Solo una imagen porque convertimos solo esa página
            logger.debug(f"[OCR] Procesando imagen de página {page_num + 1}: {image.size}")
            
            # Usar el mismo método robusto que extract_text_from_image
            text = ""
            try:
                text = pytesseract.image_to_string(
                    image,
                    lang='spa+eng',
                    config='--psm 6 --oem 3'
                )
            except Exception as e1:
                logger.debug(f"[OCR] Error con spa+eng en página {page_num + 1}: {e1}, intentando eng...")
                try:
                    text = pytesseract.image_to_string(
                        image,
                        lang='eng',
                        config='--psm 6 --oem 3'
                    )
                except Exception as e2:
                    logger.debug(f"[OCR] Error con eng en página {page_num + 1}: {e2}, intentando sin idioma...")
                    text = pytesseract.image_to_string(
                        image,
                        config='--psm 6 --oem 3'
                    )
            
            text = text.strip()
            if text:
                logger.info(f"[OCR] ✅ Texto extraído de página {page_num + 1}: {len(text)} caracteres")
            else:
                logger.debug(f"[OCR] ⚠️  No se extrajo texto de página {page_num + 1} (puede estar vacía)")
            
            return text
        except Exception as e:
            logger.error(f"[OCR] ❌ Error en OCR de página {page_num + 1}: {e}", exc_info=True)
            return ""
    
    def is_image_file(self, mime_type: str) -> bool:
        """Check if file is an image."""
        image_types = [
            'image/jpeg', 'image/jpg', 'image/png', 
            'image/gif', 'image/bmp', 'image/tiff', 'image/webp'
        ]
        return mime_type.lower() in image_types
    
    def needs_ocr(self, mime_type: str, content: bytes) -> bool:
        """
        Determine if file needs OCR processing.
        
        Args:
            mime_type: MIME type of the file
            content: File content bytes
        
        Returns:
            True if OCR is needed
        """
        # Imágenes siempre necesitan OCR
        if self.is_image_file(mime_type):
            return True
        
        # PDFs pueden ser escaneados (solo imágenes) o con texto
        if mime_type == 'application/pdf':
            # Intentar extraer texto primero
            try:
                from PyPDF2 import PdfReader
                reader = PdfReader(io.BytesIO(content))
                text_content = ""
                for page in reader.pages[:3]:  # Verificar primeras 3 páginas
                    text_content += page.extract_text() or ""
                
                # Si hay muy poco texto, probablemente es escaneado
                if len(text_content.strip()) < 100:
                    return True
            except:
                # Si falla, asumir que necesita OCR
                return True
        
        return False

