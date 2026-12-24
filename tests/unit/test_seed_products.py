from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.db import session as db_session
from app.db.base import Base
from app.ledger.service import verify_ledger_chain
from app.ui.dashboard_service import load_dashboard_snapshot
from app.ui.spending_service import load_spending
from scripts.seed_products import read_products, seed


def test_dataset_is_complete_and_valid() -> None:
    rows = read_products()
    assert len(rows) == 100
    assert len({row["urun"] for row in rows}) == 100
    for row in rows:
        assert Decimal(row["miktar"]) > 0 and Decimal(row["fiyat_tl"]) > 0
        assert int(row["kac_gun_once_alindi"]) >= 0
        assert row["kategori"]


def test_seed_adds_once_and_keeps_ledger_valid(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, class_=Session)
    monkeypatch.setattr(db_session, "SessionLocal", factory)

    assert seed(with_history=True) == 100
    assert seed(with_history=True) == 0
    with factory() as session:
        snapshot = load_dashboard_snapshot(session=session)
        assert len(snapshot.stock_rows) == 100
        assert len(snapshot.recipes) == 8
        assert load_spending(session=session).unpriced == ()
        assert verify_ledger_chain(session) is True
