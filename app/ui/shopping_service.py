from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.ingredients import fold_tr
from app.db.models import CurrentStockProjection, Household, Product, ShoppingItem
from app.db.session import SessionLocal
from app.ui.stock_entry_service import format_quantity


@dataclass(frozen=True)
class ShoppingRow:
    id: int
    name: str
    quantity: Decimal
    unit: str

    @property
    def amount_text(self) -> str:
        return f"{format_quantity(self.quantity)} {self.unit}"


@contextmanager
def _transaction(session: Session | None) -> Iterator[Session]:
    """Dışarıdan oturum verilirse commit çağırana kalır."""
    if session is not None:
        yield session
        return
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _household(db: Session) -> Household:
    household = db.scalar(select(Household).order_by(Household.id.asc()).limit(1))
    if household is None:
        household = Household(id=1, name="Hane 1", servings=2)
        db.add(household)
        db.flush()
    return household


def load_shopping_list(*, session: Session | None = None) -> list[ShoppingRow]:
    with _transaction(session) as db:
        items = db.scalars(
            select(ShoppingItem)
            .where(ShoppingItem.household_id == _household(db).id)
            .order_by(ShoppingItem.id.asc())
        )
        return [
            ShoppingRow(item.id, item.name, Decimal(str(item.quantity)), item.unit)
            for item in items
        ]


def add_shopping_items(
    items: list[tuple[str, Decimal, str]], *, session: Session | None = None
) -> None:
    """Aynı ürün aynı birimle zaten listedeyse miktarını artırır."""
    with _transaction(session) as db:
        household_id = _household(db).id
        existing = {
            (fold_tr(item.name), item.unit): item
            for item in db.scalars(
                select(ShoppingItem).where(ShoppingItem.household_id == household_id)
            )
        }
        for raw_name, quantity, unit in items:
            name = " ".join(raw_name.split())
            if not name:
                raise ValueError("Ürün adı boş olamaz.")
            if quantity <= Decimal("0"):
                raise ValueError("Miktar 0'dan büyük olmalıdır.")
            key = (fold_tr(name), unit)
            if key in existing:
                existing[key].quantity = Decimal(str(existing[key].quantity)) + quantity
                continue
            item = ShoppingItem(
                household_id=household_id, name=name, quantity=quantity, unit=unit
            )
            db.add(item)
            existing[key] = item
        db.flush()


def remove_shopping_item(item_id: int, *, session: Session | None = None) -> None:
    with _transaction(session) as db:
        item = db.get(ShoppingItem, item_id)
        if item is not None:
            db.delete(item)
            db.flush()


def suggest_finished_products(*, session: Session | None = None, limit: int = 6) -> list[str]:
    """Dolapta kalmayan ve listede olmayan ürünler, en son biten önce."""
    with _transaction(session) as db:
        household_id = _household(db).id
        finished = db.execute(
            select(Product.name)
            .join(CurrentStockProjection, CurrentStockProjection.product_id == Product.id)
            .where(CurrentStockProjection.household_id == household_id)
            .group_by(Product.id, Product.name)
            .having(func.max(CurrentStockProjection.quantity) == 0)
            .order_by(func.max(CurrentStockProjection.last_ledger_id).desc())
        ).all()
        listed = {fold_tr(row.name) for row in load_shopping_list(session=db)}
        names = [str(row[0]) for row in finished]
        return [name for name in names if fold_tr(name) not in listed][:limit]


def shopping_text(rows: list[ShoppingRow]) -> str:
    return "\n".join(["Alışveriş listesi"] + [f"- {row.name}: {row.amount_text}" for row in rows])
