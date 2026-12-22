from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.models import Household, Product
from app.ledger.lineage import get_impacted_lots, record_lot_lineage


def _session() -> Session:
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine, class_=Session)()
    session.add(Household(id=1, name="Hane 1", servings=2))
    session.add(Product(id=1, sku="SKU-MILK", name="Süt", base_unit="ml"))
    session.commit()
    return session


def test_recursive_impact_and_cycle_guard() -> None:
    session = _session()
    record_lot_lineage(
        session,
        household_id=1,
        product_id=1,
        parent_lot_code="L-RAW",
        child_lot_code="L-SPLIT-1",
        ratio=Decimal("0.5000"),
    )
    record_lot_lineage(
        session,
        household_id=1,
        product_id=1,
        parent_lot_code="L-SPLIT-1",
        child_lot_code="L-MEAL-A",
        ratio=Decimal("0.5000"),
        relation_type="recipe_batch",
    )
    # Döngüsel kenar: sonsuz döngüye girmemeli
    record_lot_lineage(
        session,
        household_id=1,
        product_id=1,
        parent_lot_code="L-MEAL-A",
        child_lot_code="L-RAW",
        ratio=Decimal("1.0000"),
    )
    session.commit()

    impacted = get_impacted_lots(session, household_id=1, root_lot_code="L-RAW")
    codes = [item.lot_code for item in impacted]
    assert "L-SPLIT-1" in codes
    assert "L-MEAL-A" in codes

    meal_a = next(item for item in impacted if item.lot_code == "L-MEAL-A")
    assert meal_a.depth == 2
    assert meal_a.cumulative_ratio == Decimal("0.2500")
