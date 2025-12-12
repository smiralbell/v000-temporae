"""
Script para limpiar TODOS los documentos del sistema.
Borra:
- Documentos de la base de datos (documents, chunks, document_acl, signals)
- Archivos del storage/
- Vectores de Qdrant

Mantiene:
- Usuarios
- Tenants
- Conectores
"""
import sys
import os
import asyncio
import shutil
from pathlib import Path

# Configurar codificación UTF-8 para Windows
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

# Agregar el directorio raíz al path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete, text
from sqlalchemy.orm import selectinload

from backend.src.database.connection import AsyncSessionLocal
from backend.src.database.models import Document, Chunk, DocumentACL, Signal
from backend.src.vector.qdrant_service import QdrantVectorService
from backend.src.config import settings

async def clean_database(db: AsyncSession):
    """Limpiar todos los documentos de la base de datos."""
    print("=" * 70)
    print("LIMPIANDO BASE DE DATOS")
    print("=" * 70)
    print()
    
    # Contar documentos antes
    result = await db.execute(select(Document))
    doc_count = len(result.scalars().all())
    
    result = await db.execute(select(Chunk))
    chunk_count = len(result.scalars().all())
    
    result = await db.execute(select(DocumentACL))
    acl_count = len(result.scalars().all())
    
    result = await db.execute(select(Signal))
    signal_count = len(result.scalars().all())
    
    print(f"Documentos encontrados: {doc_count}")
    print(f"Chunks encontrados: {chunk_count}")
    print(f"ACLs encontrados: {acl_count}")
    print(f"Señales encontradas: {signal_count}")
    print()
    
    if doc_count == 0:
        print("[INFO] No hay documentos para borrar en la base de datos")
        return
    
    # Confirmar
    print("[ADVERTENCIA] Esto borrara TODOS los documentos, chunks, ACLs y senales")
    print("   Presiona Ctrl+C para cancelar, o espera 3 segundos para continuar...")
    print()
    
    try:
        await asyncio.sleep(3)
    except asyncio.CancelledError:
        print("\n[INFO] Operación cancelada por el usuario")
        return
    
    # Borrar en orden (respetando foreign keys)
    print("Borrando señales...")
    await db.execute(delete(Signal))
    
    print("Borrando ACLs...")
    await db.execute(delete(DocumentACL))
    
    print("Borrando chunks...")
    await db.execute(delete(Chunk))
    
    print("Borrando documentos...")
    await db.execute(delete(Document))
    
    await db.commit()
    
    print()
    print(f"[OK] Base de datos limpiada:")
    print(f"  - {doc_count} documentos borrados")
    print(f"  - {chunk_count} chunks borrados")
    print(f"  - {acl_count} ACLs borrados")
    print(f"  - {signal_count} señales borradas")
    print()

async def clean_storage():
    """Limpiar archivos del storage."""
    print("=" * 70)
    print("LIMPIANDO STORAGE")
    print("=" * 70)
    print()
    
    storage_path = Path(settings.storage_path)
    
    if not storage_path.exists():
        print(f"[INFO] Directorio storage no existe: {storage_path}")
        return
    
    # Contar archivos
    total_files = 0
    total_size = 0
    
    for root, dirs, files in os.walk(storage_path):
        for file in files:
            file_path = Path(root) / file
            total_files += 1
            try:
                total_size += file_path.stat().st_size
            except:
                pass
    
    print(f"Archivos encontrados: {total_files}")
    print(f"Tamaño total: {total_size / (1024*1024):.2f} MB")
    print()
    
    if total_files == 0:
        print("[INFO] No hay archivos para borrar en storage")
        return
    
    # Borrar todos los archivos y directorios dentro de storage
    # pero mantener el directorio storage mismo
    print("Borrando archivos del storage...")
    
    for item in storage_path.iterdir():
        if item.is_dir():
            shutil.rmtree(item)
            print(f"  [OK] Directorio borrado: {item.name}")
        elif item.is_file():
            item.unlink()
            print(f"  [OK] Archivo borrado: {item.name}")
    
    print()
    print(f"[OK] Storage limpiado: {total_files} archivos borrados")
    print()

async def clean_qdrant():
    """Limpiar vectores de Qdrant."""
    print("=" * 70)
    print("LIMPIANDO QDRANT")
    print("=" * 70)
    print()
    
    try:
        qdrant_service = QdrantVectorService()
        
        if not qdrant_service.client:
            print("[ERROR] Qdrant no disponible")
            return
        
        # Obtener todas las colecciones (síncrono)
        collections = qdrant_service.client.get_collections()
        
        if not collections.collections:
            print("[INFO] No hay colecciones en Qdrant")
            return
        
        print(f"Colecciones encontradas: {len(collections.collections)}")
        
        # Intentar obtener info de puntos (puede fallar por versiones de Qdrant)
        total_points = 0
        for collection in collections.collections:
            try:
                info = qdrant_service.client.get_collection(collection.name)
                points_count = info.points_count if hasattr(info, 'points_count') else 0
                total_points += points_count
                print(f"  - {collection.name}: {points_count} puntos")
            except Exception:
                # Si falla obtener info, igual intentamos borrar
                print(f"  - {collection.name}: (info no disponible)")
        
        print()
        
        # Borrar todas las colecciones (síncrono)
        print("Borrando colecciones de Qdrant...")
        
        deleted_count = 0
        for collection in collections.collections:
            try:
                qdrant_service.client.delete_collection(collection.name)
                print(f"  [OK] Coleccion borrada: {collection.name}")
                deleted_count += 1
            except Exception as e:
                print(f"  [ERROR] Error borrando {collection.name}: {e}")
        
        print()
        print(f"[OK] Qdrant limpiado: {deleted_count} colecciones borradas")
        if total_points > 0:
            print(f"  (Aproximadamente {total_points} puntos borrados)")
        print()
        
    except Exception as e:
        print(f"[ERROR] Error limpiando Qdrant: {e}")
        print("  Continuando con la limpieza...")
        print()

async def main():
    """Función principal."""
    print()
    print("=" * 70)
    print("LIMPIEZA COMPLETA DE DOCUMENTOS")
    print("=" * 70)
    print()
    print("Este script borrará:")
    print("  - Todos los documentos de la base de datos")
    print("  - Todos los chunks")
    print("  - Todos los ACLs")
    print("  - Todas las señales")
    print("  - Todos los archivos del storage/")
    print("  - Todos los vectores de Qdrant")
    print()
    print("NO se borrarán:")
    print("  - Usuarios")
    print("  - Tenants")
    print("  - Conectores")
    print()
    print("=" * 70)
    print()
    
    async with AsyncSessionLocal() as db:
        # 1. Limpiar base de datos
        await clean_database(db)
        
        # 2. Limpiar storage
        await clean_storage()
        
        # 3. Limpiar Qdrant
        await clean_qdrant()
    
    print()
    print("=" * 70)
    print("[OK] LIMPIEZA COMPLETADA")
    print("=" * 70)
    print()
    print("El sistema está listo para nuevas pruebas.")
    print("Puedes subir documentos nuevos sin duplicados.")
    print()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\n[INFO] Operación cancelada por el usuario")
        sys.exit(0)
    except Exception as e:
        print(f"\n[ERROR] Error durante la limpieza: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

