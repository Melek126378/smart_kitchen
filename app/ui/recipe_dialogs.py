from collections.abc import Callable
from datetime import date
from decimal import Decimal

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.core.ingredients import ingredient_name
from app.recipes.details import scale_step
from app.recipes.engine import RankedRecipe
from app.recipes.ideas import recipe_detail
from app.ui.art import Figure, figure_for_token
from app.ui.cooking_service import IngredientPlan, plan_cooking
from app.ui.dashboard_service import StockRow
from app.ui.stock_entry_service import format_quantity

_STATUS = {
    "enough": ("Var", "ok"),
    "short": ("Yetmiyor", "warn"),
    "check": ("Miktarı kontrol edin", "warn"),
    "missing": ("Eksik", "danger"),
}


def _label(text: str, name: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName(name)
    label.setWordWrap(True)
    return label


class CookDialog(QDialog):
    """Pişirdikten sonra stoktan düşülecek miktarları onaylatır."""

    def __init__(self, plans: list[IngredientPlan], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Stoktan Düş")
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)
        lay.addWidget(_label("Ne kadar kullandınız?", "SectionTitle"))
        lay.addWidget(
            _label(
                "Önerilen miktarlar yaklaşıktır. Kullanmadığınız ürünü 0 yapın.", "MutedHint"
            )
        )

        self.spins: list[tuple[StockRow, QDoubleSpinBox]] = []
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(1, 1)
        uses = [(plan.token, use) for plan in plans for use in plan.uses]
        for index, (token, use) in enumerate(uses):
            stock = use.stock
            spin = QDoubleSpinBox()
            spin.setDecimals(3)
            spin.setRange(0.0, float(stock.quantity))
            spin.setValue(float(use.suggested))
            spin.setSuffix(f" {stock.unit}")
            note = f"Dolapta {format_quantity(stock.quantity)} {stock.unit}"
            if not use.exact:
                note += ". Birim çevrilemedi, miktarı siz girin."
            words = QVBoxLayout()
            words.setSpacing(0)
            words.addWidget(_label(stock.product_name, "CardName"))
            words.addWidget(_label(note, "MutedHint"))
            grid.addWidget(Figure(figure_for_token(token), 36), index, 0)
            grid.addLayout(words, index, 1)
            grid.addWidget(spin, index, 2)
            self.spins.append((stock, spin))
        lay.addLayout(grid)

        buttons = QHBoxLayout()
        cancel = QPushButton("Vazgeç")
        cancel.clicked.connect(self.reject)
        accept = QPushButton("Dolaptan Düş")
        accept.setProperty("tone", "primary")
        accept.clicked.connect(self.accept)
        buttons.addStretch()
        buttons.addWidget(cancel)
        buttons.addWidget(accept)
        lay.addLayout(buttons)

    def amounts(self) -> list[tuple[StockRow, Decimal]]:
        return [(stock, Decimal(str(round(spin.value(), 3)))) for stock, spin in self.spins]


class RecipeDialog(QDialog):
    """Tarifin kişi sayısına göre malzemeleri ve yapılışı."""

    def __init__(
        self,
        recipe: RankedRecipe,
        rows: list[StockRow],
        servings: int,
        parent: QWidget | None = None,
        *,
        on_shop: Callable[[list[tuple[str, Decimal, str]]], bool] | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(recipe.title)
        self.resize(660, 640)
        self._recipe = recipe
        self._rows = rows
        self._on_shop = on_shop
        self._shopped = False
        self.plans: list[IngredientPlan] = []
        detail = recipe_detail(recipe.recipe_id)
        self._steps = detail.steps
        self.step_labels: list[QLabel] = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)

        hero = QFrame()
        hero.setObjectName("Hero")
        top = QHBoxLayout(hero)
        top.setContentsMargins(20, 14, 20, 14)
        top.setSpacing(14)
        for token in list(detail.amounts)[:2]:
            top.addWidget(Figure(figure_for_token(token), 56))
        words = QVBoxLayout()
        words.setSpacing(2)
        words.addWidget(_label(recipe.title, "HeroTitle"))
        words.addWidget(_label(f"Yaklaşık {recipe.prep_minutes} dakika", "HeroText"))
        top.addLayout(words, stretch=1)
        top.addWidget(_label("Kişi", "FieldLabel"))
        self.spin_servings = QSpinBox()
        self.spin_servings.setRange(1, 12)
        self.spin_servings.setValue(servings)
        self.spin_servings.valueChanged.connect(lambda _value: self._show_ingredients())
        top.addWidget(self.spin_servings)
        lay.addWidget(hero)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        body = QWidget()
        body_lay = QVBoxLayout(body)
        body_lay.setContentsMargins(4, 0, 8, 0)
        body_lay.setSpacing(8)
        body_lay.addWidget(_label("Malzemeler", "SectionTitle"))
        self._ingredients = QVBoxLayout()
        self._ingredients.setSpacing(4)
        body_lay.addLayout(self._ingredients)
        body_lay.addWidget(_label(f"Evden: {detail.pantry}", "MutedHint"))
        body_lay.addSpacing(8)
        body_lay.addWidget(_label("Yapılışı", "SectionTitle"))
        for number, step in enumerate(detail.steps, start=1):
            line = QHBoxLayout()
            line.setSpacing(12)
            badge = QLabel(str(number))
            badge.setObjectName("StepNumber")
            badge.setFixedSize(28, 28)
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            line.addWidget(badge, alignment=Qt.AlignmentFlag.AlignTop)
            label = _label(step, "StepText")
            self.step_labels.append(label)
            line.addWidget(label, stretch=1)
            body_lay.addLayout(line)
        body_lay.addStretch()
        scroll.setWidget(body)
        lay.addWidget(scroll, stretch=1)

        buttons = QHBoxLayout()
        close = QPushButton("Kapat")
        close.clicked.connect(self.reject)
        self.btn_cooked = QPushButton("Pişirdim")
        self.btn_cooked.setProperty("tone", "primary")
        self.btn_cooked.clicked.connect(self.accept)
        self.btn_shop = QPushButton()
        self.btn_shop.clicked.connect(self._send_to_shopping)
        buttons.addWidget(self.btn_shop)
        buttons.addStretch()
        buttons.addWidget(close)
        buttons.addWidget(self.btn_cooked)
        lay.addLayout(buttons)
        self._list: QWidget | None = None
        self._show_ingredients()

    def _show_ingredients(self) -> None:
        self.plans = plan_cooking(
            self._recipe.recipe_id, self.spin_servings.value(), self._rows, date.today()
        )
        for label, step in zip(self.step_labels, self._steps, strict=True):
            label.setText(scale_step(step, self.spin_servings.value()))
        if self._list is not None:
            self._ingredients.removeWidget(self._list)
            self._list.hide()
            self._list.deleteLater()
        self._list = QWidget()
        lay = QVBoxLayout(self._list)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        for plan in self.plans:
            text, chip = _STATUS[plan.status]
            row = QHBoxLayout()
            row.setSpacing(12)
            row.addWidget(Figure(figure_for_token(plan.token), 32))
            row.addWidget(_label(ingredient_name(plan.token).capitalize(), "CardName"), stretch=1)
            row.addWidget(QLabel(plan.need_text))
            status = QLabel(text)
            status.setProperty("chip", chip)
            row.addWidget(status)
            lay.addLayout(row)
        self._ingredients.addWidget(self._list)
        self._update_shop_button()

    def shopping_items(self) -> list[tuple[str, Decimal, str]]:
        return [
            (ingredient_name(plan.token).capitalize(), plan.to_buy, plan.unit)
            for plan in self.plans
            if plan.to_buy > 0
        ]

    def _update_shop_button(self) -> None:
        self.btn_shop.setVisible(self._on_shop is not None and bool(self.shopping_items()))
        self.btn_shop.setEnabled(not self._shopped)
        self.btn_shop.setText("Listeye eklendi" if self._shopped else "Eksikleri Listeye Ekle")

    def _send_to_shopping(self) -> None:
        if self._on_shop is not None and self._on_shop(self.shopping_items()):
            self._shopped = True
            self._update_shop_button()
