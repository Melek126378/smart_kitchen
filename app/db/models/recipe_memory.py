from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class FlavorProfile(Base, TimestampMixin):
    __tablename__ = "flavor_profiles"
    __table_args__ = (
        UniqueConstraint("household_id", name="uq_flavor_profile_household"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(ForeignKey("households.id"), index=True)
    preferred_tags: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    disliked_tags: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    max_prep_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)


class RecipeHistory(Base, TimestampMixin):
    __tablename__ = "recipe_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(ForeignKey("households.id"), index=True)
    recipe_id: Mapped[str] = mapped_column(String(64), index=True)
    cuisine: Mapped[str] = mapped_column(String(40), index=True)
    technique: Mapped[str] = mapped_column(String(40), index=True)
    cooked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    rating: Mapped[int | None] = mapped_column(Integer, nullable=True)