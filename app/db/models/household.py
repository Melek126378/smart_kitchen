from sqlalchemy import JSON, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class Household(Base, TimestampMixin):
    __tablename__ = "households"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    servings: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    diet_tags: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    equipment: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    allergens: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    medications: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
