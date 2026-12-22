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
    warnings: list[str]
    raw_excerpt: str
    summary_text: str


_DATE_DOT_RE = re.compile(r"\b(\d{2})[./-](\d{2})[./-](\d{2,4})\b")
_DATE_SPACED_RE = re.compile(
    r"\b(?:stt|skt|tett)[:\s]*(\d{2})\s+(\d{2})\s+(\d{2,4})\b",
    re.IGNORECASE,
)
_DATE_ISO_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_LOT_RE = re.compile(
    r"\b(?:lot|parti|batch|cesit\s*no|çeşit\s*no)[:\s#-]*([A-Z0-9-]{2,20})\b",
    re.IGNORECASE,
)
_NOISE_LINE_RE = re.compile(r"^[\W_]+$|^(was|rtrd|us|net miktar|ikolatal)\b", re.IGNORECASE)


def _extract_expiry_iso(text: str) -> str | None:
    iso_m = _DATE_ISO_RE.search(text)
    if iso_m:
        y, m, d = int(iso_m.group(1)), int(iso_m.group(2)), int(iso_m.group(3))
        try:
            return date(y, m, d).isoformat()
        except ValueError:
            return None

    spaced_m = _DATE_SPACED_RE.search(text)
    if spaced_m:
        d, m, y = int(spaced_m.group(1)), int(spaced_m.group(2)), int(spaced_m.group(3))
        y = 2000 + y if y < 100 else y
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


def _is_noisy_line(line: str) -> bool:
    s = line.strip()
    if len(s) < 4 or _NOISE_LINE_RE.match(s):
        return True
    alpha = sum(ch.isalpha() for ch in s)
    return alpha < 3


def _extract_product_name(merged_ocr: str, fallback_stem: str, category: str) -> str:
    skip_prefixes = (
        "stt", "skt", "tett", "lot", "parti", "içindekiler", "alerjen", "cesit", "çeşit"
    )
    for raw in merged_ocr.splitlines():
        cleaned = raw.strip()
        if cleaned.startswith("[Foto "):
            cleaned = cleaned.split("]", 1)[-1].strip()
        low = cleaned.lower()
        if not cleaned or low.startswith(skip_prefixes) or _is_noisy_line(cleaned):
            continue
        return cleaned.split(" • ", 1)[0][:60]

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
    warnings: list[str] = []
    confidences: list[float] = []
    name_corpus: list[str] = []

    for idx, path in enumerate(bundle.photos, start=1):
        name_corpus.append(path.stem.replace("_", " ").replace("-", " "))
        res = extract_receipt_text_optional(path)
        statuses.append(f"{path.name}:{res.status}")
        if res.status in {"empty", "error"}:
            msg = res.error or "Görüntüden metin okunamadı (parlama veya bulanıklık olabilir)."
            warnings.append(f"{path.name}: {msg}")
        elif res.error:
            warnings.append(f"{path.name}: {res.error}")
        if res.text.strip():
            clean_lines = [ln for ln in res.text.splitlines() if not _is_noisy_line(ln)]
            if clean_lines:
                texts.append(f"[Foto {idx}] " + " • ".join(clean_lines[:4]))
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

    expiry_keys = ("stt", "skt", "son tüketim", "tett", "exp")
    if expiry_iso or any(k in combined_for_guess for k in expiry_keys):
        hints.append("SKT/TETT")
    if any(k in combined_for_guess for k in ("alerjen", "içindekiler", "laktoz", "gluten")):
        hints.append("İçindekiler/Alerjen")
    if lot_code or any(k in combined_for_guess for k in ("lot", "parti", "batch")):
        hints.append("Parti/Lot")

    excerpt = merged_ocr[:300] if merged_ocr else "Temiz etiket metni algılanmadı."

    summary_lines = [
        f"Kategori: {category}  |  Güven: %{int(round(avg_conf * 100))}",
        f"Fotoğraf: {len(bundle.photos)} adet ({', '.join(statuses) if statuses else 'yok'})",
    ]
    if hints:
        summary_lines.append(f"Bulunan ipuçları: {', '.join(hints)}")
    if warnings:
        summary_lines.append("Uyarılar:")
        summary_lines.extend(f"  • {w}" for w in warnings[:4])
    summary_lines.append(f"Okunan özet: {excerpt}")
    summary_lines.append(
        "Not: Otomatik stoğa eklenmedi; kontrol edip Stoğa Ekle'ye basın."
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
        warnings=warnings,
        raw_excerpt=excerpt,
        summary_text="\n".join(summary_lines),
    )