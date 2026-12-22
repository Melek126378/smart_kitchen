from dataclasses import dataclass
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
    combined_for_guess = f"{merged_ocr}\n{' '.join(name_corpus)}".lower()
    avg_conf = sum(confidences) / len(confidences) if confidences else 0.0

    dairy_keys = ("sut", "süt", "yogurt", "yoğurt", "peynir", "tereyag")
    if any(k in combined_for_guess for k in dairy_keys):
        category = "Süt & Kahvaltılık"
    elif any(k in combined_for_guess for k in ("tavuk", "et", "kiyma", "kıyma", "balik", "balık")):
        category = "Et & Protein"
    elif any(
        k in combined_for_guess
        for k in ("domates", "salatalik", "biber", "elma", "muz", "sebze")
    ):
        category = "Meyve & Sebze"
    else:
        category = "Genel Mutfak"

    hints: list[str] = []
    if any(k in combined_for_guess for k in ("skt", "son tüketim", "tett", "exp")):
        hints.append("SKT/TETT ipucu")
    if any(k in combined_for_guess for k in ("alerjen", "içindekiler", "laktoz", "gluten")):
        hints.append("İçindekiler/alerjen ipucu")
    if any(k in combined_for_guess for k in ("lot", "parti", "batch")):
        hints.append("Parti/Lot ipucu")
    if not merged_ocr and bundle.photos:
        hints.append("OCR metni çıkmadı (dosya adı/görsel önizleme kullanıldı)")

    excerpt = (
        merged_ocr[:300]
        if merged_ocr
        else "OCR metni okunamadı (cv2/pytesseract kurulu değil veya boş)."
    )

    return PhotoAnalysisDraft(
        product_name="",
        category=category,
        lot_code="",
        quantity_hint="1.0",
        expiry_iso_hint=None,
        confidence=round(avg_conf, 2),
        photo_count=len(bundle.photos),
        ocr_statuses=statuses,
        detected_hints=hints,
        raw_excerpt=excerpt,
    )