"""add_purchases

Revision ID: e8b2d47f1a60
Revises: c3f0e8a4d215
Create Date: 2026-12-23 16:40:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'e8b2d47f1a60'
down_revision: Union[str, Sequence[str], None] = 'c3f0e8a4d215'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('purchases',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('household_id', sa.Integer(), nullable=False),
    sa.Column('ledger_id', sa.Integer(), nullable=False),
    sa.Column('price_try', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('purchased_on', sa.String(length=10), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['household_id'], ['households.id'], name=op.f('fk_purchases_household_id_households')),
    sa.ForeignKeyConstraint(['ledger_id'], ['stock_ledger.id'], name=op.f('fk_purchases_ledger_id_stock_ledger')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_purchases')),
    sa.UniqueConstraint('ledger_id', name=op.f('uq_purchases_ledger_id'))
    )
    op.create_index(op.f('ix_purchases_household_id'), 'purchases', ['household_id'], unique=False)
    op.create_index(op.f('ix_purchases_purchased_on'), 'purchases', ['purchased_on'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_purchases_purchased_on'), table_name='purchases')
    op.drop_index(op.f('ix_purchases_household_id'), table_name='purchases')
    op.drop_table('purchases')
