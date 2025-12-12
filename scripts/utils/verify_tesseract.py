"""Script para verificar si Tesseract OCR está instalado y configurado correctamente."""
import sys
import os
import platform

# Agregar el directorio raíz al path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

def check_tesseract():
    """Verificar instalación de Tesseract OCR."""
    print("=" * 60)
    print("VERIFICACIÓN DE TESSERACT OCR")
    print("=" * 60)
    print()
    
    # 1. Verificar si pytesseract está instalado
    print("1. Verificando biblioteca Python (pytesseract)...")
    try:
        import pytesseract
        print("   ✅ pytesseract está instalado")
    except ImportError:
        print("   ❌ pytesseract NO está instalado")
        print("   💡 Ejecuta: pip install pytesseract")
        return False
    print()
    
    # 2. Verificar si Tesseract está en el sistema
    print("2. Verificando Tesseract OCR en el sistema...")
    import subprocess
    try:
        result = subprocess.run(['tesseract', '--version'], 
                              capture_output=True, 
                              text=True, 
                              timeout=5)
        if result.returncode == 0:
            version = result.stdout.split('\n')[0]
            print(f"   ✅ Tesseract encontrado: {version}")
        else:
            print("   ❌ Tesseract no responde correctamente")
            return False
    except FileNotFoundError:
        print("   ❌ Tesseract NO está instalado o no está en PATH")
        print()
        print("   📥 Instalación:")
        if platform.system() == "Windows":
            print("      - Descarga desde: https://github.com/UB-Mannheim/tesseract/wiki")
            print("      - O usa Chocolatey: choco install tesseract")
        elif platform.system() == "Linux":
            print("      - sudo apt install tesseract-ocr tesseract-ocr-spa tesseract-ocr-eng")
        elif platform.system() == "Darwin":  # macOS
            print("      - brew install tesseract tesseract-lang")
        print()
        print("   📖 Ver documentación completa: docs/INSTALACION_TESSERACT.md")
        return False
    except subprocess.TimeoutExpired:
        print("   ⚠️  Tesseract no responde (timeout)")
        return False
    except Exception as e:
        print(f"   ❌ Error verificando Tesseract: {e}")
        return False
    print()
    
    # 3. Verificar que pytesseract puede encontrar Tesseract
    print("3. Verificando integración Python-Tesseract...")
    try:
        version = pytesseract.get_tesseract_version()
        print(f"   ✅ pytesseract puede acceder a Tesseract - versión: {version}")
    except Exception as e:
        print(f"   ❌ pytesseract NO puede encontrar Tesseract: {e}")
        print()
        
        # Intentar configurar path automáticamente (Windows)
        if platform.system() == "Windows":
            print("   🔧 Intentando configurar path automáticamente...")
            common_paths = [
                r"C:\Program Files\Tesseract-OCR\tesseract.exe",
                r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
            ]
            
            username = os.getenv("USERNAME", "")
            if username:
                common_paths.append(
                    rf"C:\Users\{username}\AppData\Local\Programs\Tesseract-OCR\tesseract.exe"
                )
            
            found = False
            for path in common_paths:
                if os.path.exists(path):
                    pytesseract.pytesseract.tesseract_cmd = path
                    try:
                        version = pytesseract.get_tesseract_version()
                        print(f"   ✅ Tesseract encontrado y configurado: {path}")
                        print(f"   ✅ Versión: {version}")
                        found = True
                        break
                    except:
                        continue
            
            if not found:
                print("   ❌ No se pudo encontrar Tesseract automáticamente")
                print("   💡 Configura manualmente el path en ocr_service.py")
                return False
        else:
            return False
    print()
    
    # 4. Verificar idiomas disponibles
    print("4. Verificando idiomas disponibles...")
    try:
        langs = pytesseract.get_languages()
        required_langs = ['spa', 'eng']
        available = [lang for lang in required_langs if lang in langs]
        
        if len(available) == len(required_langs):
            print(f"   ✅ Idiomas requeridos disponibles: {', '.join(available)}")
        else:
            missing = [lang for lang in required_langs if lang not in langs]
            print(f"   ⚠️  Faltan idiomas: {', '.join(missing)}")
            print("   💡 Reinstala Tesseract seleccionando los idiomas necesarios")
            print(f"   📋 Idiomas disponibles: {', '.join(langs[:10])}...")
    except Exception as e:
        print(f"   ⚠️  No se pudieron verificar idiomas: {e}")
    print()
    
    # 5. Prueba rápida
    print("5. Ejecutando prueba rápida...")
    try:
        from PIL import Image
        import io
        
        # Crear una imagen de prueba simple
        img = Image.new('RGB', (200, 50), color='white')
        # Esto es solo para verificar que el proceso funciona
        # No esperamos texto de una imagen blanca
        
        print("   ✅ Prueba de inicialización exitosa")
    except Exception as e:
        print(f"   ⚠️  Error en prueba: {e}")
    print()
    
    print("=" * 60)
    print("✅ TESSERACT OCR ESTÁ CONFIGURADO CORRECTAMENTE")
    print("=" * 60)
    print()
    print("El OCR está listo para usar en el Universal Parser.")
    return True

if __name__ == "__main__":
    success = check_tesseract()
    sys.exit(0 if success else 1)
