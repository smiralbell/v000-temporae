"""Script para crear usuario administrador por defecto."""
import sys
import os
import asyncio

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from sqlalchemy.ext.asyncio import AsyncSession
from backend.src.database.connection import AsyncSessionLocal
from backend.src.database.models import User
from backend.src.auth.password import get_password_hash

async def create_admin():
    """Crear usuario administrador."""
    print("=" * 60)
    print("CREAR USUARIO ADMINISTRADOR")
    print("=" * 60)
    print()
    
    email = input("Email del administrador (default: admin@pipeshub.com): ").strip() or "admin@pipeshub.com"
    password = input("Contraseña (default: admin123): ").strip() or "admin123"
    
    async with AsyncSessionLocal() as db:
        from sqlalchemy import select
        result = await db.execute(select(User).where(User.email == email))
        existing = result.scalar_one_or_none()
        
        if existing:
            print(f"[WARNING] Usuario {email} ya existe")
            update = input("¿Actualizar contraseña? (s/n): ").strip().lower()
            if update == 's':
                existing.hashed_password = get_password_hash(password)
                await db.commit()
                print(f"[OK] Contraseña actualizada para {email}")
        else:
            admin = User(
                email=email,
                hashed_password=get_password_hash(password),
                full_name="Administrator",
                is_active=True,
                role="admin"
            )
            db.add(admin)
            await db.commit()
            print(f"[OK] Usuario administrador creado: {email}")
    
    print()
    print("=" * 60)
    print("[OK] PROCESO COMPLETADO")
    print("=" * 60)

if __name__ == "__main__":
    asyncio.run(create_admin())
