from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Household, Product, StockLedger
from app.db.session import SessionLocal

SUMMARY_DAYS = 30


@dataclass(frozen=True)
class UsageSummary:
    used_count: int
    spoiled_count: int
    most_spoiled: tuple[tuple[str, int], ...]


def summarize_usage(movements: list[tuple[int, str, str]], undone: set[int]) -> UsageSummary:
    """(kayıt no, işlem türü, ürün adı) listesinden özet çıkarır; geri alınanlar sayılmaz."""
    kept = [(kind, name) for entry_id, kind, name in movements if entry_id not in undone]
    spoiled = Counter(name for kind, name in kept if kind == "spoilage")
    ranked = sorted(spoiled.items(), key=lambda pair: (-pair[1], pair[0]))
    return UsageSummary(
        used_count=sum(1 for kind, _name in kept if kind == "consume"),
        spoiled_count=sum(spoiled.values()),
        most_spoiled=tuple(ranked[:5]),
    )


def load_usage_summary(*, session: Session | None = None) -> UsageSummary:
    db = SessionLocal() if session is None else session
    try:
        household_id = db.scalar(select(Household.id).order_by(Household.id.asc()).limit(1))
        since = datetime.now(UTC) - timedelta(days=SUMMARY_DAYS)
        rows = db.execute(
            select(StockLedger.id, StockLedger.event_type, Product.name)
            .join(Product, Product.id == StockLedger.product_id)
            .where(
                StockLedger.household_id == household_id,
                StockLedger.event_type.in_(("consume", "spoilage")),
                StockLedger.note == "ui_stock_remove",
                StockLedger.occurred_at >= since,
            )
        ).all()
        undo_keys = db.scalars(
            select(StockLedger.idempotency_key).where(
                StockLedger.idempotency_key.like("undo-%")
            )
        )
        undone = {int(key.removeprefix("undo-")) for key in undo_keys}
        return summarize_usage([(row[0], row[1], row[2]) for row in rows], undone)
    finally:
        if session is None:
            db.close()
