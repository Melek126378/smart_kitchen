"""add_shopping_items

Revision ID: 7a1c5d20b9e3
Revises: 2eee9220e6a4
Create Date: 2026-12-23 15:35:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '7a1c5d20b9e3'
down_revision: Union[str, Sequence[str], None] = '2eee9220e6a4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('shopping_items',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('household_id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=160), nullable=False),
    sa.Column('quantity', sa.Numeric(precision=12, scale=3), nullable=False),
    sa.Column('unit', sa.String(length=24), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['household_id'], ['households.id'], name=op.f('fk_shopping_items_household_id_households')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_shopping_items'))
    )
    op.create_index(op.f('ix_shopping_items_household_id'), 'shopping_items', ['household_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_shopping_items_household_id'), table_name='shopping_items')
    op.drop_table('shopping_items')
