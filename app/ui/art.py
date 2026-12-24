"""Uygulamaya özgü mutfak çizimleri. Hepsi projede SVG olarak tutulur, dışarıdan resim alınmaz."""

import re
from functools import cache

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPaintEvent, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QWidget

from app.core.ingredients import fold_tr, tokens_for_product

# Her çizim 48x48 alandadır.
FIGURES: dict[str, str] = {
    "milk": """
<path d="M13 15l6-9h10l6 9v28H13z" fill="#8FB8D9"/>
<path d="M19 6h10l6 9H13z" fill="#6F9FC6"/>
<rect x="18" y="3" width="12" height="4" rx="1" fill="#FFFDF9"/>
<rect x="13" y="22" width="22" height="13" fill="#FFFDF9"/>
<path d="M24 24q5 5 0 9q-5-4 0-9z" fill="#8FB8D9"/>""",
    "sack": """
<path d="M10 14q14-7 28 0l3 28q-17 6-34 0z" fill="#E3CDA4"/>
<path d="M12 14q12-6 24 0l-2-7q-10 4-20 0z" fill="#CDB282"/>
<path d="M12 14q12-5 24 0" fill="none" stroke="#854F0B" stroke-width="2.5" stroke-linecap="round"/>
<ellipse cx="24" cy="29" rx="10" ry="8" fill="#FFFDF9"/>
<path d="M19 27l2 3M24 25l1 4M28 28l-2 3M22 32l2 1" stroke="#CDB282" stroke-width="2.2"
 stroke-linecap="round"/>""",
    "ketchup": """
<path d="M21 2h6l1 7h-8z" fill="#FFFDF9" stroke="#9E3B33" stroke-width="1.5"/>
<path d="M17 10h14l4 9v24q-11 4-22 0V19z" fill="#C8402F"/>
<path d="M13 23h22v13H13z" fill="#FBE3B6"/>
<circle cx="24" cy="30" r="4.5" fill="#D85A30"/>
<path d="M21 26q3-3 6 0" fill="none" stroke="#3E634D" stroke-width="2" stroke-linecap="round"/>""",
    "egg": """
<path d="M17 9c7 0 11 11 11 18a11 11 0 0 1-22 0C6 20 10 9 17 9z" fill="#F3DDB8"/>
<path d="M32 13c6 0 10 9 10 16a10 10 0 0 1-20 0c0-7 4-16 10-16z" fill="#E8BE8A"/>
<path d="M4 31h40l-4 11H8z" fill="#9DB5A5"/>
<path d="M14 31v11M24 31v11M34 31v11" stroke="#7E9A88" stroke-width="1.5"/>""",
    "cheese": """
<path d="M4 26L36 10q8 4 8 14v2z" fill="#F7D57E"/>
<path d="M4 26h40v15H4z" fill="#E9A23B"/>
<circle cx="14" cy="34" r="3.5" fill="#C98524"/>
<circle cx="29" cy="32" r="2.5" fill="#C98524"/>
<circle cx="36" cy="37" r="2" fill="#C98524"/>
<circle cx="32" cy="20" r="2" fill="#E9A23B"/>""",
    "yogurt": """
<path d="M8 16h32l-4 26q-12 4-24 0z" fill="#FFFDF9" stroke="#9DB5A5" stroke-width="1.5"/>
<path d="M9.500 24h29l-1.600 10q-13 3-25.800 0z" fill="#8FB8D9"/>
<rect x="5" y="10" width="38" height="7" rx="3" fill="#3E634D"/>""",
    "butter": """
<path d="M8 24l6-9h26l-4 9z" fill="#FBE7A6"/>
<path d="M8 24h28v11H8z" fill="#F2C94C"/>
<path d="M36 24l4-9v11l-4 9z" fill="#D9A92E"/>
<rect x="3" y="35" width="42" height="5" rx="2.500" fill="#9DB5A5"/>""",
    "bread": """
<path d="M6 22q-2-12 18-12t18 12q0 4-4 5v13H10V27q-4-1-4-5z" fill="#C98A4B"/>
<path d="M10 22q0-8 14-8t14 8q0 2-3 3v12H13V25q-3-1-3-3z" fill="#F0CD9A"/>
<path d="M20 21l4 4M27 20l4 4" stroke="#C98A4B" stroke-width="2.200" stroke-linecap="round"/>""",
    "meat": """
<path d="M8 20q6-13 20-10t14 15q-3 13-17 14T7 30q-1-5 1-10z" fill="#B8463C"/>
<path d="M12 21q5-9 15-7t11 11q-3 9-13 10t-14-7q-1-4 1-7z" fill="#E08A7D"/>
<circle cx="20" cy="24" r="4.500" fill="#FFFDF9"/>
<path d="M29 20q4 3 2 8" fill="none" stroke="#F6D9D5" stroke-width="2.500"
 stroke-linecap="round"/>""",
    "chicken": """
<path d="M26 7q15 1 15 15T25 36q-6 1-9-3t0-11Q17 8 26 7z" fill="#D98C45"/>
<path d="M27 12q8 1 9 8" fill="none" stroke="#F0B77A" stroke-width="2.500" stroke-linecap="round"/>
<path d="M18 31l-8 7" stroke="#E3CDA4" stroke-width="5" stroke-linecap="round"/>
<circle cx="7.500" cy="36.500" r="3.500" fill="#E3CDA4"/>
<circle cx="11" cy="41" r="3.500" fill="#E3CDA4"/>""",
    "fish": """
<path d="M4 25Q16 9 33 23l10-8q-3 10 0 20l-10-8Q16 41 4 25z" fill="#6F9FC6"/>
<path d="M8 27q12 10 25 0Q16 41 4 25z" fill="#BFD8EA"/>
<circle cx="12" cy="23" r="2" fill="#26382C"/>
<path d="M20 19q4 6 0 12" fill="none" stroke="#4F7FA6" stroke-width="2" stroke-linecap="round"/>""",
    "tomato": """
<path d="M24 14c13-5 20 3 19 13S34 43 24 43 6 37 5 27s6-18 19-13z" fill="#D85A30"/>
<path d="M12 24q1-5 6-6" fill="none" stroke="#F0997B" stroke-width="3" stroke-linecap="round"/>
<path d="M24 15l-9-3 8-1-1-6 4 5 7-3-4 6 6 3z" fill="#4E7D3A"/>""",
    "onion": """
<path d="M24 12c4 6 17 8 17 19 0 8-8 12-17 12S7 39 7 31c0-11 13-13 17-19z" fill="#D9A066"/>
<path d="M24 13c-3 9-9 17-4 30M24 13c3 9 9 17 4 30" fill="none" stroke="#B87A3D" stroke-width="2"/>
<path d="M24 14q-4-5-3-10M24 14q3-5 5-9" fill="none" stroke="#6E9B4B" stroke-width="2.500"
 stroke-linecap="round"/>""",
    "pepper": """
<path d="M24 14c12-6 18 3 16 12-1 9-6 16-9 16s-4-2-7-2-4 2-7 2-8-7-9-16C6 17 12 8 24 14z"
 fill="#5C9444"/>
<path d="M17 18q-4 9 1 19M31 18q4 9-1 19" fill="none" stroke="#417031" stroke-width="2"/>
<path d="M24 14q-1-6 5-9" fill="none" stroke="#3B6D11" stroke-width="4" stroke-linecap="round"/>""",
    "potato": """
<path d="M9 20Q15 7 29 10t13 18-15 13T8 34q-3-7 1-14z" fill="#C99A5B"/>
<circle cx="19" cy="19" r="1.600" fill="#96692F"/>
<circle cx="32" cy="17" r="1.200" fill="#96692F"/>
<circle cx="35" cy="29" r="1.600" fill="#96692F"/>
<circle cx="25" cy="36" r="1.400" fill="#96692F"/>
<circle cx="14" cy="30" r="1.200" fill="#96692F"/>
<path d="M15 14q6-4 13-1" fill="none" stroke="#E0BA84" stroke-width="2.500"
 stroke-linecap="round"/>""",
    "greens": """
<path d="M21 43q2-14 3-22" fill="none" stroke="#3B6D11" stroke-width="3" stroke-linecap="round"/>
<circle cx="16" cy="19" r="9" fill="#6E9B4B"/>
<circle cx="31" cy="17" r="10" fill="#5C9444"/>
<circle cx="24" cy="11" r="7" fill="#86B45F"/>
<path d="M17 33h13" stroke="#E9A23B" stroke-width="4" stroke-linecap="round"/>""",
    "lemon": """
<path d="M5 25q4-1 6-6 6-8 16-8t14 9q0 4 3 7-4 1-6 5-5 8-15 8T9 31q-1-4-4-6z" fill="#F2C94C"/>
<path d="M15 24q3-7 10-7" fill="none" stroke="#FBE7A6" stroke-width="3" stroke-linecap="round"/>
<path d="M30 11q3-7 11-6-2 7-11 6z" fill="#5C9444"/>""",
    "pasta": """
<path d="M14 5l3 24M20 3l1 26M26 3v26M32 4l-3 25M37 7l-6 22" stroke="#EBC36B" stroke-width="3"
 stroke-linecap="round"/>
<path d="M8 26h32l-3 14q-13 6-26 0z" fill="#3E634D"/>
<path d="M9 31h30" stroke="#DCE8DF" stroke-width="2.500"/>""",
    "apple": """
<path d="M24 15c11-6 19 2 18 13S33 44 28 43q-4-1.500-8 0C15 44 7 39 6 28S13 9 24 15z"
 fill="#C8402F"/>
<path d="M12 25q1-5 6-6" fill="none" stroke="#E98A7D" stroke-width="3" stroke-linecap="round"/>
<path d="M24 15q-1-6 2-10" fill="none" stroke="#854F0B" stroke-width="3" stroke-linecap="round"/>
<path d="M27 9q5-6 11-3-3 7-11 3z" fill="#5C9444"/>""",
    "orange": """
<circle cx="24" cy="27" r="17" fill="#EE9336"/>
<path d="M13 24q2-7 9-8" fill="none" stroke="#F8C486" stroke-width="3" stroke-linecap="round"/>
<path d="M24 11q4-7 12-6-2 8-12 6z" fill="#5C9444"/>
<circle cx="24" cy="12" r="2" fill="#417031"/>""",
    "banana": """
<path d="M9 10q3 22 28 22l6-3q1 4-3 7-15 9-27-3T6 11z" fill="#F2C94C"/>
<path d="M9 10q3 22 28 22" fill="none" stroke="#D9A92E" stroke-width="2"/>
<path d="M5 6h5v6H5z" fill="#854F0B"/>""",
    "carrot": """
<path d="M14 15q9-6 17 3Q24 36 7 43 6 24 14 15z" fill="#EE8434"/>
<path d="M13 25l6 3M19 19l6 4M11 33l5 2" stroke="#C9631C" stroke-width="2" stroke-linecap="round"/>
<path d="M28 16q-1-8 4-12M29 17q4-7 11-8M30 19q6-3 12 0" fill="none" stroke="#5C9444"
 stroke-width="3.500" stroke-linecap="round"/>""",
    "eggplant": """
<path d="M31 14q9 8 3 19T14 43 7 27q4-6 11-7t13-6z" fill="#5B3A6B"/>
<path d="M13 29q3-5 9-6" fill="none" stroke="#8E6BA0" stroke-width="3" stroke-linecap="round"/>
<path d="M24 14q4-6 12-5 2 8-2 12-3-5-10-7z" fill="#5C9444"/>
<path d="M35 10l6-6" stroke="#417031" stroke-width="4" stroke-linecap="round"/>""",
    "mushroom": """
<path d="M18 26h12l2 15q-8 4-16 0z" fill="#F0E2C8"/>
<path d="M5 27Q5 8 24 8t19 19q-19 6-38 0z" fill="#B98A5E"/>
<circle cx="17" cy="18" r="3" fill="#E3CDA4"/>
<circle cx="29" cy="15" r="2.500" fill="#E3CDA4"/>
<circle cx="34" cy="23" r="2" fill="#E3CDA4"/>""",
    "bottle": """
<rect x="20" y="3" width="8" height="6" rx="1.500" fill="#3E634D"/>
<path d="M20 10h8v6q6 4 6 11v12q0 4-4 4H18q-4 0-4-4V27q0-7 6-11z" fill="#CFE0D5"/>
<path d="M14 25h20v14q0 4-4 4H18q-4 0-4-4z" fill="#D9B441"/>
<path d="M24 28q5 6 0 9-5-3 0-9z" fill="#FFFDF9"/>""",
    "cup": """
<path d="M17 12q-3-4 0-8M25 12q-3-4 0-8" fill="none" stroke="#C9C0AE" stroke-width="2.500"
 stroke-linecap="round"/>
<path d="M34 21h4q5 0 5 5.500T36 32h-3" fill="none" stroke="#C46D3B" stroke-width="3.500"/>
<path d="M7 17h28v12q0 9-9 9H16q-9 0-9-9z" fill="#C46D3B"/>
<ellipse cx="21" cy="18" rx="12" ry="3" fill="#5E3A1E"/>
<rect x="5" y="40" width="32" height="4" rx="2" fill="#9DB5A5"/>""",
    "nuts": """
<path d="M17 11q12 0 13 14T17 42Q4 39 4 25t13-14z" fill="#C98A4B"/>
<path d="M17 12v29M10 18q4 4 0 9 4 4 1 9M24 18q-4 4 0 9-4 4-1 9" fill="none" stroke="#96602C"
 stroke-width="2" stroke-linecap="round"/>
<path d="M35 20q9 4 8 13-1 8-8 9-8-1-8-9 0-9 8-13z" fill="#E3B872"/>
<path d="M28 30q7-5 14 0" fill="none" stroke="#B87A3D" stroke-width="2.500"
 stroke-linecap="round"/>""",
    "jar": """
<rect x="13" y="5" width="22" height="8" rx="2" fill="#C46D3B"/>
<path d="M12 15h24q4 3 4 8v14q0 6-6 6H14q-6 0-6-6V23q0-5 4-8z" fill="#CFE0D5"/>
<path d="M8 26h32v11q0 6-6 6H14q-6 0-6-6z" fill="#E9A23B"/>
<rect x="15" y="24" width="18" height="11" rx="2" fill="#FFFDF9"/>
<path d="M19 28h10M19 31.500h6" stroke="#9DB5A5" stroke-width="1.800" stroke-linecap="round"/>""",
    "pot": """
<path d="M16 13q-4-4 0-9M24 13q-4-4 0-9M32 13q-4-4 0-9" fill="none" stroke="#C9D8CE"
 stroke-width="2.500" stroke-linecap="round"/>
<path d="M2 26h6M40 26h6" stroke="#C98524" stroke-width="4" stroke-linecap="round"/>
<path d="M8 21h32v13q0 9-9 9H17q-9 0-9-9z" fill="#E9A23B"/>
<rect x="5" y="17" width="38" height="6" rx="3" fill="#F6D9A8"/>""",
    "basket": """
<path d="M13 21L20 7M35 21L28 7" stroke="#854F0B" stroke-width="3" stroke-linecap="round"/>
<circle cx="18" cy="17" r="6" fill="#D85A30"/>
<circle cx="30" cy="16" r="6" fill="#6E9B4B"/>
<path d="M6 21h36l-4 21H10z" fill="#E3B872"/>
<rect x="4" y="19" width="40" height="6" rx="3" fill="#C98A4B"/>
<path d="M17 28l1 10M24 28v10M31 28l-1 10" stroke="#C98A4B" stroke-width="2.500"
 stroke-linecap="round"/>""",
    "receipt": """
<path d="M10 5h28v38l-4.700-4-4.700 4-4.600-4-4.600 4-4.700-4-4.700 4z" fill="#FFFDF9"
 stroke="#9DB5A5" stroke-width="1.500" stroke-linejoin="round"/>
<path d="M16 14h16M16 20h10" stroke="#C9C0AE" stroke-width="2.500" stroke-linecap="round"/>
<circle cx="34" cy="31" r="10" fill="#E9A23B"/>
<circle cx="34" cy="31" r="6.500" fill="none" stroke="#FBE7A6" stroke-width="2"/>""",
    "nav_spending": """
<path d="M11 6h26v36l-5-4-4 4-4-4-4 4-4-4-5 4zM18 16h12M18 24h12" fill="none"
 stroke="#E6EEE8" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>""",
    "nav_menu": """
<path d="M10 9h28v32H10zM10 18h28M17 5v7M31 5v7M17 26h14M17 33h8" fill="none"
 stroke="#E6EEE8" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>""",
    "nav_shopping": """
<path d="M7 20h34l-4 21H11zM16 20l5-12M32 20L27 8M20 27v7M28 27v7" fill="none"
 stroke="#E6EEE8" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>""",
    "nav_fridge": """
<rect x="12" y="4" width="24" height="38" rx="4" fill="none" stroke="#E6EEE8" stroke-width="3"/>
<path d="M12 18h24M18 10v4M18 24v7" stroke="#E6EEE8" stroke-width="3" stroke-linecap="round"/>""",
    "nav_camera": """
<path d="M6 15h9l3-6h12l3 6h9v24H6z" fill="none" stroke="#E6EEE8" stroke-width="3"
 stroke-linejoin="round"/>
<circle cx="24" cy="26" r="7" fill="none" stroke="#E6EEE8" stroke-width="3"/>""",
    "nav_recipes": """
<path d="M9 24h30v9q0 7-7 7H16q-7 0-7-7zM5 24h38M18 16q-3-4 0-8M26 16q-3-4 0-8" fill="none"
 stroke="#E6EEE8" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>""",
    "nav_summary": """
<path d="M7 41h34M13 34V24M24 34V9M35 34V17" fill="none" stroke="#E6EEE8" stroke-width="4"
 stroke-linecap="round"/>""",
    "nav_settings": """
<path d="M6 14h20M38 14h4M6 34h4M22 34h20" stroke="#E6EEE8" stroke-width="3"
 stroke-linecap="round"/>
<circle cx="32" cy="14" r="5" fill="none" stroke="#E6EEE8" stroke-width="3"/>
<circle cx="16" cy="34" r="5" fill="none" stroke="#E6EEE8" stroke-width="3"/>""",
}

