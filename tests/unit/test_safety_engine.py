from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.models import AllergenCatalog, DrugFoodRule, Household
from app.safety.engine import evaluate_recipe_safety


def _session_with_catalog() -> Session:
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine, class_=Session)()
    effective = datetime(2026, 1, 1, tzinfo=UTC)

    milk = AllergenCatalog(
        id=1,
        code="milk",
        name_tr="Süt",
        parent_id=None,
        source="EU_1169_2011_ANNEX_II",
        source_version="2026.1",
        effective_from=effective,
        confidence=Decimal("1.00"),
    )
    lactose = AllergenCatalog(
        id=2,
        code="lactose",
        name_tr="Laktoz",
        parent_id=1,
        source="EU_1169_2011_ANNEX_II",
        source_version="2026.1",
        effective_from=effective,
        confidence=Decimal("1.00"),
    )
    rule = DrugFoodRule(
        drug_class="statin",
        food="grapefruit",
        mechanism="CYP3A4",
        severity="contraindicated",
        timing_window_hours=None,
        dose_dependent=False,
        source="FDA_EMA_TITCK",
        source_version="2026.1",
        effective_from=effective,
        confidence=Decimal("0.95"),
    )
    session.add_all([milk, lactose, rule])
    session.commit()
    return session


def test_allergen_hierarchy_blocks_descendant() -> None:
    session = _session_with_catalog()
    hh = Household(name="H1", servings=2, allergens=["milk"], medications=[])
    res = evaluate_recipe_safety(
        session, hh, ["lactose", "rice"], as_of=datetime(2026, 6, 1, tzinfo=UTC)
    )
    assert res.status == "block"
    assert res.is_safe_to_serve is False


def test_missing_drug_rule_is_fail_closed_uncertain() -> None:
    session = _session_with_catalog()
    hh = Household(
        name="H2",
        servings=2,
        allergens=[],
        medications=[{"drug_class": "unknown_drug"}],
    )
    res = evaluate_recipe_safety(session, hh, ["rice"], as_of=datetime(2026, 6, 1, tzinfo=UTC))
    assert res.status == "uncertain"
    assert res.is_safe_to_serve is False


def test_drug_food_contraindicated_blocks() -> None:
    session = _session_with_catalog()
    hh = Household(
        name="H3",
        servings=2,
        allergens=[],
        medications=[{"drug_class": "statin"}],
    )
    res = evaluate_recipe_safety(
        session, hh, ["grapefruit"], as_of=datetime(2026, 6, 1, tzinfo=UTC)
    )
    assert res.status == "block"
