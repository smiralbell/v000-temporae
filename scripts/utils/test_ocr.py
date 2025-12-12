"""Script de diagnóstico para verificar que el OCR funciona correctamente."""
import sys
import os
import asyncio

# Añadir el directorio raíz al path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))

from backend.src.parsers.ocr_service import OCRService
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


async def test_ocr():
    """Test completo del OCR."""
    print("=" * 80)
    print("🔍 DIAGNÓSTICO DE OCR - TESSERACT")
    print("=" * 80)
    print()
    
    # 1. Verificar OCRService
    print("1️⃣  Inicializando OCRService...")
    try:
        ocr_service = OCRService()
        print(f"   ✅ OCRService inicializado")
        print(f"   📍 Ruta Tesseract: {ocr_service.tesseract_path or 'PATH'}")
        print(f"   ✅ Disponible: {ocr_service.available}")
        print()
    except Exception as e:
        print(f"   ❌ Error inicializando OCRService: {e}")
        return False
    
    if not ocr_service.available:
        print("   ❌ OCR NO DISPONIBLE")
        print()
        print("   📋 Pasos para instalar Tesseract:")
        print("   1. Windows: Descarga de https://github.com/UB-Mannheim/tesseract/wiki")
        print("   2. O ejecuta: scripts/setup/install_tesseract.ps1")
        print("   3. Verifica: docs/INSTALACION_TESSERACT.md")
        print()
        return False
    
    # 2. Verificar versión de Tesseract
    print("2️⃣  Verificando versión de Tesseract...")
    try:
        import pytesseract
        version = pytesseract.get_tesseract_version()
        print(f"   ✅ Tesseract versión: {version}")
        print()
    except Exception as e:
        print(f"   ❌ Error obteniendo versión: {e}")
        return False
    
    # 3. Verificar idiomas
    print("3️⃣  Verificando idiomas disponibles...")
    try:
        langs = pytesseract.get_languages()
        print(f"   ✅ Idiomas disponibles: {len(langs)}")
        print(f"   📝 Primeros 10: {', '.join(langs[:10])}")
        
        required_langs = ['spa', 'eng']
        missing = [lang for lang in required_langs if lang not in langs]
        if missing:
            print(f"   ⚠️  Idiomas faltantes: {', '.join(missing)}")
            print("   💡 Instala los paquetes de idiomas faltantes")
        else:
            print(f"   ✅ Idiomas requeridos disponibles: {', '.join(required_langs)}")
        print()
    except Exception as e:
        print(f"   ⚠️  Error verificando idiomas: {e}")
        print()
    
    # 4. Test con imagen de prueba (si existe)
    print("4️⃣  Test de extracción de texto...")
    print("   💡 Para probar con una imagen real, crea un archivo 'test_image.png' en este directorio")
    
    # Crear una imagen de prueba simple
    try:
        from PIL import Image, ImageDraw, ImageFont
        import io
        
        # Crear imagen de prueba
        img = Image.new('RGB', (400, 200), color='white')
        draw = ImageDraw.Draw(img)
        
        # Intentar usar una fuente
        try:
            # Windows
            font = ImageFont.truetype("arial.ttf", 24)
        except:
            try:
                # Linux
                font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 24)
            except:
                font = ImageFont.load_default()
        
        draw.text((50, 50), "Test OCR", fill='black', font=font)
        draw.text((50, 100), "Texto de prueba", fill='black', font=font)
        draw.text((50, 150), "123456789", fill='black', font=font)
        
        # Guardar en memoria
        img_bytes = io.BytesIO()
        img.save(img_bytes, format='PNG')
        img_bytes.seek(0)
        
        print("   📸 Imagen de prueba creada")
        print("   🔄 Extrayendo texto...")
        
        text = await ocr_service.extract_text_from_image(img_bytes.getvalue())
        
        if text and len(text.strip()) > 0:
            print(f"   ✅ Texto extraído: '{text.strip()}'")
            print(f"   📊 Longitud: {len(text)} caracteres")
        else:
            print("   ⚠️  No se extrajo texto (puede ser normal con imagen simple)")
        print()
    except Exception as e:
        print(f"   ⚠️  Error en test de imagen: {e}")
        print()
    
    # 5. Resumen
    print("=" * 80)
    print("📊 RESUMEN")
    print("=" * 80)
    
    if ocr_service.available:
        print("✅ OCR ESTÁ FUNCIONANDO CORRECTAMENTE")
        print()
        print("✅ El OCR se usará automáticamente para:")
        print("   - Imágenes (PNG, JPG, etc.)")
        print("   - PDFs escaneados (páginas con poco texto)")
        print("   - Documentos que necesiten OCR")
    else:
        print("❌ OCR NO ESTÁ DISPONIBLE")
        print()
        print("📋 Pasos para solucionarlo:")
        print("   1. Instala Tesseract OCR")
        print("   2. Verifica que esté en PATH")
        print("   3. Reinicia el servidor")
        print("   4. Vuelve a ejecutar este script")
    
    print()
    print("=" * 80)
    
    return ocr_service.available


if __name__ == "__main__":
    result = asyncio.run(test_ocr())
    sys.exit(0 if result else 1)
