from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.ui.dashboard_service import load_dashboard_snapshot
from app.ui.spending_service import (
    PurchaseRow,
    add_purchase,
    format_money,
    load_spending,
    set_purchase_price,
    spending_sentence,
    summarize_spending,
)

TODAY = date(2027, 1, 10)


def _row(ledger_id: int, name: str, day: date, price: str | None) -> PurchaseRow:
    return PurchaseRow(ledger_id, name, "1 adet", day, Decimal(price) if price else None)


def test_months_cross_year_and_skip_missing_prices() -> None:
    summary = summarize_spending(
        [
            _row(1, "Süt", date(2026, 12, 5), "100"),
            _row(2, "Süt", date(2027, 1, 3), "40"),
            _row(3, "Et", date(2027, 1, 4), "300"),
            _row(4, "Süt", date(2027, 1, 5), "20"),
            _row(5, "Un", date(2027, 1, 5), None),
            _row(6, "Eski", date(2026, 1, 5), "999"),
        ],
        TODAY,
    )
    assert [month.name for month in summary.months] == [
        "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık", "Ocak",
    ]
    assert [month.total for month in summary.months[-2:]] == [Decimal("100"), Decimal("360")]
    assert summary.top_products == (("Et", Decimal("300")), ("Süt", Decimal("60")))
    assert [row.name for row in summary.unpriced] == ["Un"]
    assert "260,00 TL daha fazla" in spending_sentence(summary)


def test_money_format() -> None:
    assert format_money(Decimal("1250.5")) == "1.250,50 TL"
    assert format_money(Decimal("1250.5"), cents=False) in ("1.250 TL", "1.251 TL")


def _session() -> Session:
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, class_=Session)()


def _buy(session: Session, price: Decimal | None, day: date) -> int:
    ledger_id = add_purchase(
        product_name="Süt",
        lot_code="L",
        quantity=Decimal("2"),
        unit="l",
        expires_on_iso="2030-01-01",
        price=price,
        purchased_on=day,
        session=session,
    )
    session.commit()
    return ledger_id


def test_price_is_optional_and_can_be_added_changed_and_removed() -> None:
    session = _session()
    ledger_id = _buy(session, None, date.today())
    assert load_spending(session=session).unpriced[0].amount_text == "2 l"

    for price in ("45.90", "50"):
        set_purchase_price(ledger_id, Decimal(price), date.today(), session=session)
        assert load_spending(session=session).months[-1].total == Decimal(price)
    set_purchase_price(ledger_id, Decimal("0"), date.today(), session=session)
    summary = load_spending(session=session)
    assert summary.months[-1].total == 0
    assert len(summary.unpriced) == 1


def test_future_purchase_is_rejected_and_nothing_is_saved() -> None:
    session = _session()
    with pytest.raises(ValueError):
        _buy(session, Decimal("10"), date.today() + timedelta(days=1))
    assert load_dashboard_snapshot(session=session).stock_rows == []
