"""admin-uploaded datasets

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-30 10:00:00
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    jsonb = postgresql.JSONB()
    op.create_table(
        'user_datasets',
        sa.Column('id', sa.String(40), primary_key=True),
        sa.Column('title', sa.String(120), nullable=False),
        sa.Column('description', sa.Text(), nullable=False, server_default=''),
        sa.Column('notes', sa.Text(), nullable=False, server_default=''),
        sa.Column('examples', jsonb, nullable=False, server_default='[]'),
        sa.Column('source_kind', sa.String(32), nullable=False, server_default=''),
        sa.Column('files', jsonb, nullable=False, server_default='[]'),
        sa.Column('status', sa.String(16), nullable=False, server_default='importing'),
        sa.Column('progress', sa.Text()),
        sa.Column('error', sa.Text()),
        sa.Column('summary', jsonb),
        sa.Column('created_by', sa.String(64)),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))


def downgrade() -> None:
    op.drop_table('user_datasets')
