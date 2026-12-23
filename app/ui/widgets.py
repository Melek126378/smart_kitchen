from collections.abc import Callable
from datetime import date

from PySide6.QtCore import Qt
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.core.ingredients import fold_tr
from app.ui.art import Figure, figure_for_product
from app.ui.dashboard_service import StockRow, expiry_status, freshness_percent
from app.ui.stock_entry_service import format_quantity


class ProductCard(QFrame):
    def __init__(
        self,
        stock: StockRow,
        today: date,
        on_consume: Callable[[StockRow], None],
        on_spoiled: Callable[[StockRow], None],
    ) -> None:
        super().__init__()
        self.setObjectName("ProductCard")
        self.search_key = fold_tr(stock.product_name)
        status, level = expiry_status(stock.expires_on, today)
        expires = stock.expires_on.strftime("%d.%m.%Y") if stock.expires_on else "-"
        self.setToolTip(
            f"{stock.product_name}\nSon tüketim: {expires}\nParti: {stock.lot_code or '-'}"
        )

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(6)

        top = QHBoxLayout()
        top.addWidget(Figure(figure_for_product(stock.product_name), 52))
        top.addStretch()
        quantity = QLabel(f"{format_quantity(stock.quantity)} {stock.unit}")
        quantity.setObjectName("CardQuantity")
        top.addWidget(quantity, alignment=Qt.AlignmentFlag.AlignTop)
        lay.addLayout(top)

        name = QLabel(stock.product_name)
        name.setObjectName("CardName")
        name.setWordWrap(True)
        name.setFixedHeight(40)
        name.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        lay.addWidget(name)

        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(freshness_percent(stock.expires_on, today))
        bar.setTextVisible(False)
        bar.setFixedHeight(6)
        bar.setProperty("level", level)
        lay.addWidget(bar)

        note = QLabel(status if stock.expires_on else "Tarih yok")
        note.setObjectName("CardStatus")
        note.setProperty("level", level)
        lay.addWidget(note)
        lay.addStretch()

        buttons = QHBoxLayout()
        buttons.setSpacing(6)
        consume = QPushButton("Tüket")
        consume.setProperty("tone", "primary")
        consume.setProperty("compact", "true")
        consume.clicked.connect(lambda: on_consume(stock))
        spoiled = QPushButton("Bozuldu")
        spoiled.setProperty("compact", "true")
        spoiled.clicked.connect(lambda: on_spoiled(stock))
        buttons.addWidget(consume, stretch=1)
        buttons.addWidget(spoiled, stretch=1)
        lay.addLayout(buttons)


class CardGrid(QWidget):
    """Kartları pencere genişliğine göre sütunlara böler."""

    MIN_CARD_WIDTH = 184
    CARD_HEIGHT = 232
    GAP = 12

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._cards: list[ProductCard] = []
        self._needle = ""

    @property
    def visible_count(self) -> int:
        return sum(1 for card in self._cards if self._needle in card.search_key)

    def set_cards(self, cards: list[ProductCard]) -> None:
        for old in self._cards:
            old.hide()
            old.deleteLater()
        self._cards = cards
        for card in cards:
            card.setParent(self)
        self._arrange()

    def set_filter(self, needle: str) -> None:
        self._needle = needle
        self._arrange()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._arrange()

    def _arrange(self) -> None:
        width = max(self.width(), self.MIN_CARD_WIDTH)
        columns = max(1, (width + self.GAP) // (self.MIN_CARD_WIDTH + self.GAP))
        card_width = (width - self.GAP * (columns - 1)) // columns
        position = 0
        for card in self._cards:
            matches = self._needle in card.search_key
            card.setVisible(matches)
            if not matches:
                continue
            row, column = divmod(position, columns)
            card.setGeometry(
                column * (card_width + self.GAP),
                row * (self.CARD_HEIGHT + self.GAP),
                card_width,
                self.CARD_HEIGHT,
            )
            position += 1
        rows = (position + columns - 1) // columns
        height = rows * (self.CARD_HEIGHT + self.GAP)
        if self.minimumHeight() != height or self.maximumHeight() != height:
            self.setFixedHeight(height)
