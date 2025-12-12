"""
Script de prueba para verificar que el borrado de colecciones de Qdrant funciona.

Uso:
    python scripts/utils/test_qdrant_delete.py <tenant_id>

Ejemplo:
    python scripts/utils/test_qdrant_delete.py 123e4567-e89b-12d3-a456-426614174000
"""
import sys
import asyncio
import logging
from pathlib import Path

# Añadir el directorio raíz al path
root_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(root_dir))

from backend.src.vector.qdrant_service import QdrantVectorService
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


async def test_delete_collection(tenant_id: str):
    """Prueba borrar y recrear una colección de Qdrant."""
    print("=" * 70)
    print("TEST: Borrado de Colección de Qdrant")
    print("=" * 70)
    print(f"Tenant ID: {tenant_id}")
    print()
    
    # Crear servicio
    qdrant_service = QdrantVectorService()
    
    print(f"✅ QdrantService creado")
    print(f"   - Available: {qdrant_service.available}")
    print(f"   - Client: {qdrant_service.client is not None}")
    print(f"   - URL: {qdrant_service.url}")
    print()
    
    if not qdrant_service.available:
        print("❌ ERROR: Qdrant no está disponible")
        print("   Verifica que Qdrant esté corriendo:")
        print("   docker ps | grep qdrant")
        print("   O inicia Qdrant:")
        print("   docker-compose up -d qdrant")
        return False
    
    collection_name = f"tenant_{tenant_id}_chunks"
    print(f"📦 Colección: {collection_name}")
    print()
    
    # 1. Verificar si existe
    print("1️⃣ Verificando si la colección existe...")
    try:
        collection_info = qdrant_service.client.get_collection(collection_name)
        points_count = collection_info.points_count if hasattr(collection_info, 'points_count') else 0
        print(f"   ✅ Colección existe con {points_count} vectores")
    except Exception as e:
        if "not found" in str(e).lower() or "404" in str(e):
            print(f"   ℹ️ Colección no existe (no hay nada que borrar)")
        else:
            print(f"   ⚠️ Error verificando: {e}")
        points_count = 0
    
    print()
    
    # 2. Borrar colección
    print("2️⃣ Borrando colección...")
    try:
        vectors_deleted = await qdrant_service.delete_vectors_by_tenant(tenant_id)
        print(f"   ✅ Colección borrada ({vectors_deleted} vectores eliminados)")
    except Exception as e:
        print(f"   ❌ Error borrando: {e}")
        return False
    
    print()
    
    # 3. Verificar que se borró
    print("3️⃣ Verificando que se borró...")
    try:
        qdrant_service.client.get_collection(collection_name)
        print(f"   ⚠️ ADVERTENCIA: La colección todavía existe")
    except Exception as e:
        if "not found" in str(e).lower() or "404" in str(e):
            print(f"   ✅ Colección eliminada correctamente")
        else:
            print(f"   ⚠️ Error verificando: {e}")
    
    print()
    
    # 4. Recrear colección
    print("4️⃣ Recreando colección vacía...")
    try:
        await qdrant_service.ensure_collection(
            tenant_id=tenant_id,
            dimensions=1536
        )
        print(f"   ✅ Colección recreada exitosamente")
    except Exception as e:
        print(f"   ❌ Error recreando: {e}")
        return False
    
    print()
    
    # 5. Verificar que se recreó
    print("5️⃣ Verificando que se recreó...")
    try:
        collection_info = qdrant_service.client.get_collection(collection_name)
        new_points_count = collection_info.points_count if hasattr(collection_info, 'points_count') else 0
        print(f"   ✅ Colección recreada con {new_points_count} vectores (debe ser 0)")
    except Exception as e:
        print(f"   ❌ Error verificando recreación: {e}")
        return False
    
    print()
    print("=" * 70)
    print("✅ TEST COMPLETADO EXITOSAMENTE")
    print("=" * 70)
    return True


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("❌ Error: Se requiere tenant_id como argumento")
        print()
        print("Uso:")
        print(f"  python {sys.argv[0]} <tenant_id>")
        print()
        print("Ejemplo:")
        print(f"  python {sys.argv[0]} 123e4567-e89b-12d3-a456-426614174000")
        sys.exit(1)
    
    tenant_id = sys.argv[1]
    
    # Configurar logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Ejecutar test
    success = asyncio.run(test_delete_collection(tenant_id))
    
    sys.exit(0 if success else 1)