_FRIDGE_SIZE = (150, 170)
_FRIDGE_SVG = """
<rect x="16" y="160" width="12" height="7" fill="#26382C"/>
<rect x="76" y="160" width="12" height="7" fill="#26382C"/>
<rect x="8" y="4" width="92" height="158" rx="11" fill="#3E634D"/>
<rect x="14" y="10" width="80" height="146" rx="6" fill="#FFFDF9"/>
<path d="M14 58h80M14 106h80" stroke="#B9CCBF" stroke-width="4"/>
<path d="M100 10l40 12v136l-40-4z" fill="#A9C2B2" stroke="#3E634D" stroke-width="4"
 stroke-linejoin="round"/>
<path d="M106 62l28 5M106 108l28 3" stroke="#DCE8DF" stroke-width="4" stroke-linecap="round"/>
<path d="M107 44l6 1v14l-6-1zM117 47l6 1v14l-6-1z" fill="#E9A23B"/>
<path d="M109 90l8 1v17l-8-1zM121 95l7 1v14l-7-1z" fill="#D85A30"/>"""
# Raflardaki ürün yerleri: (x, y, boyut)
_SHELF_SLOTS = (
    (17, 19, 37),
    (54, 19, 37),
    (17, 67, 37),
    (54, 67, 37),
    (17, 115, 37),
    (54, 115, 37),
)

