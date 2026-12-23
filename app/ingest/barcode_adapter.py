from __future__ import annotations

import json
import re
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class BarcodeCatalogEntry:
    barcode: str
    product_name: str
    category: str
    quantity_hint: str
    unit_hint: str


@dataclass(frozen=True)
class BarcodeLookupResult:
    codes: tuple[str, ...]
    entry: BarcodeCatalogEntry | None
    source: str


# Barkod altındaki yazım boşluklu olabilir ("8 682214 709058"); satır sonu birleştirilmez.
_EAN_RE = re.compile(r"(?<!\d)\d(?:[ \t]?\d){12}(?!\d)")

_LOCAL_CATALOG: dict[str, BarcodeCatalogEntry] = {
    "8682214709058": BarcodeCatalogEntry(
        barcode="8682214709058",
        product_name="Mis Çikolatalı Hazır Puding",
        category="Tatlı & Sütlü",
        quantity_hint="100",
        unit_hint="g",
    ),
}


def _try_import(name: str) -> Any | None:
    try:
        return import_module(name)
    except Exception:
        return None


def normalize_barcode(raw: str) -> str:
    return re.sub(r"\D+", "", raw)


def has_valid_ean13_checksum(code: str) -> bool:
    if len(code) != 13 or not code.isdigit():
        return False
    total = sum(int(ch) * (3 if idx % 2 else 1) for idx, ch in enumerate(code[:12]))
    return (10 - total % 10) % 10 == int(code[12])


def extract_barcodes_from_text(text: str) -> tuple[str, ...]:
    """OCR metnindeki EAN-13 kodları; kontrol hanesi tutmayanlar yanlış okuma sayılır."""
    found: list[str] = []
    for match in _EAN_RE.finditer(text):
        code = normalize_barcode(match.group(0))
        if has_valid_ean13_checksum(code) and code not in found:
            found.append(code)
    return tuple(found)


def extract_barcodes_from_image(image_path: Path) -> tuple[str, ...]:
    if not image_path.exists():
        return ()

    codes: list[str] = []
    pyzbar = _try_import("pyzbar.pyzbar")
    cv2 = _try_import("cv2")
    np = _try_import("numpy")

    if pyzbar is not None and cv2 is not None and np is not None:
        try:
            data = np.fromfile(str(image_path), dtype=np.uint8)
            img = cv2.imdecode(data, cv2.IMREAD_GRAYSCALE)
            if img is not None:
                for item in pyzbar.decode(img):
                    raw_val = getattr(item, "data", b"")
                    code = normalize_barcode(
                        raw_val.decode("utf-8", errors="ignore")
                        if isinstance(raw_val, (bytes, bytearray))
                        else str(raw_val)
                    )
                    if code and code not in codes:
                        codes.append(code)
        except Exception:
            pass

    if not codes and cv2 is not None and np is not None:
        detector_cls = getattr(getattr(cv2, "barcode", None), "BarcodeDetector", None)
        if detector_cls is not None:
            try:
                data = np.fromfile(str(image_path), dtype=np.uint8)
                img = cv2.imdecode(data, cv2.IMREAD_COLOR)
                if img is not None:
                    detector = detector_cls()
                    ok, decoded_info, _, _ = detector.detectAndDecodeMulti(img)
                    if ok and decoded_info:
                        for raw_val in decoded_info:
                            code = normalize_barcode(str(raw_val))
                            if code and code not in codes:
                                codes.append(code)
            except Exception:
                pass

    return tuple(codes)


_CATALOG_FILE = Path("data/barcode_catalog.json")


def load_persisted_catalog() -> dict[str, BarcodeCatalogEntry]:
    merged = dict(_LOCAL_CATALOG)
    if not _CATALOG_FILE.exists():
        return merged
    try:
        raw = json.loads(_CATALOG_FILE.read_text(encoding="utf-8"))
    except Exception:
        return merged
    if not isinstance(raw, dict):
        return merged
    for code, item in raw.items():
        if not isinstance(item, dict):
            continue
        norm = normalize_barcode(str(code))
        name = str(item.get("product_name", "")).strip()
        if not norm or not name:
            continue
        merged[norm] = BarcodeCatalogEntry(
            barcode=norm,
            product_name=name,
            category=str(item.get("category", "Genel Mutfak")).strip() or "Genel Mutfak",
            quantity_hint=str(item.get("quantity_hint", "1.0")).strip() or "1.0",
            unit_hint=str(item.get("unit_hint", "adet")).strip() or "adet",
        )
    return merged


def save_catalog_entry(entry: BarcodeCatalogEntry) -> None:
    norm = normalize_barcode(entry.barcode)
    if len(norm) not in (8, 12, 13, 14) or not entry.product_name.strip():
        return
    _CATALOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    current: dict[str, dict[str, str]] = {}
    if _CATALOG_FILE.exists():
        try:
            loaded = json.loads(_CATALOG_FILE.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                current = {str(k): dict(v) for k, v in loaded.items() if isinstance(v, dict)}
        except Exception:
            current = {}
    current[norm] = {
        "product_name": entry.product_name.strip(),
        "category": entry.category.strip() or "Genel Mutfak",
        "quantity_hint": entry.quantity_hint.strip() or "1.0",
        "unit_hint": entry.unit_hint.strip() or "adet",
    }
    _CATALOG_FILE.write_text(
        json.dumps(current, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def lookup_barcode(
    image_paths: tuple[Path, ...],
    ocr_text: str = "",
) -> BarcodeLookupResult:
    codes: list[str] = []
    source = "none"

    for path in image_paths:
        for code in extract_barcodes_from_image(path):
            if code not in codes:
                codes.append(code)
                source = "image_decoder"

    for code in extract_barcodes_from_text(ocr_text):
        if code not in codes:
            codes.append(code)
            if source == "none":
                source = "ocr_ean"

    entry: BarcodeCatalogEntry | None = None
    catalog = load_persisted_catalog()
    for code in codes:
        if code in catalog:
            entry = catalog[code]
            break

    return BarcodeLookupResult(codes=tuple(codes), entry=entry, source=source)