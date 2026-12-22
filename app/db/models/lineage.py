from decimal import Decimal

from sqlalchemy import ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class LotLineage(Base, TimestampMixin):
    __tablename__ = "lot_lineages"
    __table_args__ = (
        UniqueConstraint(
            "household_id",
            "parent_lot_code",
            "child_lot_code",
            name="uq_lot_lineage_edge",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(ForeignKey("households.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    parent_lot_code: Mapped[str] = mapped_column(String(64), index=True)
    child_lot_code: Mapped[str] = mapped_column(String(64), index=True)
    ratio: Mapped[Decimal] = mapped_column(Numeric(8, 4), default=Decimal("1.0000"), nullable=False)
    relation_type: Mapped[str] = mapped_column(String(32), default="split", nullable=False)
