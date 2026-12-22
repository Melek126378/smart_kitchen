from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.models import CurrentStockProjection, Household, Product, ProductVariant, StockLedger
from app.simulation.engine import detect_shrinkflation, simulate_power_outage


def _session() -> Session:
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine, class_=Session)()
    now = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)

    session.add(Household(id=1, name="Test Hane", servings=2))
    session.add(Product(id=1, sku="SKU-YOĞURT", name="Yoğurt", base_unit="g"))
    session.add(
        StockLedger(
            id=1,
            household_id=1,
            product_id=1,
            lot_code="L1",
            event_type="receipt",
            delta_qty=Decimal("1000.000"),
            unit="g",
            occurred_at=now - timedelta(days=2),
            expires_at=now + timedelta(hours=4),
            idempotency_key="k1",
            prev_hash="0" * 64,
            entry_hash="a" * 64,
        )
    )
    session.add(
        CurrentStockProjection(
            household_id=1,
            product_id=1,
            lot_code="L1",
            quantity=Decimal("1000.000"),
            unit="g",
            nearest_expiry=now + timedelta(hours=4),
            last_ledger_id=1,
        )
    )
    session.add_all(
        [
            ProductVariant(
                product_id=1,
                label="1000g Kova",
                net_weight_g=Decimal("1000.00"),
                price_try=Decimal("50.00"),
                valid_from=now - timedelta(days=30),
                source="SEED",
                source_version="1.0",
                effective_from=now - timedelta(days=30),
                confidence=Decimal("1.00"),
            ),
            ProductVariant(
                product_id=1,
                label="850g Kova",
                net_weight_g=Decimal("850.00"),
                price_try=Decimal("52.00"),
                valid_from=now,
                source="SEED",
                source_version="1.0",
                effective_from=now,
                confidence=Decimal("1.00"),
            ),
        ]
    )
    session.commit()
    return session


def test_outage_simulation_flags_expiring_lot() -> None:
    session = _session()
    now = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
    res = simulate_power_outage(session, 1, as_of=now, outage_hours=6, ambient_temp_c=30.0)
    assert res.total_at_risk_items == 1
    assert res.estimated_spoilage_qty > Decimal("0")


def test_shrinkflation_detected_when_weight_drops_and_unit_price_rises() -> None:
    session = _session()
    finding = detect_shrinkflation(session, 1)
    assert finding is not None
    assert finding.flagged is True
    assert finding.weight_drop_pct == Decimal("15.00")