_TOKEN_FIGURES: dict[str, str] = {
    "milk": "milk",
    "cream": "milk",
    "yogurt": "yogurt",
    "cheese": "cheese",
    "butter": "butter",
    "eggs": "egg",
    "rice": "sack",
    "bulgur": "sack",
    "lentil": "sack",
    "chickpea": "sack",
    "beans": "sack",
    "flour": "sack",
    "special_flour": "sack",
    "corn": "jar",
    "pasta": "pasta",
    "bread": "bread",
    "minced_meat": "meat",
    "chicken": "chicken",
    "fish": "fish",
    "tomato": "tomato",
    "tomato_paste": "jar",
    "ketchup": "ketchup",
    "onion": "onion",
    "garlic": "onion",
    "pepper": "pepper",
    "potato": "potato",
    "cucumber": "greens",
    "parsley": "greens",
    "lemon": "lemon",
    "tofu": "cheese",
}


# Tarif malzemesi olmayan ürünler adındaki kelimeye göre çizilir
_WORD_FIGURES: dict[str, str] = {
    word: figure
    for figure, words in {
        "apple": "elma armut nar ayva",
        "orange": "portakal mandalina greyfurt seftali kayisi",
        "banana": "muz",
        "carrot": "havuc",
        "eggplant": "patlican",
        "mushroom": "mantar",
        "greens": "ispanak marul brokoli karnabahar pirasa kabak kivi avokado fasulye lahana",
        "meat": "kusbasi kofte koftesi sucuk salam sosis pastirma",
        "chicken": "hindi",
        "fish": "balik baligi",
        "milk": "ayran kefir",
        "bottle": "yagi zeytinyagi sirke sirkesi sosu eksisi suyu",
        "cup": "cay kahve kahvesi",
        "nuts": "ceviz findik fistigi fistik badem kaju",
        "sack": "seker tuz yulaf barbunya galeta irmik",
    }.items()
    for word in words.split()
}


