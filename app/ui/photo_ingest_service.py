import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from app.core.ingredients import fold_tr as _fold
from app.ingest.barcode_adapter import lookup_barcode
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
    unit_hint: str
    barcode: str
    expiry_iso_hint: str | None
    confidence: float
    photo_count: int
    ocr_statuses: list[str]
    detected_hints: list[str]
    warnings: list[str]
    raw_excerpt: str
    summary_text: str


# Desenler fold_tr çıktısına uygulanır; uzunluk değişmediği için konumlar korunur.
_DATE_ISO_RE = re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)")
_DATE_DOT_RE = re.compile(
    r"(?<!\d)(\d{1,2})\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{4}|\d{2})(?!\d)"
)
_DATE_SPACED_RE = re.compile(
    r"\b(?:stt|sktt?|tett)[:.\s]*(\d{2})\s+(\d{2})\s+(\d{4}|\d{2})(?!\d)"
)
_EXPIRY_LABEL_RE = re.compile(
    r"(?<![a-z])(?:stt|sktt?|tett|son\s*tuketim|son\s*kullanma|exp(?:iry|ires)?|best\s*before)"
    r"(?![a-z])"
)
_PRODUCTION_LABEL_RE = re.compile(r"(?<![a-z])(?:urt|uretim|imal|prod|mfg|mfd)")
_LOT_RE = re.compile(
    r"\b(?:lot|parti|batch|cesit)(?:\s*(?:no|numarasi|kodu))?[:\s#.-]*"
    r"([a-z0-9][a-z0-9-]{1,19})\b(?![./]\d)"
)
_NOISE_LINE_RE = re.compile(r"^[\W_]+$|^(was|rtrd|us|net miktar|ikolatal)\b", re.IGNORECASE)


def _find_dates(folded: str) -> list[tuple[int, int, date]]:
    """Metindeki geçerli tarihleri (başlangıç, bitiş, tarih) olarak sırayla döndürür."""
    found: dict[int, tuple[int, int, date]] = {}
    for pattern in (_DATE_ISO_RE, _DATE_DOT_RE, _DATE_SPACED_RE):
        for m in pattern.finditer(folded):
            first, month, last = (int(m.group(n)) for n in (1, 2, 3))
            year, day = (first, last) if pattern is _DATE_ISO_RE else (last, first)
            if year < 100:
                year += 2000
            try:
                parsed = date(year, month, day)
            except ValueError:
                continue
            if 2000 <= year <= 2100:
                found.setdefault(m.start(1), (m.start(1), m.end(3), parsed))
    return [found[key] for key in sorted(found)]


def _last_label_pos(pattern: re.Pattern[str], segment: str) -> int:
    return max((m.start() for m in pattern.finditer(segment)), default=-1)


def _extract_expiry_iso(text: str) -> str | None:
    """SKT'yi yanındaki etikete göre seçer; üretim tarihini SKT saymaz."""
    folded = _fold(text)
    dates = _find_dates(folded)
    expiry: list[date] = []
    production: list[date] = []
    unlabeled: list[date] = []
    prev_end = 0
    for start, end, parsed in dates:
        segment = folded[prev_end:start]
        prev_end = end
        exp_pos = _last_label_pos(_EXPIRY_LABEL_RE, segment)
        prod_pos = _last_label_pos(_PRODUCTION_LABEL_RE, segment)
        if exp_pos >= 0 and prod_pos >= 0:
            # "ÜRT / SKT: 01.10.2026 25.12.2027" gibi ortak başlık: geç olan tarih SKT'dir
            return max(d for _, _, d in dates).isoformat()
        if exp_pos >= 0:
            expiry.append(parsed)
        elif prod_pos >= 0:
            production.append(parsed)
        else:
            unlabeled.append(parsed)

    if expiry:
        chosen = expiry[0]
    elif unlabeled:
        chosen = max(unlabeled)
    else:
        return None
    if production and chosen < max(production):
        chosen = max(d for _, _, d in dates)
    return chosen.isoformat()


