from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.recipe_memory import FlavorProfile as FlavorProfileRecord
from app.db.models.recipe_memory import RecipeHistory as RecipeHistoryRecord
from app.recipes.diversity import FlavorProfile, RecipeHistoryEntry


def upsert_flavor_profile(
    session: Session,
    household_id: int,
    profile: FlavorProfile,
) -> FlavorProfileRecord:
    record = session.scalar(
        select(FlavorProfileRecord).where(FlavorProfileRecord.household_id == household_id)
    )
    preferred = [t.strip().lower() for t in profile.preferred_tags if t.strip()]
    disliked = [t.strip().lower() for t in profile.disliked_tags if t.strip()]
    if record is None:
        record = FlavorProfileRecord(
            household_id=household_id,
            preferred_tags=preferred,
            disliked_tags=disliked,
            max_prep_minutes=profile.max_prep_minutes,
        )
        session.add(record)
    else:
        record.preferred_tags = preferred
        record.disliked_tags = disliked
        record.max_prep_minutes = profile.max_prep_minutes
    session.flush()
    return record


def load_flavor_profile(session: Session, household_id: int) -> FlavorProfile:
    record = session.scalar(
        select(FlavorProfileRecord).where(FlavorProfileRecord.household_id == household_id)
    )
    if record is None:
        return FlavorProfile()
    return FlavorProfile(
        preferred_tags=list(record.preferred_tags),
        disliked_tags=list(record.disliked_tags),
        max_prep_minutes=record.max_prep_minutes,
    )


def record_recipe_history(
    session: Session,
    household_id: int,
    entry: RecipeHistoryEntry,
) -> RecipeHistoryRecord:
    record = RecipeHistoryRecord(
        household_id=household_id,
        recipe_id=entry.recipe_id,
        cuisine=entry.cuisine,
        technique=entry.technique,
        cooked_at=entry.cooked_at,
        rating=entry.rating,
    )
    session.add(record)
    session.flush()
    return record


def load_recipe_history(
    session: Session,
    household_id: int,
    *,
    since: datetime | None = None,
) -> list[RecipeHistoryEntry]:
    stmt = select(RecipeHistoryRecord).where(RecipeHistoryRecord.household_id == household_id)
    if since is not None:
        stmt = stmt.where(RecipeHistoryRecord.cooked_at >= since)
    rows = list(session.scalars(stmt.order_by(RecipeHistoryRecord.cooked_at.desc())))
    return [
        RecipeHistoryEntry(
            recipe_id=r.recipe_id,
            cuisine=r.cuisine,
            technique=r.technique,
            cooked_at=r.cooked_at,
            rating=r.rating,
        )
        for r in rows
    ]