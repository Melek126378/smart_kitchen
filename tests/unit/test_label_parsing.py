from pathlib import Path

import pytest

from app.ingest import barcode_adapter
from app.ingest.barcode_adapter import extract_barcodes_from_text
from app.ingest.ocr_adapter import OcrExtractionResult
from app.ui import photo_ingest_service
from app.ui.photo_ingest_service import (
    PhotoAnalysisDraft,
    ProductPhotoBundle,
    _extract_expiry_iso,
    _extract_lot_code,
    analyze_product_photos,
)


def _analyze(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, text: str) -> PhotoAnalysisDraft:
    def fake_ocr(_path: Path) -> OcrExtractionResult:
        return OcrExtractionResult(status="ok", text=text, confidence=0.9, backend="test")

    monkeypatch.setattr(photo_ingest_service, "extract_receipt_text_optional", fake_ocr)
    monkeypatch.setattr(barcode_adapter, "_CATALOG_FILE", tmp_path / "catalog.json")
    return analyze_product_photos(ProductPhotoBundle(photos=(tmp_path / "yok.jpg",)))


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("SKT: 25.12.26", "2026-12-25"),
        ("STT 24 03 27", "2027-03-24"),
        ("TETT: 24 . 03 . 2027", "2027-03-24"),
        ("ÜRT: 01.10.2026 SKT: 25.12.2027", "2027-12-25"),
        ("SKT: 25.12.2027 ÜRETİM TARİHİ: 01.10.2026", "2027-12-25"),
        ("ÜRT / SKT: 01.10.2026 25.12.2027", "2027-12-25"),
        ("SON TÜKETİM TARİHİ\n24/03/2027 10:35", "2027-03-24"),
        ("24.03.2027", "2027-03-24"),
        ("ÜRT: 01.10.2026", None),
        ("SKT: 45.13.2027", None),
    ],
)
def test_expiry_selection(text: str, expected: str | None) -> None:
    assert _extract_expiry_iso(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("PARTİ NO: LOT-202611-PR04", "LOT-202611-PR04"),
        ("Lot: L-402", "L-402"),
        ("Parti no ambalaj üzerindedir", ""),
        ("LOT 24.03.2027", ""),
    ],
)
def test_lot_code(text: str, expected: str) -> None:
    assert _extract_lot_code(text) == expected


def test_barcode_text_rules() -> None:
    assert extract_barcodes_from_text("24.03.2027\n8682214709058") == ("8682214709058",)
    assert extract_barcodes_from_text("SKT 24.03.2027 8 682214 709058") == ("8682214709058",)
    assert extract_barcodes_from_text("8682214709051") == ()


def test_date_and_barcode_on_their_own_late_lines(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    text = (
        "Mis Puding\nÇikolatalı tatlı\nİçindekiler\nSerin yerde\nSaklayın\n"
        "24.03.2027\n8682214709058"
    )
    draft = _analyze(monkeypatch, tmp_path, text)
    assert draft.expiry_iso_hint == "2027-03-24"
    assert draft.barcode == "8682214709058"


def test_rice_label(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    text = (
        "YAYLA OSMANCİK PİRİNÇ 1000g e\nPARTİ NO: LOT-202611-PR04\n"
        "ÜRT: 12.11.2026\nSKTT: 12.11.2028\nEAN-13: 8690504123453"
    )
    draft = _analyze(monkeypatch, tmp_path, text)
    assert draft.lot_code == "LOT-202611-PR04"
    assert draft.expiry_iso_hint == "2028-11-12"
    assert (draft.quantity_hint, draft.unit_hint) == ("1000", "g")
    assert draft.barcode == "8690504123453"


def test_missing_expiry_is_reported(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    draft = _analyze(monkeypatch, tmp_path, "Tam Yağlı Süt")
    assert "SKT okunamadı" in draft.summary_text
