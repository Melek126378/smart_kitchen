from collections.abc import Callable
from decimal import Decimal

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.ui.art import Figure, figure_for_product
from app.ui.shopping_service import ShoppingRow


def _card(title: str, hint: str) -> tuple[QFrame, QVBoxLayout]:
    card = QFrame()
    card.setObjectName("Card")
    lay = QVBoxLayout(card)
    lay.setContentsMargins(18, 16, 18, 16)
    lay.setSpacing(8)
    heading = QLabel(title)
    heading.setObjectName("SectionTitle")
    note = QLabel(hint)
    note.setObjectName("MutedHint")
    note.setWordWrap(True)
    lay.addWidget(heading)
    lay.addWidget(note)
    return card, lay


class ShoppingView(QWidget):
    def __init__(
        self,
        on_add: Callable[[str, Decimal, str], bool],
        on_bought: Callable[[ShoppingRow], None],
        on_remove: Callable[[ShoppingRow], None],
        on_copy: Callable[[], None],
    ) -> None:
        super().__init__()
        self._on_add = on_add
        self._on_bought = on_bought
        self._on_remove = on_remove
        self._content: QWidget | None = None
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(12)

        card, lay = _card("Listeye ekle", "Aynı ürünü yeniden eklerseniz miktarı artar.")
        row = QHBoxLayout()
        row.setSpacing(8)
        self.inp_name = QLineEdit()
        self.inp_name.setPlaceholderText("Ne alınacak?")
        self.inp_name.setMaxLength(120)
        self.inp_name.returnPressed.connect(self.submit)
        self.inp_quantity = QDoubleSpinBox()
        self.inp_quantity.setRange(0.1, 9999.0)
        self.inp_quantity.setValue(1.0)
        self.inp_unit = QComboBox()
        self.inp_unit.addItems(["adet", "g", "kg", "ml", "l"])
        add = QPushButton("Ekle")
        add.setProperty("tone", "primary")
        add.clicked.connect(self.submit)
        self.btn_copy = QPushButton("Listeyi Kopyala")
        self.btn_copy.setToolTip("Mesaj olarak göndermek için panoya kopyalar")
        self.btn_copy.clicked.connect(on_copy)
        row.addWidget(self.inp_name, stretch=1)
        row.addWidget(self.inp_quantity)
        row.addWidget(self.inp_unit)
        row.addWidget(add)
        row.addWidget(self.btn_copy)
        lay.addLayout(row)
        self._lay.addWidget(card)

    def submit(self) -> None:
        name = self.inp_name.text().strip()
        if not name:
            self.inp_name.setFocus()
            return
        quantity = Decimal(str(round(self.inp_quantity.value(), 2)))
        if self._on_add(name, quantity, self.inp_unit.currentText()):
            self.inp_name.clear()
            self.inp_quantity.setValue(1.0)

    def show_items(self, rows: list[ShoppingRow], suggestions: list[str]) -> None:
        self.btn_copy.setEnabled(bool(rows))
        self.btn_copy.setText("Listeyi Kopyala")
        if self._content is not None:
            self._lay.removeWidget(self._content)
            self._content.hide()
            self._content.deleteLater()
        self._content = QWidget()
        lay = QVBoxLayout(self._content)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        lay.addWidget(self._list_card(rows))
        if suggestions:
            lay.addWidget(self._suggestion_card(suggestions))
        self._lay.addWidget(self._content)

    def _list_card(self, rows: list[ShoppingRow]) -> QFrame:
        title = f"Alınacaklar ({len(rows)})" if rows else "Alınacaklar"
        card, lay = _card(title, "Aldığınızda dolaba eklemek için \"Aldım\" deyin.")
        if not rows:
            empty = QLabel("Liste boş. Tariflerdeki eksikleri de buraya ekleyebilirsiniz.")
            empty.setObjectName("EmptyState")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(empty)
        for item in rows:
            line = QHBoxLayout()
            line.setSpacing(12)
            name = QLabel(item.name)
            name.setObjectName("CardName")
            name.setWordWrap(True)
            bought = QPushButton("Aldım")
            bought.setProperty("tone", "primary")
            bought.setProperty("compact", "true")
            bought.setMinimumWidth(76)
            bought.clicked.connect(lambda _checked=False, i=item: self._on_bought(i))
            remove = QPushButton("Sil")
            remove.setProperty("link", "true")
            remove.clicked.connect(lambda _checked=False, i=item: self._on_remove(i))
            line.addWidget(Figure(figure_for_product(item.name), 36))
            line.addWidget(name, stretch=1)
            line.addWidget(QLabel(item.amount_text))
            line.addWidget(bought)
            line.addWidget(remove)
            lay.addLayout(line)
        return card

    def _suggestion_card(self, names: list[str]) -> QFrame:
        card, lay = _card("Bunlar bitti", "Yeniden almak istediğinize dokunun.")
        grid = QGridLayout()
        grid.setSpacing(8)
        grid.setColumnStretch(3, 1)
        for index, name in enumerate(names):
            button = QPushButton(f"+ {name}")
            button.clicked.connect(
                lambda _checked=False, n=name: self._on_add(n, Decimal("1"), "adet")
            )
            grid.addWidget(button, index // 3, index % 3)
        lay.addLayout(grid)
        return card
