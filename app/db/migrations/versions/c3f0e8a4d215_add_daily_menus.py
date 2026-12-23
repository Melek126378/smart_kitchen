"""add_daily_menus

Revision ID: c3f0e8a4d215
Revises: 7a1c5d20b9e3
Create Date: 2026-12-23 16:25:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c3f0e8a4d215'
down_revision: Union[str, Sequence[str], None] = '7a1c5d20b9e3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('daily_menus',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('household_id', sa.Integer(), nullable=False),
    sa.Column('day', sa.String(length=10), nullable=False),
    sa.Column('meals', sa.JSON(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['household_id'], ['households.id'], name=op.f('fk_daily_menus_household_id_households')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_daily_menus')),
    sa.UniqueConstraint('household_id', 'day', name='uq_daily_menu_day')
    )
    op.create_index(op.f('ix_daily_menus_household_id'), 'daily_menus', ['household_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_daily_menus_household_id'), table_name='daily_menus')
    op.drop_table('daily_menus')
