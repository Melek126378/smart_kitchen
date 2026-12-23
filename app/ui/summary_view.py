from datetime import date

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPaintEvent
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.core.ingredients import needs_cold
from app.ui.art import Figure, figure_for_product
from app.ui.dashboard_service import StockRow, expiry_status
from app.ui.summary_service import SUMMARY_DAYS, UsageSummary

_USED = "#3E634D"
_SPOILED = "#C46D3B"


def usage_sentence(usage: UsageSummary) -> str:
    total = usage.used_count + usage.spoiled_count
    if total == 0:
        return "Ürünleri \"Tüket\" veya \"Bozuldu\" olarak işaretledikçe burada özetlenecek."
    if usage.spoiled_count == 0:
        return "Hiçbir ürün bozulmadı. Böyle devam!"
    share = round(100 * usage.used_count / total)
    return f"Dolaptan düşülenlerin %{share} kadarı kullanıldı, kalanı bozuldu."


class RatioBar(QWidget):
    """Kullanılan ve bozulanı tek bir yatay çubukta gösterir."""

    def __init__(self, used: int, spoiled: int) -> None:
        super().__init__()
        self._used = used
        self._spoiled = spoiled
        self.setFixedHeight(26)
        self.setAccessibleName(f"{used} kullanım, {spoiled} bozulma")

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = QRectF(self.rect())
        shape = QPainterPath()
        shape.addRoundedRect(area, 13, 13)
        painter.setClipPath(shape)
        total = self._used + self._spoiled
        painter.fillRect(area, QColor("#EFE9DD"))
        if total:
            used_width = area.width() * self._used / total
            painter.fillRect(QRectF(0, 0, area.width(), area.height()), QColor(_SPOILED))
            painter.fillRect(QRectF(0, 0, used_width, area.height()), QColor(_USED))
            if self._used and self._spoiled:
                gap = QRectF(used_width - 1.5, 0, 3, area.height())
                painter.fillRect(gap, QColor("#FFFDF9"))
        painter.end()


def _label(text: str, name: str, *, wrap: bool = False) -> QLabel:
    label = QLabel(text)
    label.setObjectName(name)
    label.setWordWrap(wrap)
    return label


def _card(title: str, hint: str) -> tuple[QFrame, QVBoxLayout]:
    card = QFrame()
    card.setObjectName("Card")
    lay = QVBoxLayout(card)
    lay.setContentsMargins(18, 16, 18, 16)
    lay.setSpacing(8)
    lay.addWidget(_label(title, "SectionTitle"))
    lay.addWidget(_label(hint, "MutedHint", wrap=True))
    return card, lay


def _stat(figure: str, value: int, text: str) -> QFrame:
    tile = QFrame()
    tile.setObjectName("Card")
    row = QHBoxLayout(tile)
    row.setContentsMargins(18, 14, 18, 14)
    row.setSpacing(14)
    row.addWidget(Figure(figure, 48))
    words = QVBoxLayout()
    words.setSpacing(0)
    words.addWidget(_label(str(value), "StatValue"))
    words.addWidget(_label(text, "MutedHint", wrap=True))
    row.addLayout(words, stretch=1)
    return tile


def _product_line(name: str, note: str, level: str = "ok") -> QWidget:
    line = QWidget()
    row = QHBoxLayout(line)
    row.setContentsMargins(0, 2, 0, 2)
    row.setSpacing(12)
    row.addWidget(Figure(figure_for_product(name), 34))
    row.addWidget(_label(name, "CardName", wrap=True), stretch=1)
    badge = QLabel(note)
    badge.setProperty("chip", {"ok": "ok", "soon": "warn"}.get(level, "danger"))
    row.addWidget(badge)
    return line


class SummaryView(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._content: QWidget | None = None

    def show_summary(self, rows: list[StockRow], usage: UsageSummary, today: date) -> None:
        if self._content is not None:
            self._lay.removeWidget(self._content)
            self._content.hide()
            self._content.deleteLater()
        self._content = self._build(rows, usage, today)
        self._lay.addWidget(self._content)

    def _build(self, rows: list[StockRow], usage: UsageSummary, today: date) -> QWidget:
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        urgent = [row for row in rows if expiry_status(row.expires_on, today)[1] != "ok"]
        stats = QHBoxLayout()
        stats.setSpacing(12)
        stats.addWidget(_stat("jar", len(rows), "ürün dolapta"))
        stats.addWidget(_stat("milk", len(urgent), "ürünün tarihi geçti veya yaklaşıyor"))
        stats.addWidget(_stat("pot", usage.used_count, f"kullanım, son {SUMMARY_DAYS} gün"))
        lay.addLayout(stats)

        lay.addWidget(self._usage_card(usage))

        columns = QHBoxLayout()
        columns.setSpacing(12)
        columns.addWidget(self._next_card(rows, today), stretch=1)
        columns.addWidget(self._outage_card(rows), stretch=1)
        lay.addLayout(columns)
        return content

    @staticmethod
    def _usage_card(usage: UsageSummary) -> QFrame:
        card, lay = _card(f"Son {SUMMARY_DAYS} günde ne oldu?", usage_sentence(usage))
        if usage.used_count + usage.spoiled_count == 0:
            return card
        lay.addWidget(RatioBar(usage.used_count, usage.spoiled_count))
        legend = QHBoxLayout()
        for color, text in (
            (_USED, f"{usage.used_count} kez kullanıldı"),
            (_SPOILED, f"{usage.spoiled_count} kez bozuldu"),
        ):
            dot = QLabel()
            dot.setFixedSize(12, 12)
            dot.setStyleSheet(f"background:{color}; border-radius:6px;")
            legend.addWidget(dot)
            legend.addWidget(_label(text, "FieldLabel"))
            legend.addSpacing(16)
        legend.addStretch()
        lay.addLayout(legend)
        if usage.most_spoiled:
            lay.addSpacing(6)
            lay.addWidget(_label("En sık bozulanlar", "FieldLabel"))
            for name, count in usage.most_spoiled:
                lay.addWidget(_product_line(name, f"{count} kez", "soon"))
        return card

    @staticmethod
    def _next_card(rows: list[StockRow], today: date) -> QFrame:
        card, lay = _card("Önce bunları tüketin", "Tarihi en yakın ürünler.")
        dated = [row for row in rows if row.expires_on is not None][:4]
        for row in dated:
            lay.addWidget(_product_line(row.product_name, *expiry_status(row.expires_on, today)))
        if not dated:
            lay.addWidget(_label("Dolapta tarihli ürün yok.", "MutedHint"))
        lay.addStretch()
        return card

    @staticmethod
    def _outage_card(rows: list[StockRow]) -> QFrame:
        card, lay = _card(
            "Elektrik kesilirse",
            "Kapağı kapalı tutun. 4 saatten uzun kesintide soğuk ürünler bozulabilir.",
        )
        cold = [row for row in rows if needs_cold(row.product_name)]
        for row in cold[:4]:
            lay.addWidget(_product_line(row.product_name, "Soğuk kalmalı", "soon"))
        if len(cold) > 4:
            lay.addWidget(_label(f"ve {len(cold) - 4} ürün daha", "MutedHint"))
        if not cold:
            text = "Süt, et, yumurta gibi soğuk kalması gereken bir ürün görünmüyor."
            lay.addWidget(_label(text, "MutedHint", wrap=True))
        lay.addWidget(_label("Tanınmayan ürünlerde etikete bakın.", "MutedHint", wrap=True))
        lay.addStretch()
        return card
