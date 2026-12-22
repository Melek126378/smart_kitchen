from pathlib import Path

from app.ingest.ocr_adapter import extract_receipt_text_optional


def test_ocr_adapter_missing_file_returns_fallback(tmp_path: Path) -> None:
    res = extract_receipt_text_optional(
        tmp_path / "yok.png",
        fallback_text="Süt 1L",
    )
    assert res.status == "missing_file"
    assert res.text == "Süt 1L"
    assert res.confidence == 0.0


def test_ocr_adapter_handles_optional_deps_gracefully(tmp_path: Path) -> None:
    img = tmp_path / "dummy.png"
    img.write_bytes(b"not-an-image")
    res = extract_receipt_text_optional(img, fallback_text="Ekmek 2 adet")
    assert res.status in {"unavailable", "decode_error", "empty", "ok", "error"}
    assert res.text