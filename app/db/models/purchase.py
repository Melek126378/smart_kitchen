from decimal import Decimal

from sqlalchemy import ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class Purchase(Base, TimestampMixin):
    """Bir stok girişine ödenen toplam tutar. Stok defterinden ayrı tutulur, düzeltilebilir."""

    __tablename__ = "purchases"

    id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(ForeignKey("households.id"), index=True)
    ledger_id: Mapped[int] = mapped_column(ForeignKey("stock_ledger.id"), unique=True)
    price_try: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    purchased_on: Mapped[str] = mapped_column(String(10), index=True, nullable=False)
