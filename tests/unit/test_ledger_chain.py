from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, delete, update
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.models import CurrentStockProjection, Household, Product, StockLedger
from app.ledger.service import (
    GENESIS_HASH,
    LedgerAppendInput,
    LedgerIntegrityError,
    append_ledger_entry,
    build_idempotency_key,
    compute_entry_hash,
    rebuild_all_projections,
    verify_ledger_chain,
)


def _make_session() -> Session:
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, class_=Session)
    session = factory()
    session.add(Household(id=1, name="Test Hane", servings=2))
    session.add(Product(id=1, sku="SKU-TEST", name="Test Süt", base_unit="ml"))
    session.commit()
    return session


def test_idempotent_append_and_rebuild_projection() -> None:
    session = _make_session()
    occurred = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
    key = build_idempotency_key({"receipt": "R1", "sku": "SKU-TEST", "qty": "1000"})

    payload = LedgerAppendInput(
        household_id=1,
        product_id=1,
        event_type="receipt",
        delta_qty=Decimal("1000.000"),
        unit="ml",
        occurred_at=occurred,
        idempotency_key=key,
        lot_code="L-01",
    )
    first = append_ledger_entry(session, payload)
    second = append_ledger_entry(session, payload)
    session.commit()

    assert first.id == second.id
    assert verify_ledger_chain(session) is True

    session.execute(delete(CurrentStockProjection))
    session.commit()

    rebuilt = rebuild_all_projections(session)
    session.commit()
    assert rebuilt == 1

    proj = session.query(CurrentStockProjection).one()
    assert Decimal(str(proj.quantity)) == Decimal("1000.000")

    # Zincir bütünlüğü için kayıt kontrolü
    assert session.query(StockLedger).count() == 1


def _append_one(session: Session) -> None:
    append_ledger_entry(
        session,
        LedgerAppendInput(
            household_id=1,
            product_id=1,
            event_type="receipt",
            delta_qty=Decimal("1.0"),
            unit="adet",
            occurred_at=datetime(2026, 12, 22, 12, 0, tzinfo=UTC),
            idempotency_key="k-1",
            lot_code="L-01",
        ),
    )
    session.commit()
    session.expire_all()


def test_chain_verifies_after_reload_from_database() -> None:
    session = _make_session()
    _append_one(session)
    assert verify_ledger_chain(session) is True


def test_chain_detects_tampered_quantity() -> None:
    session = _make_session()
    _append_one(session)
    session.execute(update(StockLedger).values(delta_qty=Decimal("5.000")))
    session.commit()
    session.expire_all()
    with pytest.raises(LedgerIntegrityError):
        verify_ledger_chain(session)


def test_chain_accepts_entries_hashed_with_old_quantity_format() -> None:
    session = _make_session()
    occurred = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
    old_hash = compute_entry_hash(
        household_id=1,
        product_id=1,
        lot_code="L-01",
        event_type="receipt",
        delta_qty=Decimal("1.0"),
        unit="adet",
        occurred_at=occurred,
        idempotency_key="k-old",
        prev_hash=GENESIS_HASH,
    )
    session.add(
        StockLedger(
            household_id=1,
            product_id=1,
            lot_code="L-01",
            event_type="receipt",
            delta_qty=Decimal("1.0"),
            unit="adet",
            occurred_at=occurred,
            idempotency_key="k-old",
            prev_hash=GENESIS_HASH,
            entry_hash=old_hash,
        )
    )
    session.commit()
    session.expire_all()
    assert verify_ledger_chain(session) is True
