from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

import app.ingest.barcode_adapter as barcode_adapter
from app.db.base import Base
from app.ingest.barcode_adapter import (
    BarcodeCatalogEntry,
    load_persisted_catalog,
    save_catalog_entry,
)
from app.ui.stock_entry_service import add_stock_entry


def _make_session() -> Session:
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, future=True)
    return factory()


def test_add_stock_entry_creates_ledger_record() -> None:
    session = _make_session()
    try:
        ledger_id = add_stock_entry(
            product_name="Mis Çikolatalı Hazır Puding",
            lot_code="LOT-709058",
            quantity=Decimal("1.0"),
            expires_on_iso="2027-03-24",
            session=session,
        )
        session.commit()
        assert isinstance(ledger_id, int)
        assert ledger_id > 0
    finally:
        session.close()


def test_persisted_catalog_roundtrip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    catalog_file = tmp_path / "barcode_catalog.json"
    monkeypatch.setattr(barcode_adapter, "_CATALOG_FILE", catalog_file)

    entry = BarcodeCatalogEntry(
        barcode="8682214709058",
        product_name="Mis Çikolatalı Hazır Puding",
        category="Tatlı & Sütlü",
        quantity_hint="1.0",
        unit_hint="adet",
    )
    save_catalog_entry(entry)

    assert catalog_file.exists()
    loaded = load_persisted_catalog()
    assert "8682214709058" in loaded
    assert loaded["8682214709058"].product_name == "Mis Çikolatalı Hazır Puding"
    assert loaded["8682214709058"].category == "Tatlı & Sütlü"

def _add_same_milk(session: Session, request_id: str | None = None) -> int:
    return add_stock_entry(
        product_name="Günlük Süt",
        lot_code="L-01",
        quantity=Decimal("1.0"),
        expires_on_iso="2027-03-24",
        request_id=request_id,
        session=session,
    )


def test_identical_entries_create_separate_ledger_records() -> None:
    session = _make_session()
    try:
        assert _add_same_milk(session) != _add_same_milk(session)
    finally:
        session.close()


def test_same_request_id_is_idempotent() -> None:
    session = _make_session()
    try:
        assert _add_same_milk(session, "req-1") == _add_same_milk(session, "req-1")
    finally:
        session.close()
