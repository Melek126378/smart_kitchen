from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.models import Household, LotLineage, Product, StockLedger
from app.ui import crisis_actions


def test_spoiled_lot_crisis_leaves_no_records(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    engine = create_engine(f"sqlite:///{(tmp_path / 'crisis.db').as_posix()}", future=True)
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, class_=Session)
    monkeypatch.setattr(crisis_actions, "SessionLocal", factory)

    report = crisis_actions.trigger_spoiled_lot_crisis()

    assert [lot.lot_code for lot in report.impacted_lots] == ["L-SAUCE-02"]
    with factory() as session:
        for model in (StockLedger, LotLineage, Household, Product):
            assert session.scalar(select(func.count()).select_from(model)) == 0
    engine.dispose()
