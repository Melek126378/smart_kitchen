from pathlib import Path

import pytest

from app.ingest import barcode_adapter


@pytest.fixture(autouse=True)
def _isolated_barcode_catalog(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Testler kullanıcının data/barcode_catalog.json dosyasını okumasın ve değiştirmesin."""
    monkeypatch.setattr(barcode_adapter, "_CATALOG_FILE", tmp_path / "barcode_catalog.json")
