"""Script para agregar columna role a la tabla users si no existe."""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import create_engine, text
from backend.src.config import settings

def add_role_column():
    """Agregar columna role si no existe."""
    print("=" * 60)
    print("AGREGAR COLUMNA ROLE")
    print("=" * 60)
    print()
    
    engine = create_engine(settings.database_sync_url)
    
    try:
        with engine.connect() as conn:
            # Verificar si la columna existe
            result = conn.execute(text("""
                SELECT column_name 
                FROM information_schema.columns 
                WHERE table_name = 'users' AND column_name = 'role'
            """))
            exists = result.fetchone()
            
            if exists:
                print("[OK] Columna 'role' ya existe en la tabla 'users'")
            else:
                print("[INFO] Agregando columna 'role' a la tabla 'users'...")
                conn.execute(text("""
                    ALTER TABLE users 
                    ADD COLUMN role VARCHAR(50) DEFAULT 'user'
                """))
                conn.commit()
                print("[OK] Columna 'role' agregada exitosamente")
            
            return True
    except Exception as e:
        print(f"[ERROR] Error: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = add_role_column()
    if success:
        print()
        print("=" * 60)
        print("[OK] PROCESO COMPLETADO")
        print("=" * 60)
    else:
        print()
        print("=" * 60)
        print("[ERROR] ERROR EN EL PROCESO")
        print("=" * 60)
        sys.exit(1)