def _extract_lot_code(text: str) -> str:
    for m in _LOT_RE.finditer(_fold(text)):
        code = text[m.start(1) : m.end(1)].upper()
        if any(ch.isdigit() for ch in code):
            return code
    p_match = re.search(r"\b(P\d{5,10})\b", text)
    return p_match.group(1).upper() if p_match else ""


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
    usable: list[str] = []
    for raw in merged_ocr.splitlines():
        cleaned = raw.strip()
        if cleaned.startswith("[Foto "):
            cleaned = cleaned.split("]", 1)[-1].strip()
        for part in cleaned.split(" • "):
            name = part.strip()
            if not name or name.lower().startswith(skip_prefixes) or _is_noisy_line(name):
                continue
            usable.append(name[:60])
    # Logo ve slogan yerine, büyük harfle başlayan en az iki kelimeli ilk satır seçilir.
    for name in usable:
        words = [word for word in re.findall(r"[^\W\d_]{3,}", name) if word[0].isupper()]
        if len(words) >= 2 and not re.search(r"[\\|{}<>=~]", name):
            return name
    if usable:
        return usable[0]

    noise_re = r"\b(whatsapp|image|img|cam|photo|at|\d{4}|\d{2})\b"
    cleaned_stem = re.sub(noise_re, " ", fallback_stem.lower())
    cleaned_stem = re.sub(r"[_\-]+", " ", cleaned_stem)
    cleaned_stem = " ".join(cleaned_stem.split()).strip()
    if cleaned_stem:
        return cleaned_stem.title()[:60]
    return "" if category == "Genel Mutfak" else category


_QTY_RE = re.compile(
    r"\b(\d+(?:[.,]\d+)?)\s*(kg|gr|g|ml|l|lt|adet)\b",
    re.IGNORECASE,
)


def _extract_quantity_and_unit(text: str) -> tuple[str, str]:
    sanitized = text.replace("8 Ml 1 WL", " ")
    m = _QTY_RE.search(sanitized)
    if not m:
        return ("1.0", "adet")
    val = m.group(1).replace(",", ".")
    unit_raw = m.group(2).lower()
    unit_map = {
        "gr": "g",
        "g": "g",
        "kg": "kg",
        "lt": "l",
        "l": "l",
        "ml": "ml",
        "adet": "adet",
    }
    return (val, unit_map.get(unit_raw, "adet"))


def _has_word(text: str, words: tuple[str, ...]) -> bool:
    for w in words:
        if re.search(rf"(?<!\w){re.escape(w)}(?!\w)", text, re.IGNORECASE):
            return True
    return False


def _detect_category(text: str) -> tuple[str, float]:
    low = text.lower()
    # Tatli / Sutlu / Puding onceligi (negatif "domuz yagi icermez" tuzagina karsi)
    sweet_keys = (
        "puding", "sütlü", "sutlu", "kakao", "çikolatalı", "cikolatali", "gofret", "bisküvi"
    )
    if _has_word(low, sweet_keys):
        return ("Tatlı & Sütlü", 0.78)
    sauce_keys = ("ketçap", "ketcap", "mayonez", "salça", "salca", "sos", "sirke")
    if _has_word(low, sauce_keys):
        return ("Sos & Baharat", 0.76)
    dairy_keys = (
        "süt", "sut", "yoğurt", "yogurt", "peynir", "ayran", "kefir", "tereyağı", "tereyag"
    )
    if _has_word(low, dairy_keys):
        return ("Süt & Kahvaltılık", 0.76)
    meat_keys = (
        "tavuk", "kıyma", "kiyma", "dana", "kuzu", "balık", "balik", "sucuk", "salam", "sosis"
    )
    if _has_word(low, meat_keys):
        return ("Et & Protein", 0.76)
    produce_keys = (
        "domates", "salatalık", "salatalik", "biber", "patates", "soğan", "sogan", "elma", "muz"
    )
    if _has_word(low, produce_keys):
        return ("Meyve & Sebze", 0.74)
    return ("Genel Mutfak", 0.45)


