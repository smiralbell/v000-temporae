"""Script completo para configurar la base de datos y crear el administrador."""
import sys
import os
import asyncio

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from sqlalchemy.ext.asyncio import AsyncSession
from backend.src.database.connection import AsyncSessionLocal
from backend.src.database.models import User
from backend.src.auth.password import get_password_hash
from backend.src.config import settings

async def setup_completo():
    """Configurar base de datos y crear admin."""
    print("=" * 60)
    print("SETUP COMPLETO")
    print("=" * 60)
    print()
    
    async with AsyncSessionLocal() as db:
        # Verificar si ya existe admin
        from sqlalchemy import select
        result = await db.execute(select(User).where(User.email == "admin@pipeshub.com"))
        admin = result.scalar_one_or_none()
        
        if admin:
            print("[OK] Admin ya existe")
        else:
            # Crear admin
            admin = User(
                email="admin@pipeshub.com",
                hashed_password=get_password_hash("admin123"),
                full_name="Administrator",
                is_active=True,
                role="admin"
            )
            db.add(admin)
            await db.commit()
            print("[OK] Admin creado: admin@pipeshub.com / admin123")
    
    print()
    print("=" * 60)
    print("[OK] SETUP COMPLETADO")
    print("=" * 60)

if __name__ == "__main__":
    asyncio.run(setup_completo())

