"""add user role

Revision ID: 002_add_user_role
Revises: 5c6e4f043f9d
Create Date: 2025-01-27 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '002_add_user_role'
down_revision = '5c6e4f043f9d'  # Última migración existente
branch_labels = None
depends_on = None


def upgrade():
    # Agregar columna role a la tabla users
    op.add_column('users', sa.Column('role', sa.String(50), server_default='user', nullable=False))
    
    # Si existe un usuario admin@temporae.com, asegurar que tenga rol admin
    op.execute("""
        UPDATE users 
        SET role = 'admin' 
        WHERE email = 'admin@temporae.com'
    """)


def downgrade():
    # Eliminar columna role
    op.drop_column('users', 'role')

