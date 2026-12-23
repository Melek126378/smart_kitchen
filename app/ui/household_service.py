from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.ingredients import ALLERGENS_TR
from app.db.models import Household
from app.db.session import SessionLocal

_MIN_NAME = 3
_MAX_NAME = 40


def load_household_allergens(*, session: Session | None = None) -> list[str]:
    db = SessionLocal() if session is None else session
    try:
        household = db.scalar(select(Household).order_by(Household.id.asc()).limit(1))
        return list(household.allergens) if household is not None else []
    finally:
        if session is None:
            db.close()


def save_household_allergens(codes: list[str], *, session: Session | None = None) -> None:
    custom = list(dict.fromkeys(code.strip() for code in codes if code not in ALLERGENS_TR))
    if any(not _MIN_NAME <= len(name) <= _MAX_NAME for name in custom):
        raise ValueError(f"Alerjen adı {_MIN_NAME} ile {_MAX_NAME} karakter arasında olmalı.")
    db = SessionLocal() if session is None else session
    try:
        household = db.scalar(select(Household).order_by(Household.id.asc()).limit(1))
        if household is None:
            household = Household(id=1, name="Hane 1", servings=2)
            db.add(household)
        household.allergens = [code for code in ALLERGENS_TR if code in codes] + custom
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        if session is None:
            db.close()
