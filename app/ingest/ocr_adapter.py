import re
from dataclasses import dataclass
from datetime import date
from importlib import import_module
from pathlib import Path
from typing import Any

from app.ingest.label_regions import read_net_quantity, read_stamped_date

_DATE_HINT_RE = re.compile(r"\d{1,2}\s*[./-]\s*\d{1,2}\s*[./-]\s*\d{2,4}")


@dataclass(frozen=True)
class OcrExtractionResult:
    status: str
    text: str
    confidence: float
    backend: str
    error: str | None = None
    stamped_expiry_iso: str | None = None
    net_quantity: str = ""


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


def _resolve_ocr_lang() -> str | None:
    tessdata_dirs = (
        Path(r"C:\Program Files\Tesseract-OCR\tessdata"),
        Path(r"C:\Program Files (x86)\Tesseract-OCR\tessdata"),
    )
    for d in tessdata_dirs:
        has_tur = (d / "tur.traineddata").exists()
        has_eng = (d / "eng.traineddata").exists()
        if has_tur and has_eng:
            return "tur+eng"
        if has_tur:
            return "tur"
        if has_eng:
            return "eng"
    return None


def _read_regions(cv2: Any, tess: Any, image: Any, text: str) -> tuple[str | None, str]:
    """Ek okumalar isteğe bağlıdır; başarısız olursa ana metin korunur."""
    try:
        stamped = None
        if not _DATE_HINT_RE.search(text):
            stamped = read_stamped_date(cv2, tess, image, date.today())
        return (stamped.isoformat() if stamped else None, read_net_quantity(cv2, tess, image))
    except Exception:
        return (None, "")


def _clean_ocr_lines(raw_text: str) -> str:
    lines = [
        " ".join(line.split())
        for line in raw_text.splitlines()
        if len(" ".join(line.split())) >= 2
    ]
    return "\n".join(lines).strip()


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
    np = _try_import("numpy")
    if cv2 is None or pytesseract is None or np is None:
        return OcrExtractionResult(
            status="unavailable",
            text=fallback_text,
            confidence=0.0,
            backend="optional_disabled",
            error="cv2 veya pytesseract kurulu değil ([ocr] opsiyonel).",
        )

    try:
        # cv2.imread Windows'ta Türkçe karakterli yolları açamaz; baytlardan çözülür.
        data = np.fromfile(str(image_path), dtype=np.uint8)
        image = cv2.imdecode(data, cv2.IMREAD_COLOR)
        if image is None:
            return OcrExtractionResult(
                status="decode_error",
                text=fallback_text,
                confidence=0.0,
                backend="opencv+tesseract",
                error="Görüntü okunamadı.",
            )
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        h, w = gray.shape[:2]
        min_side = min(h, w)
        if 0 < min_side < 1200:
            scale = 1400.0 / float(min_side)
            enhanced_base = cv2.resize(
                gray,
                (int(round(w * scale)), int(round(h * scale))),
                interpolation=cv2.INTER_CUBIC,
            )
        else:
            enhanced_base = gray

        clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
        enhanced = clahe.apply(enhanced_base)
        mean_luma = float(enhanced.mean())
        std_luma = float(enhanced.std())

        ocr_lang = _resolve_ocr_lang()
        lang_kwargs = {"lang": ocr_lang} if ocr_lang else {}

        candidates: list[tuple[int, str]] = []
        for bonus, img_arg in (
            (10, gray),
            (6, enhanced),
        ):
            raw = str(
                pytesseract.image_to_string(
                    img_arg, config="--oem 3 --psm 6", **lang_kwargs
                )
            ).strip()
            cleaned = _clean_ocr_lines(raw)
            if cleaned:
                score = sum(ch.isdigit() for ch in cleaned) * 2 + len(cleaned) + bonus
                candidates.append((score, cleaned))

        if not candidates:
            _, otsu = cv2.threshold(
                enhanced, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
            )
            otsu_raw = str(
                pytesseract.image_to_string(
                    otsu, config="--oem 3 --psm 6", **lang_kwargs
                )
            ).strip()
            otsu_cleaned = _clean_ocr_lines(otsu_raw)
            if otsu_cleaned:
                candidates.append((len(otsu_cleaned), otsu_cleaned))

        warning: str | None = None
        plain_text = max(candidates, key=lambda item: item[0])[1] if candidates else ""
        stamped_iso, net_quantity = _read_regions(cv2, pytesseract, image, plain_text)
        if candidates:
            _, best_text = max(candidates, key=lambda item: item[0])
            if mean_luma > 220:
                warning = "Hafif parlama algılandı; tarih ve parti kodunu kontrol edin."
            conf = min(0.90, 0.52 + 0.015 * min(len(best_text), 25))
            return OcrExtractionResult(
                status="ok",
                text=best_text,
                confidence=round(conf, 2),
                backend="opencv+tesseract",
                error=warning,
                stamped_expiry_iso=stamped_iso,
                net_quantity=net_quantity,
            )

        if mean_luma > 225 or std_luma < 22:
            warning = "Parlama veya düşük kontrast nedeniyle metin okunamadı."
        else:
            warning = "Etikette okunabilir metin bulunamadı (bulanık veya uzak çekim)."

        return OcrExtractionResult(
            status="empty",
            text=fallback_text,
            confidence=0.0,
            backend="opencv+tesseract",
            error=warning,
            stamped_expiry_iso=stamped_iso,
            net_quantity=net_quantity,
        )
    except Exception as exc:  # pragma: no cover
        return OcrExtractionResult(
            status="error",
            text=fallback_text,
            confidence=0.0,
            backend="opencv+tesseract",
            error=str(exc),
        )