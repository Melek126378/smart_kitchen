from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class OcrExtractionResult:
    status: str
    text: str
    confidence: float
    backend: str
    error: str | None = None


def _try_import(module_name: str) -> Any | None:
    try:
        return import_module(module_name)
    except ImportError:
        return None


def _resolve_tesseract_cmd() -> str | None:
    import os
    import shutil

    env_cmd = os.environ.get("TESSERACT_CMD", "").strip()
    for candidate in (
        Path(env_cmd) if env_cmd else None,
        Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
        Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
    ):
        if candidate is not None and candidate.exists():
            return str(candidate)
    return shutil.which("tesseract")


def _apply_tesseract_cmd(pytesseract_mod: object) -> None:
    cmd = _resolve_tesseract_cmd()
    if not cmd:
        return
    inner = getattr(pytesseract_mod, "pytesseract", None)
    if inner is not None and hasattr(inner, "tesseract_cmd"):
        inner.tesseract_cmd = cmd


def extract_receipt_text_optional(
    image_path: Path,
    *,
    fallback_text: str = "",
) -> OcrExtractionResult:
    """OpenCV/Tesseract kuruluysa fiş metni çıkarır; değilse güvenli fallback döner."""
    if not image_path.exists():
        return OcrExtractionResult(
            status="missing_file",
            text=fallback_text,
            confidence=0.0,
            backend="none",
            error=f"Dosya bulunamadı: {image_path}",
        )

    cv2 = _try_import("cv2")
    pytesseract = _try_import("pytesseract")
    _apply_tesseract_cmd(pytesseract)
    if cv2 is None or pytesseract is None:
        return OcrExtractionResult(
            status="unavailable",
            text=fallback_text,
            confidence=0.0,
            backend="optional_disabled",
            error="cv2 veya pytesseract kurulu değil ([ocr] opsiyonel).",
        )

    try:
        image = cv2.imread(str(image_path))
        if image is None:
            return OcrExtractionResult(
                status="decode_error",
                text=fallback_text,
                confidence=0.0,
                backend="opencv+tesseract",
                error="Görüntü okunamadı.",
            )
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        text = str(pytesseract.image_to_string(gray)).strip()
        conf = 0.80 if text else 0.0
        return OcrExtractionResult(
            status="ok" if text else "empty",
            text=text or fallback_text,
            confidence=conf,
            backend="opencv+tesseract",
        )
    except Exception as exc:  # pragma: no cover
        return OcrExtractionResult(
            status="error",
            text=fallback_text,
            confidence=0.0,
            backend="opencv+tesseract",
            error=str(exc),
        )