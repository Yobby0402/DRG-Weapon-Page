"""overclock type, drop name_en from weapon and overclock

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-02-23

"""
from alembic import op
import sqlalchemy as sa


revision = 'b2c3d4e5f6a7'
down_revision = 'a1b2c3d4e5f6'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('overclocks', schema=None) as batch_op:
        batch_op.add_column(sa.Column('overclock_type', sa.String(32), nullable=True))
        batch_op.drop_column('name_en')
    with op.batch_alter_table('weapons', schema=None) as batch_op:
        batch_op.drop_column('name_en')


def downgrade():
    with op.batch_alter_table('weapons', schema=None) as batch_op:
        batch_op.add_column(sa.Column('name_en', sa.String(64), nullable=True))
    with op.batch_alter_table('overclocks', schema=None) as batch_op:
        batch_op.add_column(sa.Column('name_en', sa.String(64), nullable=True))
        batch_op.drop_column('overclock_type')
