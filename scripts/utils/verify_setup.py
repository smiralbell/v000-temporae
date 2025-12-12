"""Script para verificar que el setup está correcto."""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from backend.src.config import settings

def verify_setup():
    """Verificar configuración."""
    print("=" * 60)
    print("VERIFICACIÓN DE SETUP")
    print("=" * 60)
    print()
    
    checks = []
    
    # Verificar variables de entorno
    if settings.database_url:
        checks.append(("DATABASE_URL", True))
    else:
        checks.append(("DATABASE_URL", False))
    
    if settings.qdrant_url:
        checks.append(("QDRANT_URL", True))
    else:
        checks.append(("QDRANT_URL", False))
    
    if settings.jwt_secret_key and settings.jwt_secret_key != "your-secret-key-change-in-production":
        checks.append(("JWT_SECRET_KEY", True))
    else:
        checks.append(("JWT_SECRET_KEY", False))
    
    if settings.openrouter_api_key:
        checks.append(("OPENROUTER_API_KEY", True))
    else:
        checks.append(("OPENROUTER_API_KEY", False))
    
    # Mostrar resultados
    all_ok = True
    for name, ok in checks:
        status = "[OK]" if ok else "[FALTA]"
        print(f"{status} {name}")
        if not ok:
            all_ok = False
    
    print()
    if all_ok:
        print("=" * 60)
        print("[OK] SETUP CORRECTO")
        print("=" * 60)
    else:
        print("=" * 60)
        print("[ERROR] FALTAN CONFIGURACIONES")
        print("=" * 60)
        print("Revisa el archivo .env")
    
    return all_ok

if __name__ == "__main__":
    success = verify_setup()
    sys.exit(0 if success else 1)
