from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.models import Household
from app.recipes.diversity import FlavorProfile, RecipeHistoryEntry
from app.recipes.memory_store import (
    load_flavor_profile,
    load_recipe_history,
    record_recipe_history,
    upsert_flavor_profile,
)


def test_flavor_profile_and_recipe_history_persistence() -> None:
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine, class_=Session)()
    session.add(Household(id=1, name="Hane 1", servings=2))
    session.commit()

    upsert_flavor_profile(
        session,
        1,
        FlavorProfile(
            preferred_tags=["fresh", "herbal"],
            disliked_tags=["spicy"],
            max_prep_minutes=25,
        ),
    )
    now = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
    record_recipe_history(
        session,
        1,
        RecipeHistoryEntry("R1", "Turkish", "stew", now - timedelta(days=2), rating=5),
    )
    record_recipe_history(
        session,
        1,
        RecipeHistoryEntry("R2", "Mediterranean", "bake", now - timedelta(days=20), rating=4),
    )
    session.commit()

    profile = load_flavor_profile(session, 1)
    assert profile.preferred_tags == ["fresh", "herbal"]
    assert profile.max_prep_minutes == 25

    recent = load_recipe_history(session, 1, since=now - timedelta(days=14))
    assert [item.recipe_id for item in recent] == ["R1"]