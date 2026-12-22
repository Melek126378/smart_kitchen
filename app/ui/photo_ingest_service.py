import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from app.ingest.ocr_adapter import extract_receipt_text_optional


@dataclass(frozen=True)
class ProductPhotoBundle:
    photos: tuple[Path, ...] = ()


@dataclass(frozen=True)
class PhotoAnalysisDraft:
    product_name: str
    category: str
    lot_code: str
    quantity_hint: str
    expiry_iso_hint: str | None
    confidence: float
    photo_count: int
    ocr_statuses: list[str]
    detected_hints: list[str]
    raw_excerpt: str


_DATE_DOT_RE = re.compile(r"\b(\d{2})[./-](\d{2})[./-](\d{4})\b")
_DATE_ISO_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_LOT_RE = re.compile(r"\b(?:lot|parti|batch)[:\s#-]*([A-Z0-9-]{2,20})\b", re.IGNORECASE)


def _extract_expiry_iso(text: str) -> str | None:
    iso_m = _DATE_ISO_RE.search(text)
    if iso_m:
        y, m, d = int(iso_m.group(1)), int(iso_m.group(2)), int(iso_m.group(3))
        try:
            return date(y, m, d).isoformat()
        except ValueError:
            return None

    dot_m = _DATE_DOT_RE.search(text)
    if dot_m:
        d, m, y = int(dot_m.group(1)), int(dot_m.group(2)), int(dot_m.group(3))
        try:
            return date(y, m, d).isoformat()
        except ValueError:
            return None
    return None


def _extract_lot_code(text: str) -> str:
    m = _LOT_RE.search(text)
    return m.group(1).upper() if m else ""


def _extract_product_name(merged_ocr: str, fallback_stem: str, category: str) -> str:
    for line in merged_ocr.splitlines():
        cleaned = line.strip()
        if cleaned.startswith("[Foto "):
            cleaned = cleaned.split("]", 1)[-1].strip()
        low = cleaned.lower()
        skip_prefixes = ("skt", "tett", "lot", "parti", "içindekiler", "alerjen")
        if cleaned and not low.startswith(skip_prefixes):
            return cleaned[:60]

    noise_re = r"\b(whatsapp|image|img|cam|photo|at|\d{4}|\d{2})\b"
    cleaned_stem = re.sub(noise_re, " ", fallback_stem.lower())
    cleaned_stem = re.sub(r"[_\-]+", " ", cleaned_stem)
    cleaned_stem = " ".join(cleaned_stem.split()).strip()
    if cleaned_stem:
        return cleaned_stem.title()[:60]
    return "" if category == "Genel Mutfak" else category


def analyze_product_photos(bundle: ProductPhotoBundle) -> PhotoAnalysisDraft:
    texts: list[str] = []
    statuses: list[str] = []
    confidences: list[float] = []
    name_corpus: list[str] = []

    for idx, path in enumerate(bundle.photos, start=1):
        name_corpus.append(path.stem.replace("_", " ").replace("-", " "))
        res = extract_receipt_text_optional(path)
        statuses.append(f"{path.name}:{res.status}")
        if res.text.strip():
            texts.append(f"[Foto {idx}: {path.name}] {res.text.strip()}")
        confidences.append(res.confidence)

    merged_ocr = "\n".join(texts).strip()
    first_stem = bundle.photos[0].stem if bundle.photos else ""
    combined_for_guess = f"{merged_ocr}\n{' '.join(name_corpus)}".lower()
    avg_conf = sum(confidences) / len(confidences) if confidences else 0.0

    dairy_keys = ("sut", "süt", "yogurt", "yoğurt", "peynir", "tereyag")
    meat_keys = ("tavuk", "et", "kiyma", "kıyma", "balik", "balık")
    produce_keys = ("domates", "salatalik", "biber", "elma", "muz", "sebze")

    if any(k in combined_for_guess for k in dairy_keys):
        category = "Süt & Kahvaltılık"
    elif any(k in combined_for_guess for k in meat_keys):
        category = "Et & Protein"
    elif any(k in combined_for_guess for k in produce_keys):
        category = "Meyve & Sebze"
    else:
        category = "Genel Mutfak"

    hints: list[str] = []
    expiry_iso = _extract_expiry_iso(merged_ocr)
    lot_code = _extract_lot_code(merged_ocr)
    product_name = _extract_product_name(merged_ocr, first_stem, category)

    if expiry_iso or any(k in combined_for_guess for k in ("skt", "son tüketim", "tett", "exp")):
        hints.append("SKT/TETT ipucu")
    if any(k in combined_for_guess for k in ("alerjen", "içindekiler", "laktoz", "gluten")):
        hints.append("İçindekiler/alerjen ipucu")
    if lot_code or any(k in combined_for_guess for k in ("lot", "parti", "batch")):
        hints.append("Parti/Lot ipucu")
    if not merged_ocr and bundle.photos:
        hints.append("OCR metni çıkmadı (dosya adı/görsel önizleme kullanıldı)")

    excerpt = (
        merged_ocr[:300]
        if merged_ocr
        else "OCR metni okunamadı (cv2/pytesseract kurulu değil veya boş)."
    )

    return PhotoAnalysisDraft(
        product_name=product_name,
        category=category,
        lot_code=lot_code,
        quantity_hint="1.0",
        expiry_iso_hint=expiry_iso,
        confidence=round(avg_conf, 2),
        photo_count=len(bundle.photos),
        ocr_statuses=statuses,
        detected_hints=hints,
        raw_excerpt=excerpt,
    )