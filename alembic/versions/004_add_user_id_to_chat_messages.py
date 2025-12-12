"""add_user_id_to_chat_messages

Revision ID: 004
Revises: 003
Create Date: 2025-11-21 14:30:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '004'
down_revision = '003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add user_id column to chat_messages table
    op.add_column('chat_messages', sa.Column('user_id', postgresql.UUID(as_uuid=True), nullable=True))
    
    # Create foreign key constraint
    op.create_foreign_key(
        'fk_chat_messages_user_id',
        'chat_messages', 'users',
        ['user_id'], ['id'],
        ondelete='CASCADE'
    )
    
    # Create index for user_id
    op.create_index('idx_chat_messages_user_id', 'chat_messages', ['user_id'])
    
    # Update existing rows: set user_id from chat.user_id
    # This assumes chats already have user_id
    op.execute("""
        UPDATE chat_messages cm
        SET user_id = c.user_id
        FROM chats c
        WHERE cm.chat_id = c.id
        AND cm.user_id IS NULL
    """)
    
    # Make user_id NOT NULL after updating existing rows
    op.alter_column('chat_messages', 'user_id', nullable=False)


def downgrade() -> None:
    op.drop_index('idx_chat_messages_user_id', table_name='chat_messages')
    op.drop_constraint('fk_chat_messages_user_id', 'chat_messages', type_='foreignkey')
    op.drop_column('chat_messages', 'user_id')

