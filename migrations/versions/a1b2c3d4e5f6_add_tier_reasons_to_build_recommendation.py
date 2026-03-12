"""add tier_reasons to build_recommendation

Revision ID: a1b2c3d4e5f6
Revises: 68d7af1b386b
Create Date: 2026-02-23

"""
from alembic import op
import sqlalchemy as sa


revision = 'a1b2c3d4e5f6'
down_revision = '68d7af1b386b'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('build_recommendations', schema=None) as batch_op:
        batch_op.add_column(sa.Column('tier_reasons', sa.JSON(), nullable=True))


def downgrade():
    with op.batch_alter_table('build_recommendations', schema=None) as batch_op:
        batch_op.drop_column('tier_reasons')
