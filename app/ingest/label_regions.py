"""Etiketin zor bölgelerini ayrıca okur: noktalı SKT baskısı ve "Net Miktar" alanı."""

import re
from collections import Counter
from datetime import date
from typing import Any

_LABEL_RE = re.compile(r"^\W*(?:te[tyr]{1,2}|ett|stt|skt+)\W*", re.IGNORECASE)
# Noktalı baskıda "/" işareti sık sık 1, 4 veya 7 sanılır.
_STAMP_DATE_RE = re.compile(r"(\d\d)[/.\-147](\d\d)[/.\-147](20\d\d)")
_NET_QTY_RE = re.compile(r"(\d{1,4}(?:[.,]\d{1,3})?)\s*(kg|gr|g|ml|lt|l)", re.IGNORECASE)
_DATE_CONFIG = "--oem 3 --psm 7 -c tessedit_char_whitelist=0123456789/.-"
_MIN_VOTES = 4
_EARLY_STOP = 12


def vote_date(readings: list[str], today: date) -> date | None:
    """Tarihi yalnızca okumaların açık çoğunluğu birleşiyorsa döndürür; aksi halde None."""
    votes: Counter[date] = Counter()
    for raw in readings:
        match = _STAMP_DATE_RE.fullmatch(re.sub(r"\s", "", raw).strip("./-"))
        if match is None:
            continue
        day, month, year = (int(part) for part in match.groups())
        if not today.year - 1 <= year <= today.year + 10:
            continue
        try:
            votes[date(year, month, day)] += 1
        except ValueError:
            continue
    ranked = votes.most_common(2)
    if not ranked or ranked[0][1] < _MIN_VOTES:
        return None
    if len(ranked) > 1 and ranked[0][1] < 2 * ranked[1][1]:
        return None
    return ranked[0][0]


def parse_net_quantity(readings: list[str]) -> str:
    """En az iki okumada aynı çıkan net miktar, ör. "1000 g"; yoksa boş metin."""
    votes: Counter[str] = Counter()
    for raw in readings:
        match = _NET_QTY_RE.search(raw)
        if match is not None:
            votes[f"{match.group(1)} {match.group(2).lower()}"] += 1
    ranked = votes.most_common(1)
    return ranked[0][0] if ranked and ranked[0][1] >= 2 else ""


def _resize(cv2: Any, img: Any, scale: float) -> Any:
    mode = cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC
    return cv2.resize(img, None, fx=scale, fy=scale, interpolation=mode)


def _words(tess: Any, img: Any, scale: float, psm: int) -> list[tuple[str, int, int, int, int]]:
    data = tess.image_to_data(
        img, lang="eng", config=f"--oem 3 --psm {psm}", output_type=tess.Output.DICT
    )
    boxes = zip(
        data["text"], data["left"], data["top"], data["width"], data["height"], strict=True
    )
    return [
        (str(text).strip(), int(x / scale), int(y / scale), int(w / scale), int(h / scale))
        for text, x, y, w, h in boxes
        if str(text).strip()
    ]


def _find_stamp_label(cv2: Any, tess: Any, flat: Any) -> tuple[int, int, int, int] | None:
    for target in (730, 1000):
        scale = target / min(flat.shape)
        small = _resize(cv2, cv2.GaussianBlur(flat, (5, 5), 0), scale)
        for psm in (6, 11):
            for text, x, y, w, h in _words(tess, small, scale, psm):
                match = _LABEL_RE.match(text)
                if match is None or h <= 0:
                    continue
                label_w = int(w * match.end() / len(text))
                if 1.5 * h <= label_w <= 7 * h:
                    return x, y, label_w, h
    return None


def read_stamped_date(cv2: Any, tess: Any, image: Any, today: date) -> date | None:
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    kernel = min(255, max(31, (min(gray.shape) // 20) | 1))
    # Renkli ve gölgeli zemini böler; kapak rengi ne olursa olsun yazı koyu kalır.
    flat = cv2.divide(gray, cv2.medianBlur(gray, kernel), scale=255)
    found = _find_stamp_label(cv2, tess, flat)
    if found is None:
        return None

    x, y, w, height = found
    left = max(0, int(x + w - 0.1 * height))
    crop = flat[
        max(0, int(y - 0.6 * height)) : int(y + 1.6 * height),
        left : min(flat.shape[1], left + int(13 * height)),
    ]
    rows, cols = crop.shape[:2]
    if rows < 5 or cols < 20:
        return None

    readings: list[str] = []
    for dot in (0.07, 0.12, 0.0):
        size = max(1, int(round(dot * height))) | 1
        joined = cv2.erode(crop, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size)))
        for blur in (0.08, 0.04):
            for angle in (-1.5, 0.0, 1.5):
                turn = cv2.getRotationMatrix2D((cols / 2, rows / 2), angle, 1)
                turned = cv2.warpAffine(
                    joined, turn, (cols, rows), borderMode=cv2.BORDER_REPLICATE
                )
                soft = cv2.GaussianBlur(turned, (0, 0), max(0.6, blur * height))
                for text_height in (28, 38):
                    line = _resize(cv2, soft, text_height / height)
                    line = cv2.normalize(line, None, 0, 255, cv2.NORM_MINMAX)
                    line = cv2.copyMakeBorder(
                        line, 12, 12, 12, 12, cv2.BORDER_CONSTANT, value=255
                    )
                    readings.append(
                        str(tess.image_to_string(line, lang="eng", config=_DATE_CONFIG))
                    )
        if len(readings) == _EARLY_STOP and not any(
            _STAMP_DATE_RE.search(item) for item in readings
        ):
            return None
    return vote_date(readings, today)


def read_net_quantity(cv2: Any, tess: Any, image: Any) -> str:
    scale = 1.6 if min(image.shape[:2]) < 1200 else 1.0
    green = image[:, :, 1]
    for text, x, y, w, h in _words(tess, _resize(cv2, green, scale), scale, 11):
        if "miktar" not in text.lower():
            continue
        crop = image[
            int(y + 0.9 * h) : int(y + 3.6 * h), max(0, int(x - 0.8 * w)) : int(x + 1.4 * w)
        ]
        if min(crop.shape[:2]) < 10:
            continue
        readings = [
            str(
                tess.image_to_string(
                    _resize(cv2, crop[:, :, channel], zoom), lang="eng", config="--oem 3 --psm 7"
                )
            )
            for channel in (0, 1)
            for zoom in (1.0, 2.0)
        ]
        quantity = parse_net_quantity(readings)
        if quantity:
            return quantity
    return ""
