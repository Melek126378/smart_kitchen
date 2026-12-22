from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import create_engine, delete
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.models import CurrentStockProjection, Household, Product, StockLedger
from app.ledger.service import (
    LedgerAppendInput,
    append_ledger_entry,
    build_idempotency_key,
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
