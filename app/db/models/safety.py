from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class AllergenCatalog(Base, TimestampMixin):
    __tablename__ = "allergen_catalog"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name_tr: Mapped[str] = mapped_column(String(120))
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("allergen_catalog.id"), nullable=True)
    source: Mapped[str] = mapped_column(String(120), nullable=False)
    source_version: Mapped[str] = mapped_column(String(40), nullable=False)
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    confidence: Mapped[Decimal] = mapped_column(
        Numeric(3, 2), default=Decimal("1.00"), nullable=False
    )


class DrugFoodRule(Base, TimestampMixin):
    __tablename__ = "drug_food_rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    drug_class: Mapped[str] = mapped_column(String(80), index=True)
    food: Mapped[str] = mapped_column(String(80), index=True)
    mechanism: Mapped[str | None] = mapped_column(String(80), nullable=True)
    severity: Mapped[str] = mapped_column(
        Enum("contraindicated", "avoid", "monitor", "timing", name="severity_enum"),
        nullable=False,
    )
    timing_window_hours: Mapped[int | None] = mapped_column(nullable=True)
    dose_dependent: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    source: Mapped[str] = mapped_column(String(120), nullable=False)
    source_version: Mapped[str] = mapped_column(String(40), nullable=False)
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    confidence: Mapped[Decimal] = mapped_column(
        Numeric(3, 2), default=Decimal("1.00"), nullable=False
    )
