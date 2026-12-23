from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.ingredients import ALLERGENS_TR
from app.db.models import Household
from app.db.session import SessionLocal


def load_household_allergens(*, session: Session | None = None) -> list[str]:
    db = SessionLocal() if session is None else session
    try:
        household = db.scalar(select(Household).order_by(Household.id.asc()).limit(1))
        return list(household.allergens) if household is not None else []
    finally:
        if session is None:
            db.close()


def save_household_allergens(codes: list[str], *, session: Session | None = None) -> None:
    unknown = sorted(set(codes) - set(ALLERGENS_TR))
    if unknown:
        raise ValueError(f"Bilinmeyen alerjen: {', '.join(unknown)}")
    db = SessionLocal() if session is None else session
    try:
        household = db.scalar(select(Household).order_by(Household.id.asc()).limit(1))
        if household is None:
            household = Household(id=1, name="Hane 1", servings=2)
            db.add(household)
        household.allergens = [code for code in ALLERGENS_TR if code in codes]
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        if session is None:
            db.close()
