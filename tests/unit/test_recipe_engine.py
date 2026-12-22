from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.models import AllergenCatalog, Household
from app.recipes.engine import RecipeCandidate, select_diverse_safe_recipes


def _session() -> Session:
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine, class_=Session)()
    session.add(
        AllergenCatalog(
            id=1,
            code="milk",
            name_tr="Süt",
            parent_id=None,
            source="EU_1169_2011_ANNEX_II",
            source_version="2026.1",
            effective_from=datetime(2026, 1, 1, tzinfo=UTC),
            confidence=Decimal("1.00"),
        )
    )
    session.commit()
    return session


def test_blocks_allergen_and_falls_back_when_ollama_down() -> None:
    session = _session()
    hh = Household(
        name="H1",
        servings=2,
        equipment=["stove"],
        allergens=["milk"],
        medications=[],
    )
    candidates = [
        RecipeCandidate(
            recipe_id="R-MILK",
            title="Sütlü Çorba",
            cuisine="Turkish",
            main_protein="milk",
            ingredients=["milk", "flour"],
            required_equipment=["stove"],
            prep_minutes=20,
        ),
        RecipeCandidate(
            recipe_id="R-LENTIL",
            title="Mercimek Çorbası",
            cuisine="Turkish",
            main_protein="lentil",
            ingredients=["lentil", "onion"],
            required_equipment=["stove"],
            prep_minutes=25,
        ),
        RecipeCandidate(
            recipe_id="R-TOFU",
            title="Tofu Wok",
            cuisine="Asian",
            main_protein="tofu",
            ingredients=["tofu", "rice"],
            required_equipment=["stove"],
            prep_minutes=15,
        ),
    ]
    ranked = select_diverse_safe_recipes(
        session,
        hh,
        candidates,
        {"lentil": Decimal("500"), "onion": Decimal("200")},
        as_of=datetime(2026, 6, 1, tzinfo=UTC),
        recent_cuisines=["Turkish"],
        recent_proteins=["lentil"],
        use_ollama=False,
    )
    by_id = {r.recipe_id: r for r in ranked}
    assert "R-MILK" not in by_id
    assert ranked[0].recipe_id == "R-LENTIL"
    assert by_id["R-TOFU"].diversity_score > by_id["R-LENTIL"].diversity_score
    assert all(r.planner_source == "rule_fallback" for r in ranked)
