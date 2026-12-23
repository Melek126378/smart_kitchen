from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.recipes.catalog import BUILTIN_RECIPES
from app.recipes.details import RECIPE_DETAILS
from app.ui.cooking_service import (
    convert_need,
    cook_with,
    plan_cooking,
    scaled_amount,
    undo_removals,
)
from app.ui.dashboard_service import StockRow, load_dashboard_snapshot
from app.ui.stock_entry_service import add_stock_entry

TODAY = date(2026, 12, 23)


def _row(name: str, quantity: str, unit: str, expires: date | None = None) -> StockRow:
    return StockRow(1, name, "L", Decimal(quantity), unit, expires)


def test_every_recipe_has_matching_details() -> None:
    assert set(RECIPE_DETAILS) == {recipe.recipe_id for recipe in BUILTIN_RECIPES}
    for recipe in BUILTIN_RECIPES:
        detail = RECIPE_DETAILS[recipe.recipe_id]
        assert set(detail.amounts) == set(recipe.ingredients), recipe.title
        assert len(detail.steps) >= 3


def test_scaling_and_conversion() -> None:
    assert scaled_amount(Decimal("300"), "g", 2) == Decimal("150")
    assert scaled_amount(Decimal("1"), "adet", 1) == Decimal("0.5")
    assert convert_need("rice", Decimal("300"), "g", "kg") == Decimal("0.300")
    assert convert_need("onion", Decimal("1"), "adet", "g") == Decimal("110.000")
    assert convert_need("rice", Decimal("300"), "g", "adet") is None


def test_plan_uses_nearest_lot_first_and_skips_expired() -> None:
    rows = [
        _row("Pirinç", "500", "g", date(2026, 12, 1)),
        _row("Pirinç", "0.1", "kg", date(2027, 1, 1)),
        _row("Pirinç", "800", "g", date(2028, 1, 1)),
    ]
    rice, butter = plan_cooking("R-PILAV", 4, rows, TODAY)
    assert [(use.stock.unit, use.suggested) for use in rice.uses] == [
        ("kg", Decimal("0.1")),
        ("g", Decimal("200.000")),
    ]
    assert (rice.status, butter.status) == ("enough", "missing")
    assert (rice.to_buy, butter.to_buy, butter.unit) == (Decimal("0"), Decimal("40"), "g")


@pytest.mark.parametrize(
    ("quantity", "unit", "status"), [("50", "g", "short"), ("1", "adet", "check")]
)
def test_plan_reports_short_or_unknown_amounts(quantity: str, unit: str, status: str) -> None:
    rice = plan_cooking("R-PILAV", 4, [_row("Pirinç", quantity, unit)], TODAY)[0]
    assert rice.status == status


def test_cooking_is_all_or_nothing_and_undoable() -> None:
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, class_=Session)()
    for name in ("Pirinç", "Tereyağı"):
        add_stock_entry(
            product_name=name,
            lot_code="L",
            quantity=Decimal("500"),
            expires_on_iso="2030-01-01",
            unit="g",
            session=session,
        )
    session.commit()

    def stock() -> dict[str, Decimal]:
        rows = load_dashboard_snapshot(session=session).stock_rows
        return {row.product_name: row.quantity for row in rows}

    rows = load_dashboard_snapshot(session=session).stock_rows
    with pytest.raises(ValueError):
        cook_with([(rows[0], Decimal("100")), (rows[1], Decimal("9999"))], session=session)
    session.rollback()
    assert set(stock().values()) == {Decimal("500")}

    removed = cook_with([(row, Decimal("100")) for row in rows], session=session)
    session.commit()
    assert set(stock().values()) == {Decimal("400")}
    undo_removals(removed, session=session)
    session.commit()
    assert set(stock().values()) == {Decimal("500")}
