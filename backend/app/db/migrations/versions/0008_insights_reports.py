"""computed insights per answer; deep analysis: mode, sections (one per angle) and the report

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-10 10:00:00
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('analyses', sa.Column('insights', postgresql.JSONB(), nullable=False, server_default='[]'))
    op.add_column('analyses', sa.Column('mode', sa.String(16), nullable=False, server_default='question'))
    op.add_column('analyses', sa.Column('sections', postgresql.JSONB(), nullable=False, server_default='[]'))
    op.add_column('analyses', sa.Column('report', postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column('analyses', 'report')
    op.drop_column('analyses', 'sections')
    op.drop_column('analyses', 'mode')
    op.drop_column('analyses', 'insights')
