from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, ROUND_UP, Decimal

from sqlalchemy.orm import Session

from app.core.ingredients import tokens_for_product
from app.core.unit_converter import UnitConversionError, convert_quantity
from app.db.session import SessionLocal
from app.recipes.details import BASE_SERVINGS
from app.recipes.ideas import recipe_detail
from app.ui.dashboard_service import StockRow
from app.ui.stock_entry_service import format_quantity, remove_stock_entry, undo_stock_removal

# Yaklaşık ağırlıklar; düşülecek miktarı kullanıcı onaylar.
_PIECE_GRAMS: dict[tuple[str, str], Decimal] = {
    ("onion", "adet"): Decimal("110"),
    ("tomato", "adet"): Decimal("120"),
    ("pepper", "adet"): Decimal("40"),
    ("potato", "adet"): Decimal("170"),
    ("lemon", "adet"): Decimal("100"),
    ("cucumber", "adet"): Decimal("130"),
    ("eggs", "adet"): Decimal("55"),
    ("garlic", "diş"): Decimal("5"),
    ("bread", "dilim"): Decimal("30"),
    ("parsley", "demet"): Decimal("50"),
}
_DENSITY: dict[str, Decimal] = {"milk": Decimal("1.03"), "yogurt": Decimal("1.03")}
_ZERO = Decimal("0")


@dataclass(frozen=True)
class StockUse:
    stock: StockRow
    suggested: Decimal
    exact: bool


@dataclass(frozen=True)
class IngredientPlan:
    token: str
    need_text: str
    status: str  # enough, short, missing, check
    uses: tuple[StockUse, ...]
    to_buy: Decimal = _ZERO
    unit: str = "adet"


def scaled_amount(quantity: Decimal, unit: str, servings: int) -> Decimal:
    value = quantity * servings / BASE_SERVINGS
    if unit in ("g", "ml"):
        return (value / 5).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * 5
    return (value * 2).quantize(Decimal("1"), rounding=ROUND_UP) / 2


def convert_need(token: str, quantity: Decimal, unit: str, target: str) -> Decimal | None:
    """Tarif miktarını stok birimine çevirir; güvenle çevrilemiyorsa None."""
    if unit == target:
        return quantity
    grams_per_piece = _PIECE_GRAMS.get((token, unit))
    if grams_per_piece is not None:
        quantity, unit = quantity * grams_per_piece, "g"
    to_piece = _PIECE_GRAMS.get((token, target))
    if to_piece is not None and unit == "g":
        return (quantity / to_piece).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    try:
        return convert_quantity(quantity, unit, target, density_g_per_ml=_DENSITY.get(token))
    except UnitConversionError:
        return None


def plan_cooking(
    recipe_id: str, servings: int, rows: list[StockRow], today: date
) -> list[IngredientPlan]:
    """Her malzeme için, tarihi en yakın partiden başlayarak ne kadar düşüleceğini önerir."""
    plans: list[IngredientPlan] = []
    for token, (base, unit) in recipe_detail(recipe_id).amounts.items():
        need = scaled_amount(base, unit, servings)
        need_text = f"{format_quantity(need)} {unit}"
        usable = [
            row
            for row in rows
            if token in tokens_for_product(row.product_name)
            and (row.expires_on is None or row.expires_on >= today)
            and not row.allergens
        ]
        uses: list[StockUse] = []
        covered = _ZERO  # ihtiyacın karşılanan oranı
        for row in usable:
            wanted = convert_need(token, need, unit, row.unit)
            if wanted is None:
                uses.append(StockUse(row, _ZERO, exact=False))
                continue
            if covered >= 1 or wanted <= _ZERO:
                continue
            take = min(row.quantity, (wanted * (1 - covered)).quantize(Decimal("0.001")))
            if take > _ZERO:
                uses.append(StockUse(row, take, exact=True))
                covered += take / wanted
        if not usable:
            status = "missing"
        elif covered >= Decimal("0.999"):
            status = "enough"
            uses = [use for use in uses if use.exact]
        elif any(not use.exact for use in uses):
            status = "check"
        else:
            status = "short"
        missing = _ZERO
        if status in ("missing", "short"):
            step = Decimal("5") if unit in ("g", "ml") else Decimal("1")
            portions = (need * (1 - covered) / step).quantize(Decimal("1"), rounding=ROUND_UP)
            missing = portions * step
        plans.append(IngredientPlan(token, need_text, status, tuple(uses), missing, unit))
    return plans


def cook_with(
    amounts: list[tuple[StockRow, Decimal]], *, session: Session | None = None
) -> tuple[int, ...]:
    """Onaylanan miktarları birlikte düşer; biri bile olmazsa hiçbiri düşülmez."""
    db = SessionLocal() if session is None else session
    try:
        ids = tuple(
            remove_stock_entry(
                product_name=row.product_name,
                lot_code=row.lot_code,
                quantity=quantity,
                session=db,
            )
            for row, quantity in amounts
            if quantity > _ZERO
        )
        if session is None:
            db.commit()
        return ids
    except Exception:
        if session is None:
            db.rollback()
        raise
    finally:
        if session is None:
            db.close()


def undo_removals(ledger_ids: tuple[int, ...], *, session: Session | None = None) -> None:
    db = SessionLocal() if session is None else session
    try:
        for ledger_id in ledger_ids:
            undo_stock_removal(ledger_id, session=db)
        if session is None:
            db.commit()
    except Exception:
        if session is None:
            db.rollback()
        raise
    finally:
        if session is None:
            db.close()
