"""agentic investigation, chat conversations, admin login

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-28 10:00:00
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'users',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('username', sa.String(64), nullable=False, unique=True),
        sa.Column('password_hash', sa.String(255), nullable=False),
        sa.Column('role', sa.String(16), nullable=False),
        sa.Column('failed_logins', sa.Integer(), nullable=False),
        sa.Column('locked_until', sa.DateTime(timezone=True)),
        sa.Column('last_login_at', sa.DateTime(timezone=True)),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_table(
        'auth_sessions',
        sa.Column('token_hash', sa.String(64), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('csrf_token', sa.String(64), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_index('ix_auth_sessions_user_id', 'auth_sessions', ['user_id'])
    op.create_index('ix_auth_sessions_expires_at', 'auth_sessions', ['expires_at'])
    op.create_table(
        'conversations',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE')),
        sa.Column('title', sa.String(120), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_index('ix_conversations_user_id', 'conversations', ['user_id'])
    op.create_index('ix_conversations_updated_at', 'conversations', ['updated_at'])
    jsonb = postgresql.JSONB()
    op.add_column('analyses', sa.Column('conversation_id', sa.String(36), sa.ForeignKey('conversations.id', ondelete='CASCADE')))
    op.create_index('ix_analyses_conversation_id', 'analyses', ['conversation_id'])
    op.add_column('analyses', sa.Column('turn', sa.Integer(), nullable=False, server_default='0'))
    op.add_column('analyses', sa.Column('kind', sa.String(16), nullable=False, server_default='question'))
    op.add_column('analyses', sa.Column('standalone_question', sa.Text()))
    op.add_column('analyses', sa.Column('steps', jsonb, nullable=False, server_default='[]'))
    op.add_column('analyses', sa.Column('checks', jsonb, nullable=False, server_default='[]'))
    op.add_column('analyses', sa.Column('investigation', jsonb))


def downgrade() -> None:
    for c in ('investigation', 'checks', 'steps', 'standalone_question', 'kind', 'turn'):
        op.drop_column('analyses', c)
    op.drop_index('ix_analyses_conversation_id', 'analyses')
    op.drop_column('analyses', 'conversation_id')
    op.drop_table('conversations')
    op.drop_table('auth_sessions')
    op.drop_table('users')
