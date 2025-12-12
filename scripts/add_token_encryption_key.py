"""Script para agregar TOKEN_ENCRYPTION_KEY a .env."""
import os
from pathlib import Path
from cryptography.fernet import Fernet

# Configure stdout encoding for Windows
if os.name == 'nt':
    import sys
    sys.stdout.reconfigure(encoding='utf-8')

def add_token_encryption_key():
    """Agregar TOKEN_ENCRYPTION_KEY a .env si no existe."""
    project_root = Path(__file__).parent.parent
    env_file = project_root / '.env'
    
    # Generar clave
    key = Fernet.generate_key().decode()
    
    print(f"Clave generada: {key}")
    print()
    
    # Leer .env actual
    env_content = ""
    if env_file.exists():
        with open(env_file, 'r', encoding='utf-8') as f:
            env_content = f.read()
    
    # Verificar si ya existe
    if 'TOKEN_ENCRYPTION_KEY' in env_content:
        print("⚠️  TOKEN_ENCRYPTION_KEY ya existe en .env")
        print("   Si quieres regenerarla, elimínala manualmente primero.")
        return
    
    # Agregar al final del archivo
    if env_content and not env_content.endswith('\n'):
        env_content += '\n'
    
    env_content += f"\n# Token Encryption Key (para encriptar tokens OAuth)\n"
    env_content += f"TOKEN_ENCRYPTION_KEY={key}\n"
    
    # Escribir .env
    with open(env_file, 'w', encoding='utf-8') as f:
        f.write(env_content)
    
    print("✅ TOKEN_ENCRYPTION_KEY agregada a .env")
    print()
    print("⚠️  IMPORTANTE:")
    print("   1. Los tokens existentes fueron encriptados con otra clave")
    print("   2. Debes limpiar los tokens OAuth y reconectar Notion")
    print("   3. Limpia los tokens OAuth desde el frontend o la base de datos")
    print("   4. Luego reconecta Notion desde el frontend")

if __name__ == "__main__":
    add_token_encryption_key()

