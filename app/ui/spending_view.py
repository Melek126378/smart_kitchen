from collections.abc import Callable
from decimal import Decimal

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPaintEvent, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from app.ui.art import Figure, figure_for_product
from app.ui.spending_service import (
    MonthTotal,
    PurchaseRow,
    SpendingSummary,
    format_money,
    spending_sentence,
)

_ROWS_SHOWN = 8


class MonthBars(QWidget):
    """Altı ayın harcaması. Bu ay koyu, öncekiler açık; tutar her çubuğun üstünde yazar."""

    def __init__(self, months: tuple[MonthTotal, ...]) -> None:
        super().__init__()
        self._months = months
        self.setFixedHeight(230)
        parts = [f"{month.name} {format_money(month.total)}" for month in months]
        self.setAccessibleName("Aylık harcama: " + ", ".join(parts))

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        top, bottom = 28.0, float(self.height() - 30)
        slot = self.width() / len(self._months)
        bar_width = min(64.0, slot * 0.5)
        highest = max((float(month.total) for month in self._months), default=0.0) or 1.0

        for index, month in enumerate(self._months):
            is_current = index == len(self._months) - 1
            center = slot * (index + 0.5)
            height = (bottom - top) * float(month.total) / highest
            if month.total > 0:
                height = max(height, 4.0)
                shape = QPainterPath()
                left, right, peak = center - bar_width / 2, center + bar_width / 2, bottom - height
                radius = min(5.0, height)
                shape.moveTo(left, bottom)
                shape.lineTo(left, peak + radius)
                shape.quadTo(left, peak, left + radius, peak)
                shape.lineTo(right - radius, peak)
                shape.quadTo(right, peak, right, peak + radius)
                shape.lineTo(right, bottom)
                shape.closeSubpath()
                painter.fillPath(shape, QColor("#3E634D" if is_current else "#A9C2B2"))

            font = QFont(self.font())
            font.setBold(is_current)
            painter.setFont(font)
            painter.setPen(QColor("#26382C" if month.total > 0 else "#677368"))
            value = format_money(month.total, cents=False) if month.total > 0 else "kayıt yok"
            painter.drawText(
                QRectF(center - slot / 2, bottom - height - 26, slot, 22),
                Qt.AlignmentFlag.AlignCenter,
                value,
            )
            painter.setPen(QColor("#26382C" if is_current else "#5E6B60"))
            label = "Bu ay" if is_current else month.name
            painter.drawText(
                QRectF(center - slot / 2, bottom + 6, slot, 22), Qt.AlignmentFlag.AlignCenter, label
            )
        painter.setPen(QPen(QColor("#D4C9B6"), 1))
        painter.drawLine(0, int(bottom), self.width(), int(bottom))
        painter.end()


def _label(text: str, name: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName(name)
    label.setWordWrap(True)
    return label


def _card(title: str, hint: str) -> tuple[QFrame, QVBoxLayout]:
    card = QFrame()
    card.setObjectName("Card")
    lay = QVBoxLayout(card)
    lay.setContentsMargins(18, 16, 18, 16)
    lay.setSpacing(8)
    lay.addWidget(_label(title, "SectionTitle"))
    lay.addWidget(_label(hint, "MutedHint"))
    return card, lay


class SpendingView(QWidget):
    def __init__(self, on_price: Callable[[PurchaseRow], None]) -> None:
        super().__init__()
        self._on_price = on_price
        self._content: QWidget | None = None
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)

    def show_spending(self, summary: SpendingSummary) -> None:
        if self._content is not None:
            self._lay.removeWidget(self._content)
            self._content.hide()
            self._content.deleteLater()
        self._content = QWidget()
        lay = QVBoxLayout(self._content)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        tiles = QHBoxLayout()
        tiles.setSpacing(12)
        now, before = summary.months[-1], summary.months[-2]
        tiles.addWidget(self._tile("receipt", now.total, f"bu ay ({now.name})"), stretch=1)
        tiles.addWidget(self._tile("basket", before.total, f"geçen ay ({before.name})"), stretch=1)
        lay.addLayout(tiles)

        chart, chart_lay = _card("Aylara göre harcama", spending_sentence(summary))
        chart_lay.addWidget(MonthBars(summary.months))
        lay.addWidget(chart)

        if summary.unpriced:
            count = len(summary.unpriced)
            lay.addWidget(
                self._purchase_card(
                    f"Fiyatı girilmeyenler ({count})",
                    "Toplamlara dahil değiller. Fiyat girerseniz eklenirler.",
                    summary.unpriced,
                    "Fiyat Gir",
                )
            )
        columns = QHBoxLayout()
        columns.setSpacing(12)
        columns.addWidget(self._top_card(summary.top_products), stretch=1)
        columns.addWidget(
            self._purchase_card(
                "Bu ay alınanlar", "En yeni alış üstte.", summary.this_month, "Düzelt"
            ),
            stretch=1,
        )
        lay.addLayout(columns)
        self._lay.addWidget(self._content)

    @staticmethod
    def _tile(figure: str, total: Decimal, text: str) -> QFrame:
        tile = QFrame()
        tile.setObjectName("Card")
        row = QHBoxLayout(tile)
        row.setContentsMargins(18, 14, 18, 14)
        row.setSpacing(14)
        row.addWidget(Figure(figure, 48))
        words = QVBoxLayout()
        words.setSpacing(0)
        words.addWidget(_label(format_money(total), "StatValue"))
        words.addWidget(_label(text, "MutedHint"))
        row.addLayout(words, stretch=1)
        return tile

    @staticmethod
    def _top_card(products: tuple[tuple[str, Decimal], ...]) -> QFrame:
        card, lay = _card("En çok harcananlar", "Bu ayın ilk beş ürünü.")
        for name, total in products:
            row = QHBoxLayout()
            row.setSpacing(12)
            row.addWidget(Figure(figure_for_product(name), 34))
            row.addWidget(_label(name, "CardName"), stretch=1)
            row.addWidget(QLabel(format_money(total)))
            lay.addLayout(row)
        if not products:
            lay.addWidget(_label("Bu ay fiyatlı bir alış yok.", "MutedHint"))
        lay.addStretch()
        return card

    def _purchase_card(
        self, title: str, hint: str, rows: tuple[PurchaseRow, ...], action: str
    ) -> QFrame:
        card, lay = _card(title, hint)
        for item in rows[:_ROWS_SHOWN]:
            row = QHBoxLayout()
            row.setSpacing(12)
            row.addWidget(Figure(figure_for_product(item.name), 34))
            words = QVBoxLayout()
            words.setSpacing(0)
            words.addWidget(_label(item.name, "CardName"))
            words.addWidget(
                _label(f"{item.amount_text}, {item.day.strftime('%d.%m.%Y')}", "MutedHint")
            )
            row.addLayout(words, stretch=1)
            if item.price is not None:
                row.addWidget(QLabel(format_money(item.price)))
            button = QPushButton(action)
            button.setProperty("link", "true")
            button.clicked.connect(lambda _checked=False, i=item: self._on_price(i))
            row.addWidget(button)
            lay.addLayout(row)
        if len(rows) > _ROWS_SHOWN:
            lay.addWidget(_label(f"ve {len(rows) - _ROWS_SHOWN} alış daha", "MutedHint"))
        if not rows:
            lay.addWidget(_label("Henüz kayıt yok.", "MutedHint"))
        lay.addStretch()
        return card
