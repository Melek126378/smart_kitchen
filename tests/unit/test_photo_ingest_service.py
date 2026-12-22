from pathlib import Path

import pytest

from app.ingest.ocr_adapter import OcrExtractionResult
from app.ui import photo_ingest_service
from app.ui.photo_ingest_service import ProductPhotoBundle, analyze_product_photos


def test_analyze_empty_bundle_returns_defaults() -> None:
    draft = analyze_product_photos(ProductPhotoBundle())

    assert draft.photo_count == 0
    assert draft.confidence == 0.0
    assert draft.category == "Genel Mutfak"
    assert draft.ocr_statuses == []
    assert draft.detected_hints == []


def test_analyze_detects_category_and_hints_from_ocr(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    front = tmp_path / "front.jpg"
    back = tmp_path / "back.jpg"
    front.write_bytes(b"fake")
    back.write_bytes(b"fake")

    def fake_ocr(path: Path, fallback_text: str | None = None) -> OcrExtractionResult:
        if path.name == "front.jpg":
            return OcrExtractionResult(
                text="Günlük Süt SKT: 25.12.2026 Lot: L-09",
                confidence=0.9,
                status="ok",
                backend="tesseract",
            )
        return OcrExtractionResult(
            text="İçindekiler: Pastörize süt. Alerjen: laktoz.",
            confidence=0.8,
            status="ok",
            backend="tesseract",
        )

    monkeypatch.setattr(photo_ingest_service, "extract_receipt_text_optional", fake_ocr)

    draft = analyze_product_photos(ProductPhotoBundle(photos=(front, back)))

    assert draft.photo_count == 2
    assert draft.category == "Süt & Kahvaltılık"
    assert draft.confidence == 0.85
    assert draft.ocr_statuses == ["front.jpg:ok", "back.jpg:ok"]
    assert "SKT/TETT ipucu" in draft.detected_hints
    assert "İçindekiler/alerjen ipucu" in draft.detected_hints
    assert "Parti/Lot ipucu" in draft.detected_hints


def test_analyze_falls_back_to_filename_when_ocr_unavailable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    img = tmp_path / "taze_tavuk_gogus.jpg"
    img.write_bytes(b"fake")

    def fake_unavailable(
        path: Path, fallback_text: str | None = None
    ) -> OcrExtractionResult:
        return OcrExtractionResult(
            text="", confidence=0.0, status="unavailable", backend="none"
        )

    monkeypatch.setattr(
        photo_ingest_service, "extract_receipt_text_optional", fake_unavailable
    )

    draft = analyze_product_photos(ProductPhotoBundle(photos=(img,)))

    assert draft.category == "Et & Protein"
    assert draft.confidence == 0.0
    assert draft.ocr_statuses == ["taze_tavuk_gogus.jpg:unavailable"]
    assert "OCR metni okunamadı" in draft.raw_excerpt


def test_analyze_extracts_product_lot_and_expiry_hints(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from app.ingest.ocr_adapter import OcrExtractionResult
    from app.ui import photo_ingest_service
    from app.ui.photo_ingest_service import ProductPhotoBundle, analyze_product_photos

    img = tmp_path / "label.jpg"
    img.write_bytes(b"fake")

    def fake_ocr(_path: Path, fallback_text: str | None = None) -> OcrExtractionResult:
        return OcrExtractionResult(
            text="Tam Yağlı Süt\nLot: L-402\nSKT: 30.12.2026",
            confidence=0.92,
            status="ok",
            backend="tesseract",
        )

    monkeypatch.setattr(photo_ingest_service, "extract_receipt_text_optional", fake_ocr)

    draft = analyze_product_photos(ProductPhotoBundle(photos=(img,)))

    assert draft.product_name == "Tam Yağlı Süt"
    assert draft.lot_code == "L-402"
    assert draft.expiry_iso_hint == "2026-12-30"
