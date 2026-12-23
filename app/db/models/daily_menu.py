from sqlalchemy import JSON, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class DailyMenu(Base, TimestampMixin):
    __tablename__ = "daily_menus"
    __table_args__ = (UniqueConstraint("household_id", "day", name="uq_daily_menu_day"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(ForeignKey("households.id"), index=True)
    day: Mapped[str] = mapped_column(String(10), nullable=False)
    meals: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
