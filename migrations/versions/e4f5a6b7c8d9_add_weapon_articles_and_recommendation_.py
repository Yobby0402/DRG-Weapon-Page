"""add weapon articles and recommendation article link

Revision ID: e4f5a6b7c8d9
Revises: c3d4e5f6a7b8
Create Date: 2026-03-13

"""
from alembic import op
import sqlalchemy as sa


revision = "e4f5a6b7c8d9"
down_revision = "c3d4e5f6a7b8"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "weapon_articles",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("weapon_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=128), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("order", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["weapon_id"], ["weapons.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("build_recommendations", schema=None) as batch_op:
        batch_op.add_column(sa.Column("article_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            "fk_build_recommendations_article_id_weapon_articles",
            "weapon_articles",
            ["article_id"],
            ["id"],
        )


def downgrade():
    with op.batch_alter_table("build_recommendations", schema=None) as batch_op:
        batch_op.drop_constraint("fk_build_recommendations_article_id_weapon_articles", type_="foreignkey")
        batch_op.drop_column("article_id")
    op.drop_table("weapon_articles")
