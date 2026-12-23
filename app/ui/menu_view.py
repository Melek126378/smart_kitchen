from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.core.ingredients import ingredient_name
from app.recipes.ideas import recipe_detail
from app.ui.art import Figure, figure_for_token
from app.ui.menu_service import SLOTS, MealView

_SLOT_FIGURES = {"breakfast": "egg", "lunch": "pasta", "dinner": "pot"}


def _label(text: str, name: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName(name)
    label.setWordWrap(True)
    return label


class DailyMenuView(QWidget):
    def __init__(
        self,
        on_create: Callable[[bool], None],
        on_open: Callable[[MealView], None],
        on_shop: Callable[[], None],
    ) -> None:
        super().__init__()
        self._on_open = on_open
        self._content: QWidget | None = None
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(12)

        card = QFrame()
        card.setObjectName("Card")
        row = QHBoxLayout(card)
        row.setContentsMargins(18, 14, 18, 14)
        row.setSpacing(12)
        row.addWidget(_label("Kaç kişi?", "FieldLabel"))
        self.spin_servings = QSpinBox()
        self.spin_servings.setRange(1, 12)
        self.spin_servings.setValue(2)
        row.addWidget(self.spin_servings)
        self.chk_missing = QCheckBox("Birkaç eksik olabilir")
        self.chk_missing.setToolTip("Kapalıyken yalnızca dolaptakilerle yapılan yemekler seçilir")
        row.addWidget(self.chk_missing)
        row.addStretch()
        self.btn_shop = QPushButton("Eksikleri Listeye Ekle")
        self.btn_shop.clicked.connect(lambda: on_shop())
        self.btn_create = QPushButton("Menü Oluştur")
        self.btn_create.setProperty("tone", "primary")
        self.btn_create.clicked.connect(lambda: on_create(self.chk_missing.isChecked()))
        row.addWidget(self.btn_shop)
        row.addWidget(self.btn_create)
        self._lay.addWidget(card)

    def show_menu(self, views: list[MealView]) -> None:
        planned = any(view.meal is not None for view in views)
        self.btn_create.setText("Başka Menü Öner" if planned else "Menü Oluştur")
        self.btn_shop.setVisible(any(plan.to_buy > 0 for view in views for plan in view.plans))
        if self._content is not None:
            self._lay.removeWidget(self._content)
            self._content.hide()
            self._content.deleteLater()
        self._content = QWidget()
        row = QHBoxLayout(self._content)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)
        for view in views:
            row.addWidget(self._meal_card(view, planned), stretch=1)
        self._lay.addWidget(self._content)

    def _meal_card(self, view: MealView, planned: bool) -> QFrame:
        card = QFrame()
        card.setObjectName("Card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(8)
        lay.addWidget(_label(SLOTS[view.slot], "SectionTitle"))

        if view.meal is None or view.recipe is None:
            lay.addWidget(
                Figure(_SLOT_FIGURES[view.slot], 72), alignment=Qt.AlignmentFlag.AlignHCenter
            )
            text = (
                "Dolapta bu öğüne yetecek malzeme kalmadı. \"Birkaç eksik olabilir\" seçeneğini "
                "deneyin."
                if planned
                else "Menü oluşturunca burada görünecek."
            )
            lay.addWidget(_label(text, "MutedHint"))
            lay.addStretch()
            return card

        recipe = view.recipe
        figures = QHBoxLayout()
        figures.setSpacing(8)
        for token in list(recipe_detail(recipe.recipe_id).amounts)[:3]:
            figures.addWidget(Figure(figure_for_token(token), 52))
        figures.addStretch()
        lay.addLayout(figures)
        lay.addWidget(_label(recipe.title, "RecipeTitle"))
        lay.addWidget(
            _label(f"{recipe.prep_minutes} dk, {view.meal.servings} kişilik", "MutedHint")
        )
        if view.meal.cooked:
            text, chip = "Pişirildi", "ok"
        elif recipe.missing:
            names = ", ".join(ingredient_name(token) for token in recipe.missing)
            text, chip = f"Eksik: {names}", "warn"
        else:
            text, chip = "Hepsi dolapta", "ok"
        badge = QLabel(text)
        badge.setProperty("chip", chip)
        badge.setWordWrap(True)
        lay.addWidget(badge)
        lay.addStretch()
        open_button = QPushButton("Tarifi Aç")
        open_button.clicked.connect(lambda: self._on_open(view))
        lay.addWidget(open_button)
        return card
