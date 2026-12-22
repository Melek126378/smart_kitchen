import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.models import AllergenCatalog, Household
from app.recipes.diversity import (
    FlavorProfile,
    RecipeHistoryEntry,
    evaluate_five_mechanism_diversity,
    resolve_substitutions,
)
from app.recipes.engine import RecipeCandidate
from app.recipes.ollama_adapter import validate_ollama_json_payload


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


def test_substitution_and_five_mechanism_scoring() -> None:
    resolved, used = resolve_substitutions(
        ["lemon_juice", "rice"], {"apple_cider_vinegar", "rice"}
    )
    assert resolved == ["apple_cider_vinegar", "rice"]
    assert used == {"lemon_juice": "apple_cider_vinegar"}

    now = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
    cand = RecipeCandidate(
        "R1", "Salata", "Mediterranean", "lentil", ["lentil", "tomato"], ["bowl"], 10
    )
    history = [RecipeHistoryEntry("R1", "Turkish", "stew", now - timedelta(days=3), rating=4)]
    flavor = FlavorProfile(preferred_tags=["fresh"], disliked_tags=["spicy"], max_prep_minutes=30)
    breakdown = evaluate_five_mechanism_diversity(
        cand,
        technique="toss",
        tags=["fresh"],
        as_of=now,
        history=history,
        flavor=flavor,
        stock_quantities={"lentil": Decimal("200"), "tomato": Decimal("100")},
        expiring_tokens={"tomato"},
    )
    assert breakdown.category == "waste_rescue"
    assert breakdown.expiring_matches == 1


def test_ollama_validation_rejects_allergen() -> None:
    session = _session()
    hh = Household(name="H1", servings=2, allergens=["milk"], medications=[])
    payload = json.dumps(
        {
            "recipes": [
                {
                    "bucket": "fast_safe",
                    "title": "Sütlü Çorba",
                    "cuisine": "Turkish",
                    "technique": "boil",
                    "prep_minutes": 15,
                    "ingredients": ["milk"],
                },
                {
                    "bucket": "diverse_cuisine",
                    "title": "Mercimek",
                    "cuisine": "Turkish",
                    "technique": "simmer",
                    "prep_minutes": 20,
                    "ingredients": ["lentil"],
                },
            ]
        }
    )
    res = validate_ollama_json_payload(
        session,
        hh,
        payload,
        allowed_stock_tokens={"milk", "lentil"},
        as_of=datetime(2026, 12, 22, 12, 0, tzinfo=UTC),
    )
    assert res.source == "ollama"
    assert [r.title for r in res.accepted] == ["Mercimek"]
    assert any("Sütlü Çorba" in reason for reason in res.rejected_reasons)


def test_ollama_validation_rejects_unknown_stock() -> None:
    session = _session()
    hh = Household(name="H1", servings=2, allergens=[], medications=[])
    payload = json.dumps(
        {
            "recipes": [
                {
                    "bucket": "waste_rescue",
                    "title": "Hayali Tarif",
                    "cuisine": "Fusion",
                    "technique": "wok",
                    "prep_minutes": 15,
                    "ingredients": ["dragonfruit"],
                },
                {
                    "bucket": "fast_safe",
                    "title": "Pirinç",
                    "cuisine": "Asian",
                    "technique": "steam",
                    "prep_minutes": 15,
                    "ingredients": ["rice"],
                },
            ]
        }
    )
    res = validate_ollama_json_payload(
        session,
        hh,
        payload,
        allowed_stock_tokens={"rice"},
        as_of=datetime(2026, 12, 22, 12, 0, tzinfo=UTC),
    )
    assert res.source == "ollama"
    assert [r.title for r in res.accepted] == ["Pirinç"]
    assert any("dragonfruit" in reason for reason in res.rejected_reasons)
