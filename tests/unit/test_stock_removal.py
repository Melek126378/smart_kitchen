from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.models import StockLedger
from app.ledger.service import verify_ledger_chain
from app.ui.dashboard_service import load_dashboard_snapshot
from app.ui.stock_entry_service import (
    add_stock_entry,
    correct_stock_entry,
    format_quantity,
    remove_stock_entry,
    undo_stock_removal,
)


def _session_with_stock(quantity: str = "3", unit: str = "adet") -> Session:
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(
        bind=engine, autoflush=False, expire_on_commit=False, class_=Session
    )()
    _add(session, quantity, unit)
    return session


def _add(session: Session, quantity: str, unit: str) -> None:
    add_stock_entry(
        product_name="Süt",
        lot_code="L-01",
        quantity=Decimal(quantity),
        expires_on_iso="2027-03-24",
        unit=unit,
        session=session,
    )
    session.commit()


def _remove(session: Session, quantity: str) -> None:
    remove_stock_entry(
        product_name="Süt", lot_code="L-01", quantity=Decimal(quantity), session=session
    )
    session.commit()


def test_consume_reduces_stock_and_keeps_unit() -> None:
    session = _session_with_stock()
    _remove(session, "1")

    [row] = load_dashboard_snapshot(session=session).stock_rows
    assert (row.product_name, row.quantity, row.unit) == ("Süt", Decimal("2"), "adet")
    assert row.expires_on is not None and row.expires_on.isoformat() == "2027-03-24"
    session.expire_all()
    assert verify_ledger_chain(session) is True


def test_cannot_remove_more_than_available() -> None:
    session = _session_with_stock()
    with pytest.raises(ValueError, match="Stokta 3 adet var"):
        _remove(session, "5")


def test_finished_item_leaves_list_but_history_stays() -> None:
    session = _session_with_stock()
    _remove(session, "3")
    assert load_dashboard_snapshot(session=session).stock_rows == []
    assert len(list(session.scalars(select(StockLedger)))) == 2


def test_adding_other_unit_to_same_lot_converts_or_fails() -> None:
    session = _session_with_stock("500", "g")
    _add(session, "1", "kg")
    [row] = load_dashboard_snapshot(session=session).stock_rows
    assert (row.quantity, row.unit) == (Decimal("1500"), "g")
    with pytest.raises(ValueError, match="'g' ile kayıtlı"):
        _add(session, "1", "adet")


def test_format_quantity() -> None:
    assert [format_quantity(Decimal(v)) for v in ("1.000", "0.500", "100")] == ["1", "0,5", "100"]


def test_undo_restores_quantity_and_expiry_once() -> None:
    session = _session_with_stock()
    removed = remove_stock_entry(
        product_name="Süt", lot_code="L-01", quantity=Decimal("3"), session=session
    )
    session.commit()
    first = undo_stock_removal(removed, session=session)
    assert undo_stock_removal(removed, session=session) == first
    session.commit()

    [row] = load_dashboard_snapshot(session=session).stock_rows
    assert row.quantity == Decimal("3")
    assert row.expires_on is not None and row.expires_on.isoformat() == "2027-03-24"


def test_correction_can_move_expiry_later() -> None:
    session = _session_with_stock()
    correct_stock_entry(
        product_name="Süt",
        lot_code="L-01",
        quantity=Decimal("2"),
        expires_on_iso="2027-06-01",
        session=session,
    )
    session.commit()

    [row] = load_dashboard_snapshot(session=session).stock_rows
    assert row.quantity == Decimal("2")
    assert row.expires_on is not None and row.expires_on.isoformat() == "2027-06-01"
    session.expire_all()
    assert verify_ledger_chain(session) is True
