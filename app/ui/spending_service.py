"""Alışlara ödenen tutarlar ve aylık mutfak harcaması."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Household, Product, Purchase, StockLedger
from app.db.session import SessionLocal
from app.ui.stock_entry_service import add_stock_entry, format_quantity

MONTHS_SHOWN = 6
_MONTHS = (
    "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
    "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık",
)
_ZERO = Decimal("0")


@dataclass(frozen=True)
class PurchaseRow:
    ledger_id: int
    name: str
    amount_text: str
    day: date
    price: Decimal | None


@dataclass(frozen=True)
class MonthTotal:
    year: int
    month: int
    total: Decimal

    @property
    def name(self) -> str:
        return _MONTHS[self.month - 1]


@dataclass(frozen=True)
class SpendingSummary:
    months: tuple[MonthTotal, ...]  # eskiden yeniye; sonuncusu bu ay
    top_products: tuple[tuple[str, Decimal], ...]
    this_month: tuple[PurchaseRow, ...]
    unpriced: tuple[PurchaseRow, ...]


def format_money(value: Decimal, *, cents: bool = True) -> str:
    """1250.5 -> 1.250,50 TL"""
    text = f"{value:,.2f}" if cents else f"{value:,.0f}"
    return text.translate(str.maketrans(",.", ".,")) + " TL"


def _month_back(today: date, count: int) -> tuple[int, int]:
    index = today.year * 12 + today.month - 1 - count
    return index // 12, index % 12 + 1


def summarize_spending(rows: list[PurchaseRow], today: date) -> SpendingSummary:
    totals: defaultdict[tuple[int, int], Decimal] = defaultdict(lambda: _ZERO)
    products: defaultdict[str, Decimal] = defaultdict(lambda: _ZERO)
    current: list[PurchaseRow] = []
    unpriced: list[PurchaseRow] = []
    for row in rows:
        if row.price is None:
            unpriced.append(row)
            continue
        totals[(row.day.year, row.day.month)] += row.price
        if (row.day.year, row.day.month) == (today.year, today.month):
            products[row.name] += row.price
            current.append(row)
    months = [_month_back(today, count) for count in range(MONTHS_SHOWN - 1, -1, -1)]
    current.sort(key=lambda row: (row.day, row.ledger_id), reverse=True)
    unpriced.sort(key=lambda row: (row.day, row.ledger_id), reverse=True)
    return SpendingSummary(
        months=tuple(MonthTotal(year, month, totals[(year, month)]) for year, month in months),
        top_products=tuple(sorted(products.items(), key=lambda pair: (-pair[1], pair[0]))[:5]),
        this_month=tuple(current),
        unpriced=tuple(unpriced),
    )


def spending_sentence(summary: SpendingSummary) -> str:
    now = summary.months[-1]
    before = summary.months[-2]
    if now.total == _ZERO and before.total == _ZERO:
        return "Ürün eklerken fiyatını yazdıkça aylık harcamanız burada oluşur."
    if before.total == _ZERO:
        return f"{before.name} için kayıtlı harcama yok, karşılaştırma gelecek ay başlar."
    difference = now.total - before.total
    if difference == _ZERO:
        return f"{before.name} ayıyla aynı tutardasınız."
    direction = "fazla" if difference > _ZERO else "az"
    return (
        f"Şu ana kadar {before.name} ayının tamamından "
        f"{format_money(abs(difference))} daha {direction}."
    )


def _save_price(db: Session, entry: StockLedger, price: Decimal, day: date) -> None:
    if price < _ZERO:
        raise ValueError("Fiyat eksi olamaz.")
    amount = price.quantize(Decimal("0.01"))
    record = db.scalar(select(Purchase).where(Purchase.ledger_id == entry.id))
    if amount == _ZERO:
        if record is not None:
            db.delete(record)
    elif record is None:
        db.add(
            Purchase(
                household_id=entry.household_id,
                ledger_id=entry.id,
                price_try=amount,
                purchased_on=day.isoformat(),
            )
        )
    else:
        record.price_try = amount
    db.flush()


def add_purchase(
    *,
    product_name: str,
    lot_code: str,
    quantity: Decimal,
    unit: str,
    expires_on_iso: str,
    price: Decimal | None,
    purchased_on: date,
    session: Session | None = None,
) -> int:
    """Ürünü dolaba ekler ve fiyatı varsa birlikte kaydeder; biri olmazsa ikisi de olmaz."""
    if purchased_on > date.today():
        raise ValueError("Alış tarihi gelecekte olamaz.")
    db = SessionLocal() if session is None else session
    try:
        ledger_id = add_stock_entry(
            product_name=product_name,
            lot_code=lot_code,
            quantity=quantity,
            unit=unit,
            expires_on_iso=expires_on_iso,
            session=db,
        )
        entry = db.get(StockLedger, ledger_id)
        if price is not None and entry is not None:
            _save_price(db, entry, price, purchased_on)
        if session is None:
            db.commit()
        return ledger_id
    except Exception:
        if session is None:
            db.rollback()
        raise
    finally:
        if session is None:
            db.close()


def set_purchase_price(
    ledger_id: int, price: Decimal, day: date, *, session: Session | None = None
) -> None:
    """Sonradan fiyat girer veya düzeltir; 0 girilen fiyat silinir."""
    db = SessionLocal() if session is None else session
    try:
        entry = db.get(StockLedger, ledger_id)
        if entry is None or entry.event_type != "receipt":
            raise ValueError("Alış kaydı bulunamadı.")
        _save_price(db, entry, price, day)
        if session is None:
            db.commit()
    except Exception:
        if session is None:
            db.rollback()
        raise
    finally:
        if session is None:
            db.close()


def _local_day(moment: datetime) -> date:
    aware = moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment
    return aware.astimezone().date()


def load_spending(*, session: Session | None = None) -> SpendingSummary:
    db = SessionLocal() if session is None else session
    try:
        today = date.today()
        household_id = db.scalar(select(Household.id).order_by(Household.id.asc()).limit(1))
        records = db.execute(
            select(StockLedger, Product.name, Purchase.price_try, Purchase.purchased_on)
            .join(Product, Product.id == StockLedger.product_id)
            .outerjoin(Purchase, Purchase.ledger_id == StockLedger.id)
            .where(
                StockLedger.household_id == household_id,
                StockLedger.event_type == "receipt",
            )
        ).all()
        rows = [
            PurchaseRow(
                ledger_id=entry.id,
                name=str(name),
                amount_text=f"{format_quantity(Decimal(str(entry.delta_qty)))} {entry.unit}",
                day=date.fromisoformat(day) if day else _local_day(entry.occurred_at),
                price=Decimal(str(price)) if price is not None else None,
            )
            for entry, name, price, day in records
        ]
        return summarize_spending(rows, today)
    finally:
        if session is None:
            db.close()
