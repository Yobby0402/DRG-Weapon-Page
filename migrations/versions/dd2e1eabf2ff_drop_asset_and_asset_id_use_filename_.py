"""drop Asset and asset_id use filename only

Revision ID: dd2e1eabf2ff
Revises: 61a8e9f8567a
Create Date: 2026-02-23 23:23:02.659780

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'dd2e1eabf2ff'
down_revision = '61a8e9f8567a'
branch_labels = None
depends_on = None


def upgrade():
    # 先去掉外键和 asset_id 列，再删表
    with op.batch_alter_table('overclocks', schema=None) as batch_op:
        batch_op.alter_column('icon_url',
               existing_type=sa.VARCHAR(length=512),
               type_=sa.String(length=256),
               existing_nullable=True)
        batch_op.drop_constraint('fk_overclocks_asset_id', type_='foreignkey')
        batch_op.drop_column('asset_id')

    with op.batch_alter_table('weapon_tier_options', schema=None) as batch_op:
        batch_op.drop_constraint('fk_weapon_tier_options_asset_id', type_='foreignkey')
        batch_op.drop_column('asset_id')
        batch_op.alter_column('icon_url',
               existing_type=sa.VARCHAR(length=512),
               type_=sa.String(length=256),
               existing_nullable=True)

    with op.batch_alter_table('weapons', schema=None) as batch_op:
        batch_op.alter_column('image_url',
               existing_type=sa.VARCHAR(length=512),
               type_=sa.String(length=256),
               existing_nullable=True)

    op.drop_table('assets')


def downgrade():
    op.create_table('assets',
    sa.Column('id', sa.INTEGER(), nullable=False),
    sa.Column('stored_filename', sa.VARCHAR(length=128), nullable=False),
    sa.Column('original_filename', sa.VARCHAR(length=256), nullable=True),
    sa.Column('file_path', sa.VARCHAR(length=512), nullable=False),
    sa.Column('category', sa.VARCHAR(length=32), nullable=True),
    sa.Column('created_at', sa.DATETIME(), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=True),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('stored_filename')
    )
    with op.batch_alter_table('weapon_tier_options', schema=None) as batch_op:
        batch_op.add_column(sa.Column('asset_id', sa.INTEGER(), nullable=True))
        batch_op.create_foreign_key('fk_weapon_tier_options_asset_id', 'assets', ['asset_id'], ['id'])
        batch_op.alter_column('icon_url', existing_type=sa.String(length=256), type_=sa.VARCHAR(length=512), existing_nullable=True)
    with op.batch_alter_table('overclocks', schema=None) as batch_op:
        batch_op.add_column(sa.Column('asset_id', sa.INTEGER(), nullable=True))
        batch_op.create_foreign_key('fk_overclocks_asset_id', 'assets', ['asset_id'], ['id'])
        batch_op.alter_column('icon_url', existing_type=sa.String(length=256), type_=sa.VARCHAR(length=512), existing_nullable=True)
    with op.batch_alter_table('weapons', schema=None) as batch_op:
        batch_op.alter_column('image_url', existing_type=sa.String(length=256), type_=sa.VARCHAR(length=512), existing_nullable=True)
