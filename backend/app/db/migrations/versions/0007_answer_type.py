"""answer types: what kind of answer each turn got (answer / why / vague / not in the data), a notice and suggestions

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-09 10:00:00
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('analyses', sa.Column('answer_type', sa.String(16), nullable=True))
    op.add_column('analyses', sa.Column('notice', sa.Text(), nullable=True))
    op.add_column('analyses', sa.Column('suggestions', postgresql.JSONB(), nullable=False, server_default='[]'))


def downgrade() -> None:
    op.drop_column('analyses', 'suggestions')
    op.drop_column('analyses', 'notice')
    op.drop_column('analyses', 'answer_type')
