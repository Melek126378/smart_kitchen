from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.ui.shopping_service import (
    add_shopping_items,
    load_shopping_list,
    remove_shopping_item,
    shopping_text,
    suggest_finished_products,
)
from app.ui.stock_entry_service import add_stock_entry, remove_stock_entry


def _session() -> Session:
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, class_=Session)()


def test_same_item_and_unit_are_merged() -> None:
    session = _session()
    add_shopping_items([("Patates", Decimal("3"), "adet")], session=session)
    add_shopping_items(
        [("PATATES", Decimal("2"), "adet"), ("Patates", Decimal("1"), "kg")], session=session
    )
    rows = load_shopping_list(session=session)
    assert [(row.name, row.amount_text) for row in rows] == [
        ("Patates", "5 adet"),
        ("Patates", "1 kg"),
    ]
    assert shopping_text(rows).splitlines()[1] == "- Patates: 5 adet"
    remove_shopping_item(rows[0].id, session=session)
    assert len(load_shopping_list(session=session)) == 1


def test_invalid_items_are_rejected() -> None:
    with pytest.raises(ValueError):
        add_shopping_items([("  ", Decimal("1"), "adet")], session=_session())
    with pytest.raises(ValueError):
        add_shopping_items([("Süt", Decimal("0"), "adet")], session=_session())


def test_finished_products_are_suggested_until_listed() -> None:
    session = _session()
    for name in ("Süt", "Pirinç"):
        add_stock_entry(
            product_name=name,
            lot_code="L",
            quantity=Decimal("1"),
            expires_on_iso="2030-01-01",
            session=session,
        )
    remove_stock_entry(product_name="Süt", lot_code="L", quantity=Decimal("1"), session=session)
    assert suggest_finished_products(session=session) == ["Süt"]
    add_shopping_items([("Süt", Decimal("1"), "adet")], session=session)
    assert suggest_finished_products(session=session) == []
