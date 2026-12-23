from datetime import date
from pathlib import Path

import pytest

from app.ingest.label_regions import parse_net_quantity, vote_date
from app.ingest.ocr_adapter import OcrExtractionResult
from app.ui import photo_ingest_service
from app.ui.photo_ingest_service import ProductPhotoBundle, analyze_product_photos

TODAY = date(2026, 12, 23)


def test_vote_accepts_clear_majority_with_misread_slashes() -> None:
    readings = ["19/10/2027", "19410/2027", "19710/2027", "1941072027", "19/10/2028", "13/10/2027"]
    assert vote_date(readings, TODAY) == date(2027, 10, 19)


@pytest.mark.parametrize(
    "readings",
    [
        ["19/10/2027"] * 3,
        ["19/10/2027"] * 4 + ["13/10/2027"] * 4,
        ["19/10/2087"] * 9,
        ["39/10/2027"] * 9,
        [],
    ],
)
def test_vote_refuses_when_unsure(readings: list[str]) -> None:
    assert vote_date(readings, TODAY) is None


def test_net_quantity_needs_two_equal_readings() -> None:
    assert parse_net_quantity(["1000gC", "10009", "1000 g e"]) == "1000 g"
    assert parse_net_quantity(["1000 g", "100 g"]) == ""


def test_ketchup_photos(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    results = {
        "arka": OcrExtractionResult(
            status="ok",
            text="Bizim\n(WVATAN'\nfigs dentberiy\nBizim Vatan Tatli Ketcap\n8 682214 713512",
            confidence=0.9,
            backend="test",
            net_quantity="1000 g",
        ),
        "taban": OcrExtractionResult(
            status="empty",
            text="",
            confidence=0.0,
            backend="test",
            stamped_expiry_iso="2027-10-19",
        ),
    }
    monkeypatch.setattr(
        photo_ingest_service, "extract_receipt_text_optional", lambda path: results[path.stem]
    )
    draft = analyze_product_photos(
        ProductPhotoBundle(photos=(tmp_path / "arka.jpg", tmp_path / "taban.jpg"))
    )
    assert draft.product_name == "Bizim Vatan Tatli Ketcap"
    assert draft.category == "Sos & Baharat"
    assert draft.expiry_iso_hint == "2027-10-19"
    assert (draft.quantity_hint, draft.unit_hint) == ("1000", "g")
    assert "19.10.2027" in draft.summary_text
