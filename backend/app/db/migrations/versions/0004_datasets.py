"""multiple datasets: conversations and analyses belong to one dataset (= PostgreSQL schema)

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-29 18:00:00
"""
from alembic import op
import sqlalchemy as sa

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('conversations', sa.Column('dataset', sa.String(63), nullable=False, server_default='retail'))
    op.add_column('analyses', sa.Column('dataset', sa.String(63), nullable=False, server_default='retail'))
    op.create_index('ix_analyses_dataset', 'analyses', ['dataset'])


def downgrade() -> None:
    op.drop_index('ix_analyses_dataset', 'analyses')
    op.drop_column('analyses', 'dataset')
    op.drop_column('conversations', 'dataset')
