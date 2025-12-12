"""Script para verificar conexión a Qdrant."""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from backend.src.vector.qdrant_service import QdrantVectorService

def verify_qdrant():
    """Verificar Qdrant."""
    print("=" * 60)
    print("VERIFICACIÓN DE QDRANT")
    print("=" * 60)
    print()
    
    try:
        service = QdrantVectorService()
        if service.client:
            collections = service.client.get_collections()
            print(f"[OK] Qdrant conectado")
            print(f"[INFO] Colecciones: {len(collections.collections)}")
            for col in collections.collections:
                print(f"  - {col.name}")
            return True
        else:
            print("[ERROR] No se pudo conectar a Qdrant")
            return False
    except Exception as e:
        print(f"[ERROR] Error: {e}")
        return False

if __name__ == "__main__":
    success = verify_qdrant()
    sys.exit(0 if success else 1)