def figure_for_token(token: str) -> str:
    return _TOKEN_FIGURES.get(token, "jar")


def figure_for_product(product_name: str) -> str:
    """Ürünün türüne uygun çizimin adı; tanınmayan ürünlerde kavanoz."""
    tokens = sorted(tokens_for_product(product_name))
    if tokens:
        return figure_for_token(tokens[0])
    words = re.findall(r"[a-z0-9]+", fold_tr(product_name))
    if {"receli", "recel", "ezmesi"} & set(words) and "yulaf" not in words:
        return "jar"
    return next((_WORD_FIGURES[word] for word in words if word in _WORD_FIGURES), "jar")


def svg_document(body: str, width: int, height: int) -> bytes:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}">{body}</svg>'
    ).encode()


@cache
def _renderer(name: str) -> QSvgRenderer:
    if name == "fridge":
        return QSvgRenderer(QByteArray(svg_document(_FRIDGE_SVG, *_FRIDGE_SIZE)))
    return QSvgRenderer(QByteArray(svg_document(FIGURES[name], 48, 48)))


def figure_icon(name: str) -> QIcon:
    pixmap = QPixmap(96, 96)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    _renderer(name).render(painter, QRectF(0, 0, 96, 96))
    painter.end()
    return QIcon(pixmap)


class Figure(QWidget):
    """Tek bir çizimi ekran ölçeğinden bağımsız, net gösterir."""

    def __init__(self, name: str, size: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._name = name
        self.setFixedSize(QSize(size, size))

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        _renderer(self._name).render(painter, QRectF(self.rect()))
        painter.end()


class FridgeFigure(QWidget):
    """Raflarında dolaptaki ilk altı ürünün çizimi duran buzdolabı."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._figures: tuple[str, ...] = ()
        self.setFixedSize(QSize(*_FRIDGE_SIZE))

    def set_products(self, product_names: list[str]) -> None:
        self._figures = tuple(
            figure_for_product(name) for name in product_names[: len(_SHELF_SLOTS)]
        )
        self.setAccessibleName(f"Buzdolabı, {len(product_names)} ürün")
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        _renderer("fridge").render(painter, QRectF(self.rect()))
        for name, (x, y, size) in zip(self._figures, _SHELF_SLOTS, strict=False):
            _renderer(name).render(painter, QRectF(x, y, size, size))
        painter.end()
