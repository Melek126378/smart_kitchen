from __future__ import annotations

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


_EAN_RE = re.compile(r"(?<!\d)(86[89]\d{10}|\d{13})(?!\d)")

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


def extract_barcodes_from_text(text: str) -> tuple[str, ...]:
    compact = re.sub(r"(?<=\d)\s+(?=\d)", "", text)
    found: list[str] = []
    for match in _EAN_RE.finditer(compact):
        code = normalize_barcode(match.group(1))
        if len(code) in (8, 12, 13, 14) and code not in found:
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
    for code in codes:
        if code in _LOCAL_CATALOG:
            entry = _LOCAL_CATALOG[code]
            break

    return BarcodeLookupResult(codes=tuple(codes), entry=entry, source=source)