def analyze_product_photos(
    bundle: ProductPhotoBundle, on_progress: Callable[[int, int], None] | None = None
) -> PhotoAnalysisDraft:
    texts: list[str] = []
    raw_texts: list[str] = []
    stamped_dates: list[str] = []
    net_quantities: list[str] = []
    statuses: list[str] = []
    warnings: list[str] = []
    confidences: list[float] = []
    name_corpus: list[str] = []

    for idx, path in enumerate(bundle.photos, start=1):
        if on_progress is not None:
            on_progress(idx, len(bundle.photos))
        name_corpus.append(path.stem.replace("_", " ").replace("-", " "))
        res = extract_receipt_text_optional(path)
        statuses.append(f"{path.name}:{res.status}")
        if res.status in {"empty", "error"}:
            msg = res.error or "Görüntüden metin okunamadı (parlama veya bulanıklık olabilir)."
            warnings.append(f"{path.name}: {msg}")
        elif res.error:
            warnings.append(f"{path.name}: {res.error}")
        if res.stamped_expiry_iso:
            stamped_dates.append(res.stamped_expiry_iso)
        if res.net_quantity:
            net_quantities.append(res.net_quantity)
        if res.text.strip():
            raw_texts.append(res.text)
            clean_lines = [ln for ln in res.text.splitlines() if not _is_noisy_line(ln)]
            if clean_lines:
                texts.append(f"[Foto {idx}] " + " • ".join(clean_lines[:4]))
        confidences.append(res.confidence)

    # Özet, ad ve kategori kısa metinden; tarih, parti ve barkod tüm satırlardan okunur.
    merged_ocr = "\n".join(texts).strip()
    full_ocr = "\n".join(raw_texts).strip()
    first_stem = bundle.photos[0].stem if bundle.photos else ""
    combined_for_guess = f"{merged_ocr}\n{' '.join(name_corpus)}".lower()
    category, cat_conf = _detect_category(combined_for_guess)
    base_ocr = sum(confidences) / len(confidences) if confidences else 0.0
    avg_conf = min(0.95, 0.55 * base_ocr + 0.45 * cat_conf) if confidences else 0.0

    hints: list[str] = []
    expiry_iso = _extract_expiry_iso(full_ocr)
    from_stamp = expiry_iso is None and bool(stamped_dates)
    if from_stamp:
        expiry_iso = stamped_dates[0]
    lot_code = _extract_lot_code(full_ocr)
    qty_hint, unit_hint = _extract_quantity_and_unit(
        net_quantities[0] if net_quantities else merged_ocr
    )
    product_name = _extract_product_name(merged_ocr, first_stem, category)

    expiry_keys = ("stt", "skt", "son tüketim", "tett", "exp")
    if expiry_iso or any(k in combined_for_guess for k in expiry_keys):
        hints.append("SKT/TETT")
    if any(k in combined_for_guess for k in ("alerjen", "içindekiler", "laktoz", "gluten")):
        hints.append("İçindekiler/Alerjen")
    if lot_code or any(k in combined_for_guess for k in ("lot", "parti", "batch")):
        hints.append("Parti/Lot")

    if bundle.photos and expiry_iso is None:
        warnings.insert(0, "SKT okunamadı; son tüketim tarihini etiketten elle girin.")
    elif expiry_iso and (from_stamp or _DATE_SPACED_RE.search(_fold(full_ocr))):
        shown = date.fromisoformat(expiry_iso).strftime("%d.%m.%Y")
        warnings.insert(0, f"SKT noktalı baskıdan okundu: {shown}. Etiketle karşılaştırın.")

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
        "Not: Henüz eklenmedi; bilgileri kontrol edip Dolaba Ekle'ye basın."
    )

    if unit_hint != "adet":
        summary_lines.insert(2, f"Algılanan miktar/birim: {qty_hint} {unit_hint}")

    barcode_res = lookup_barcode(bundle.photos, full_ocr)
    barcode = ""
    if barcode_res.entry is not None:
        cat_entry = barcode_res.entry
        barcode = cat_entry.barcode
        product_name = cat_entry.product_name
        category = cat_entry.category
        qty_hint = cat_entry.quantity_hint
        unit_hint = cat_entry.unit_hint
        avg_conf = max(avg_conf, 0.94)
        summary_lines.insert(1, f"Barkod eşleşti: {cat_entry.barcode} ({cat_entry.product_name})")
    elif barcode_res.codes:
        barcode = barcode_res.codes[0]
        summary_lines.insert(1, f"Algılanan barkod: {', '.join(barcode_res.codes)}")

    return PhotoAnalysisDraft(
        product_name=product_name,
        category=category,
        lot_code=lot_code,
        quantity_hint=qty_hint,
        unit_hint=unit_hint,
        barcode=barcode,
        expiry_iso_hint=expiry_iso,
        confidence=round(avg_conf, 2),
        photo_count=len(bundle.photos),
        ocr_statuses=statuses,
        detected_hints=hints,
        warnings=warnings,
        raw_excerpt=excerpt,
        summary_text="\n".join(summary_lines),
    )