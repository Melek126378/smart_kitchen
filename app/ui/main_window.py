import sys
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Literal

from PySide6.QtCore import QDate, QSize, Qt
from PySide6.QtGui import QCloseEvent, QColor, QFont, QPalette, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.core.ingredients import (
    ALLERGENS_TR,
    allergen_label,
    fold_tr,
    ingredient_name,
    needs_cold,
    product_allergens,
    standard_allergen_for,
    tokens_with_allergen,
)
from app.ingest.barcode_adapter import (
    BarcodeCatalogEntry,
    save_catalog_entry,
)
from app.recipes.engine import RankedRecipe
from app.ui.art import Figure, FridgeFigure, figure_for_token, figure_icon
from app.ui.camera_dialog import CameraCaptureDialog
from app.ui.cooking_service import cook_with, undo_removals
from app.ui.crisis_actions import (
    trigger_malicious_receipt_crisis,
    trigger_spoiled_lot_crisis,
)
from app.ui.dashboard_service import (
    DashboardSnapshot,
    StockRow,
    decide_quarantine,
    expiry_status,
    fridge_headline,
    load_dashboard_snapshot,
)
from app.ui.household_service import load_household_allergens, save_household_allergens
from app.ui.label_reader import LabelReader
from app.ui.menu_service import (
    MealView,
    create_today_menu,
    load_fridge_only,
    load_today_menu,
    menu_view,
    set_meal_cooked,
)
from app.ui.menu_view import DailyMenuView
from app.ui.photo_ingest_service import PhotoAnalysisDraft, ProductPhotoBundle
from app.ui.recipe_dialogs import CookDialog, RecipeDialog
from app.ui.shopping_service import (
    ShoppingRow,
    add_shopping_items,
    load_shopping_list,
    remove_shopping_item,
    shopping_text,
    suggest_finished_products,
)
from app.ui.shopping_view import ShoppingView
from app.ui.spending_service import (
    PurchaseRow,
    add_purchase,
    load_spending,
    set_purchase_price,
)
from app.ui.spending_view import SpendingView
from app.ui.stock_entry_service import (
    correct_stock_entry,
    format_quantity,
    remove_stock_entry,
)
from app.ui.summary_service import load_usage_summary
from app.ui.summary_view import SummaryView
from app.ui.widgets import CardGrid, CorrectionDialog, ProductCard

_ASSETS = (Path(__file__).parent / "assets").as_posix()

APP_QSS = """
QMainWindow, QWidget#RootCanvas {
    background-color: #F6F2EA;
    color: #2B332C;
    font-family: "Segoe UI", "DejaVu Sans", sans-serif;
    font-size: 13px;
}
QFrame#HeroHeader, QFrame#Card, QFrame#Banner {
    background-color: #FFFDF9;
    border: 1px solid #DFD7C8;
    border-radius: 14px;
}
QFrame#KpiCard {
    background-color: #FAF6EE;
    border: 1px solid #E2D9C8;
    border-radius: 12px;
}
QLabel#BrandTitle {
    font-size: 20px;
    font-weight: 700;
    color: #26382C;
}
QLabel#BrandSub {
    color: #5E6B60;
    font-size: 12px;
}
QLabel#SectionTitle {
    font-size: 15px;
    font-weight: 700;
    color: #26382C;
}
QLabel#MutedHint {
    color: #677368;
    font-size: 12px;
}
QLabel#KpiValue {
    font-size: 22px;
    font-weight: 700;
    color: #26382C;
}
QLabel#KpiLabel {
    font-size: 11px;
    color: #657267;
    font-weight: 600;
}
QPushButton {
    background-color: #EFE9DD;
    color: #26382C;
    border: 1px solid #D4C9B6;
    border-radius: 9px;
    padding: 8px 14px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #E5DEC9;
}
QPushButton[tone="primary"] {
    background-color: #3E634D;
    color: #FFFDF9;
    border: 1px solid #3E634D;
}
QPushButton[tone="primary"]:hover {
    background-color: #335340;
}
QPushButton[tone="warn"] {
    background-color: #C46D3B;
    color: #FFFDF9;
    border: 1px solid #C46D3B;
}
QPushButton[tone="warn"]:hover {
    background-color: #AA5B2E;
}
QPushButton[tone="danger"] {
    background-color: #9E3B33;
    color: #FFFDF9;
    border: 1px solid #9E3B33;
}
QPushButton[tone="danger"]:hover {
    background-color: #842F28;
}
QTableWidget {
    background-color: #FFFDF9;
    alternate-background-color: #F7F3EA;
    border: 1px solid #DFD7C8;
    border-radius: 10px;
    gridline-color: #ECE5D8;
    selection-background-color: #DCE8DF;
    selection-color: #1F2E24;
}
QHeaderView::section {
    background-color: #EFEAE0;
    color: #3B493E;
    font-weight: 700;
    font-size: 12px;
    padding: 7px 10px;
    border: none;
    border-bottom: 1px solid #DCD3C2;
}
QScrollArea, QScrollArea > QWidget > QWidget {
    background: transparent;
}
QPushButton:disabled,
QPushButton[tone="primary"]:disabled,
QPushButton[tone="danger"]:disabled {
    background-color: #ECE7DC;
    color: #A19C90;
    border: 1px solid #E0D9CA;
}
QLineEdit, QTextEdit, QListWidget {
    background-color: #FFFFFF;
    border: 1px solid #D4C9B6;
    border-radius: 8px;
    padding: 6px 8px;
}
QLineEdit:focus {
    border: 1px solid #3E634D;
}
QSpinBox, QDoubleSpinBox, QComboBox, QDateEdit {
    background-color: #FFFFFF;
    border: 1px solid #D4C9B6;
    border-radius: 8px;
    padding: 6px 8px;
    min-height: 18px;
}
QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QDateEdit:focus {
    border: 1px solid #3E634D;
}
QComboBox::drop-down, QDateEdit::drop-down {
    border: none;
    width: 24px;
}
QComboBox::down-arrow, QDateEdit::down-arrow,
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {
    image: url("ASSETS/chevron_down.svg");
    width: 14px;
    height: 14px;
}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {
    image: url("ASSETS/chevron_up.svg");
    width: 14px;
    height: 14px;
}
QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
    background: transparent;
    border: none;
    width: 22px;
}
QPushButton[link="true"] {
    background: transparent;
    border: none;
    color: #3E634D;
    padding: 2px 4px;
    font-size: 12px;
    text-decoration: underline;
}
QLabel#StepNumber {
    background-color: #3E634D;
    color: #FFFDF9;
    border-radius: 14px;
    font-weight: 700;
}
QLabel#StepText {
    font-size: 14px;
    color: #2B332C;
}
QCheckBox {
    font-size: 14px;
    spacing: 10px;
    padding: 5px 0;
}
QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border: 1px solid #A9B8AE;
    border-radius: 5px;
    background-color: #FFFFFF;
}
QCheckBox::indicator:checked {
    background-color: #3E634D;
    border: 1px solid #3E634D;
    image: url("ASSETS/check.svg");
}
QFrame#UndoBar {
    background-color: #26382C;
    border: none;
    border-radius: 10px;
}
QFrame#UndoBar QLabel {
    color: #FFFDF9;
    font-size: 13px;
}
QFrame#RecipeCard {
    background-color: #FAF6EE;
    border: 1px solid #E2D9C8;
    border-radius: 12px;
}
QLabel#RecipeTitle {
    font-size: 14px;
    font-weight: 700;
    color: #26382C;
}
QLabel#FieldLabel {
    font-size: 12px;
    font-weight: 600;
    color: #4F5C52;
}
QLabel#EmptyState {
    color: #5E6B60;
    padding: 22px;
}
QLabel[chip="ok"], QLabel[chip="warn"], QLabel[chip="danger"] {
    border-radius: 9px;
    padding: 3px 9px;
    font-size: 12px;
    font-weight: 600;
}
QLabel[chip="ok"] {
    background-color: #DCE8DF;
    color: #2D4737;
}
QLabel[chip="warn"] {
    background-color: #FBE8C8;
    color: #7A4A12;
}
QLabel[chip="danger"] {
    background-color: #F6D9D5;
    color: #7A2A23;
}
QLabel#StatValue {
    font-size: 28px;
    font-weight: 700;
    color: #26382C;
}
QPushButton[chip="remove"] {
    background-color: #FBE8C8;
    color: #7A4A12;
    border: none;
    border-radius: 12px;
    padding: 5px 12px;
}
QScrollBar:vertical {
    background: transparent;
    border: none;
    width: 12px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background-color: #C9C0AE;
    border-radius: 4px;
    min-height: 40px;
}
QScrollBar::handle:vertical:hover {
    background-color: #8FAE9A;
}
QScrollBar:horizontal {
    background: transparent;
    border: none;
    height: 12px;
    margin: 2px;
}
QScrollBar::handle:horizontal {
    background-color: #C9C0AE;
    border-radius: 4px;
    min-width: 40px;
}
QScrollBar::add-line, QScrollBar::sub-line {
    width: 0;
    height: 0;
    border: none;
}
QScrollBar::add-page, QScrollBar::sub-page {
    background: transparent;
}
QFrame#Sidebar {
    background-color: #2F4A3A;
    border: none;
}
QFrame#Sidebar QLabel {
    color: #E6EEE8;
}
QLabel#SideTitle {
    font-size: 17px;
    font-weight: 700;
}
QLabel#SideHint {
    font-size: 12px;
}
QFrame#Sidebar QPushButton {
    background-color: transparent;
    color: #E6EEE8;
    border: none;
    border-radius: 9px;
    padding: 10px 12px;
    text-align: left;
    font-size: 14px;
}
QFrame#Sidebar QPushButton:hover {
    background-color: #3A5946;
}
QFrame#Sidebar QPushButton[active="true"] {
    background-color: #4A7059;
    color: #FFFFFF;
}
QFrame#Hero {
    background-color: #DCE8DF;
    border: none;
    border-radius: 16px;
}
QLabel#HeroTitle {
    font-size: 24px;
    font-weight: 700;
    color: #26382C;
}
QLabel#HeroText {
    font-size: 14px;
    color: #3F5546;
}
QFrame#ProductCard {
    background-color: #FFFDF9;
    border: 1px solid #DFD7C8;
    border-radius: 14px;
}
QFrame#ProductCard:hover {
    border: 1px solid #8FAE9A;
}
QLabel#CardName {
    font-size: 14px;
    font-weight: 700;
    color: #26382C;
}
QLabel#CardQuantity {
    font-size: 13px;
    font-weight: 600;
    color: #4F5C52;
}
QLabel#CardStatus {
    font-size: 12px;
    font-weight: 600;
    color: #2D4737;
}
QLabel#CardStatus[level="soon"] {
    color: #7A4A12;
}
QLabel#CardStatus[level="expired"] {
    color: #7A2A23;
}
QPushButton[compact="true"] {
    padding: 6px 6px;
    font-size: 12px;
}
QPushButton[segment="true"][active="true"] {
    background-color: #DCE8DF;
    border: 1px solid #8FAE9A;
}
QProgressBar {
    background-color: #EFE9DD;
    border: none;
    border-radius: 3px;
}
QProgressBar::chunk {
    background-color: #3E634D;
    border-radius: 3px;
}
QProgressBar[level="soon"]::chunk {
    background-color: #C46D3B;
}
QProgressBar[level="expired"]::chunk {
    background-color: #9E3B33;
}
""".replace("ASSETS", _ASSETS)

(
    _PAGE_FRIDGE,
    _PAGE_ADD,
    _PAGE_RECIPES,
    _PAGE_MENU,
    _PAGE_SHOPPING,
    _PAGE_SPENDING,
    _PAGE_SUMMARY,
    _PAGE_SETTINGS,
    _PAGE_SECURITY,
    _PAGE_DEMO,
) = range(10)

_STOCK_ROW_HEIGHT = 36
_STATUS_COLORS = {"expired": ("#F6D9D5", "#7A2A23"), "soon": ("#FBE8C8", "#7A4A12")}


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Akıllı Mutfak Defteri")
        self.setWindowIcon(figure_icon("pot"))
        self.resize(1200, 760)
        self.setMinimumSize(960, 600)
        self._snapshot: DashboardSnapshot | None = None
        self._product_photos: list[Path] = []
        self._last_detected_barcode: str = ""
        self._expiry_needs_check = True
        self._read_token = 0
        self._reader: LabelReader | None = None
        self._last_removal: tuple[int, ...] = ()
        self._buying: ShoppingRow | None = None
        self._menu_views: list[MealView] = []
        self._menu_variation = 0
        self._cooked_slot: str | None = None
        self._last_detected_category: str = "Genel Mutfak"
        self._nav_buttons: list[QPushButton] = []
        self._hero_target = _PAGE_ADD
        self._show_cards = True

        root = QWidget(self)
        root.setObjectName("RootCanvas")
        self.setCentralWidget(root)
        self.setStyleSheet(APP_QSS)

        shell = QHBoxLayout(root)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        shell.addWidget(self._build_sidebar())

        # Sıra _PAGE_* sabitleriyle aynı olmalı
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_fridge_page())
        self.stack.addWidget(self._build_add_page())
        self.stack.addWidget(self._build_recipes_page())
        self.stack.addWidget(self._build_menu_page())
        self.stack.addWidget(self._build_shopping_page())
        self.stack.addWidget(self._build_spending_page())
        self.stack.addWidget(self._build_overview_page())
        self.stack.addWidget(self._build_settings_page())
        self.stack.addWidget(self._build_security_page())
        self.stack.addWidget(self._build_crisis_page())
        content = QVBoxLayout()
        content.setContentsMargins(20, 18, 16, 18)
        content.addWidget(self.stack)
        shell.addLayout(content, stretch=1)

        self._set_active_tab(_PAGE_FRIDGE)
        self.reload_data()

    def _build_sidebar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("Sidebar")
        bar.setFixedWidth(196)
        lay = QVBoxLayout(bar)
        lay.setContentsMargins(12, 18, 12, 16)
        lay.setSpacing(4)

        brand = QHBoxLayout()
        brand.setSpacing(10)
        brand.addWidget(Figure("pot", 46))
        title = QLabel("Akıllı\nMutfak")
        title.setObjectName("SideTitle")
        brand.addWidget(title, stretch=1)
        lay.addLayout(brand)
        lay.addSpacing(16)

        entries = (
            ("Dolabım", "nav_fridge", _PAGE_FRIDGE),
            ("Ürün Ekle", "nav_camera", _PAGE_ADD),
            ("Tarifler", "nav_recipes", _PAGE_RECIPES),
            ("Günlük Menü", "nav_menu", _PAGE_MENU),
            ("Alışveriş", "nav_shopping", _PAGE_SHOPPING),
            ("Harcama", "nav_spending", _PAGE_SPENDING),
            ("Özet", "nav_summary", _PAGE_SUMMARY),
            ("Ayarlar", "nav_settings", _PAGE_SETTINGS),
        )
        for text, icon, page in entries:
            button = QPushButton(f"  {text}")
            button.setIcon(figure_icon(icon))
            button.setIconSize(QSize(22, 22))
            button.clicked.connect(lambda _checked=False, i=page: self._set_active_tab(i))
            lay.addWidget(button)
            self._nav_buttons.append(button)
        lay.addStretch()

        self.lbl_household = QLabel()
        self.lbl_household.setObjectName("SideHint")
        self.lbl_household.setContentsMargins(12, 0, 0, 0)
        lay.addWidget(self.lbl_household)
        self.btn_refresh = QPushButton("Verileri Yenile")
        self.btn_refresh.clicked.connect(lambda: self.reload_data())
        lay.addWidget(self.btn_refresh)
        return bar

    def _set_active_tab(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        # Şüpheli girdiler ve demo, Ayarlar'ın alt sayfalarıdır
        highlighted = min(index, _PAGE_SETTINGS)
        for i, btn in enumerate(self._nav_buttons):
            self._set_active(btn, i == highlighted)

    @staticmethod
    def _set_active(button: QPushButton, active: bool) -> None:
        button.setProperty("active", "true" if active else "false")
        button.style().unpolish(button)
        button.style().polish(button)

    def _build_shopping_page(self) -> QWidget:
        scroll, layout = self._scroll_page()
        layout.addWidget(
            self._page_banner(
                "Alışveriş listesi",
                "Eksikleri toplayın, aldıkça dolaba aktarın.",
                ("basket", "potato", "lemon", "greens"),
            )
        )
        self.shopping_view = ShoppingView(
            lambda name, quantity, unit: self._add_to_shopping([(name, quantity, unit)]),
            self._start_buying,
            self._remove_from_shopping,
            self._copy_shopping_list,
        )
        layout.addWidget(self.shopping_view)
        layout.addStretch()
        return scroll

    def _build_spending_page(self) -> QWidget:
        scroll, layout = self._scroll_page()
        layout.addWidget(
            self._page_banner(
                "Mutfak harcaması",
                "Ürün eklerken yazdığınız fiyatlardan aylık toplamınız çıkar.",
                ("receipt", "milk", "meat", "bread"),
            )
        )
        self.spending_view = SpendingView(self._edit_price)
        layout.addWidget(self.spending_view)
        layout.addStretch()
        return scroll

    def _edit_price(self, item: PurchaseRow) -> None:
        value, accepted = QInputDialog.getDouble(
            self,
            "Fiyat",
            f"{item.name} ({item.amount_text}) için ödediğiniz toplam tutar, TL.\n"
            "Fiyatı silmek için 0 yazın.",
            float(item.price or 0),
            0.0,
            9_999_999.0,
            2,
        )
        if not accepted:
            return
        try:
            set_purchase_price(item.ledger_id, Decimal(str(round(value, 2))), item.day)
        except Exception as exc:
            QMessageBox.warning(self, "Fiyat Kaydedilemedi", str(exc))
            return
        self.spending_view.show_spending(load_spending())

    def _refresh_shopping(self) -> None:
        rows = load_shopping_list()
        self.shopping_view.show_items(rows, suggest_finished_products())
        label = f"  Alışveriş ({len(rows)})" if rows else "  Alışveriş"
        self._nav_buttons[_PAGE_SHOPPING].setText(label)

    def _add_to_shopping(self, items: list[tuple[str, Decimal, str]]) -> bool:
        try:
            add_shopping_items(items)
        except Exception as exc:
            QMessageBox.warning(self, "Listeye Eklenemedi", str(exc))
            return False
        self._refresh_shopping()
        return True

    def _remove_from_shopping(self, item: ShoppingRow) -> None:
        remove_shopping_item(item.id)
        if self._buying is not None and self._buying.id == item.id:
            self._stop_buying()
        self._refresh_shopping()

    def _copy_shopping_list(self) -> None:
        QApplication.clipboard().setText(shopping_text(load_shopping_list()))
        self.shopping_view.btn_copy.setText("Kopyalandı")

    def _start_buying(self, item: ShoppingRow) -> None:
        """Ürün Ekle formunu listedeki ürünle açar; kayıt başarılı olunca listeden düşer."""
        self._clear_photos()
        self._buying = item
        self.inp_product.setText(item.name)
        self.inp_lot.clear()
        if self.inp_unit.findText(item.unit) >= 0:
            self.inp_unit.setCurrentText(item.unit)
            self.inp_qty.setValue(float(item.quantity))
        else:
            self.inp_unit.setCurrentText("adet")
            self.inp_qty.setValue(1.0)
        self.lbl_buying.setText(
            f"{item.name} alışveriş listesinden ekleniyor. Aldığınız miktarı ve SKT'yi girin."
        )
        self.buying_bar.show()
        self._set_active_tab(_PAGE_ADD)

    def _stop_buying(self) -> None:
        self._buying = None
        self.buying_bar.hide()

    def _build_buying_bar(self) -> QFrame:
        self.buying_bar = QFrame()
        self.buying_bar.setObjectName("UndoBar")
        row = QHBoxLayout(self.buying_bar)
        row.setContentsMargins(16, 8, 8, 8)
        self.lbl_buying = QLabel()
        self.lbl_buying.setWordWrap(True)
        cancel = QPushButton("Vazgeç")
        cancel.clicked.connect(self._stop_buying)
        row.addWidget(self.lbl_buying, stretch=1)
        row.addWidget(cancel)
        self.buying_bar.hide()
        return self.buying_bar

    def _build_overview_page(self) -> QWidget:
        scroll, layout = self._scroll_page()
        layout.addWidget(
            self._page_banner(
                "Mutfağın özeti",
                "Neyi kullandınız, ne bozuldu ve sırada ne var?",
                ("sack", "tomato", "cheese", "lemon"),
            )
        )
        self.summary_view = SummaryView()
        layout.addWidget(self.summary_view)
        layout.addStretch()
        return scroll

    @staticmethod
    def _scroll_page() -> tuple[QScrollArea, QVBoxLayout]:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 6, 0)
        layout.setSpacing(12)
        scroll.setWidget(page)
        return scroll, layout

    def _build_hero(self) -> QFrame:
        hero = QFrame()
        hero.setObjectName("Hero")
        row = QHBoxLayout(hero)
        row.setContentsMargins(24, 14, 24, 14)
        row.setSpacing(20)

        text = QVBoxLayout()
        text.setSpacing(6)
        text.addStretch()
        self.lbl_hero_title = QLabel()
        self.lbl_hero_title.setObjectName("HeroTitle")
        self.lbl_hero_title.setWordWrap(True)
        self.lbl_hero_text = QLabel()
        self.lbl_hero_text.setObjectName("HeroText")
        self.lbl_hero_text.setWordWrap(True)
        self.btn_hero = QPushButton()
        self.btn_hero.setProperty("tone", "primary")
        self.btn_hero.clicked.connect(lambda: self._set_active_tab(self._hero_target))
        text.addWidget(self.lbl_hero_title)
        text.addWidget(self.lbl_hero_text)
        text.addSpacing(6)
        text.addWidget(self.btn_hero, alignment=Qt.AlignmentFlag.AlignLeft)
        text.addStretch()
        row.addLayout(text, stretch=1)

        self.fridge_figure = FridgeFigure()
        row.addWidget(self.fridge_figure)
        return hero

    @staticmethod
    def _page_banner(title: str, text: str, figures: tuple[str, ...]) -> QFrame:
        banner = QFrame()
        banner.setObjectName("Hero")
        row = QHBoxLayout(banner)
        row.setContentsMargins(24, 16, 24, 16)
        row.setSpacing(12)
        words = QVBoxLayout()
        words.setSpacing(4)
        heading = QLabel(title)
        heading.setObjectName("HeroTitle")
        detail = QLabel(text)
        detail.setObjectName("HeroText")
        detail.setWordWrap(True)
        words.addWidget(heading)
        words.addWidget(detail)
        row.addLayout(words, stretch=1)
        for name in figures:
            row.addWidget(Figure(name, 60))
        return banner

    def _build_undo_bar(self) -> QFrame:
        self.undo_bar = QFrame()
        self.undo_bar.setObjectName("UndoBar")
        row = QHBoxLayout(self.undo_bar)
        row.setContentsMargins(16, 8, 8, 8)
        self.lbl_undo = QLabel()
        self.btn_undo = QPushButton("Geri Al")
        self.btn_undo.clicked.connect(self._undo_last_removal)
        row.addWidget(self.lbl_undo, stretch=1)
        row.addWidget(self.btn_undo)
        self.undo_bar.hide()
        return self.undo_bar

    def _build_fridge_page(self) -> QWidget:
        scroll, layout = self._scroll_page()
        layout.addWidget(self._build_hero())
        layout.addWidget(self._build_undo_bar())

        tools = QHBoxLayout()
        tools.setSpacing(8)
        tools.addWidget(
            self._section_label("Dolabım", "Tarihi en yakın olan önce gelir."), stretch=1
        )
        self.inp_search = QLineEdit()
        self.inp_search.setPlaceholderText("Ürün ara")
        self.inp_search.setClearButtonEnabled(True)
        self.inp_search.setFixedWidth(220)
        self.inp_search.textChanged.connect(self._filter_stock)
        tools.addWidget(self.inp_search)
        self.btn_cards = QPushButton("Kartlar")
        self.btn_list = QPushButton("Liste")
        for button, cards in ((self.btn_cards, True), (self.btn_list, False)):
            button.setProperty("segment", "true")
            button.clicked.connect(lambda _checked=False, c=cards: self._set_stock_view(c))
            tools.addWidget(button)
        layout.addLayout(tools)

        self.lbl_stock_empty = QLabel()
        self.lbl_stock_empty.setObjectName("EmptyState")
        self.lbl_stock_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.lbl_stock_empty)

        self.card_grid = CardGrid()
        layout.addWidget(self.card_grid)

        self.list_box = QWidget()
        list_lay = QVBoxLayout(self.list_box)
        list_lay.setContentsMargins(0, 0, 0, 0)
        self.tbl_stock = self._make_table(
            ["Ürün", "Miktar", "Son Tüketim", "Durum", "Parti Kodu"]
        )
        header = self.tbl_stock.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tbl_stock.verticalHeader().setDefaultSectionSize(_STOCK_ROW_HEIGHT)
        self.tbl_stock.itemSelectionChanged.connect(self._update_stock_buttons)
        list_lay.addWidget(self.tbl_stock)

        actions = QHBoxLayout()
        self.btn_consume = QPushButton("Tüket")
        self.btn_consume.setProperty("tone", "primary")
        self.btn_consume.clicked.connect(lambda: self._remove_selected_stock("consume"))
        self.btn_spoiled = QPushButton("Bozuldu")
        self.btn_spoiled.setProperty("tone", "danger")
        self.btn_spoiled.clicked.connect(lambda: self._remove_selected_stock("spoilage"))
        actions.addWidget(self.btn_consume)
        actions.addWidget(self.btn_spoiled)
        self.btn_correct = QPushButton("Düzelt")
        self.btn_correct.clicked.connect(self._correct_selected_stock)
        actions.addWidget(self.btn_correct)
        actions.addStretch()
        list_lay.addLayout(actions)
        layout.addWidget(self.list_box)
        layout.addStretch()

        self._update_stock_buttons()
        self._set_stock_view(True)
        return scroll

    def _set_stock_view(self, cards: bool) -> None:
        self._show_cards = cards
        self._set_active(self.btn_cards, cards)
        self._set_active(self.btn_list, not cards)
        self._sync_stock_view()

    def _sync_stock_view(self) -> None:
        rows = self._snapshot.stock_rows if self._snapshot is not None else []
        found = self.card_grid.visible_count
        self.lbl_stock_empty.setText(
            "Aradığınız ürün dolapta yok." if rows else "Burada ürün kartlarınız görünecek."
        )
        self.lbl_stock_empty.setVisible(found == 0)
        self.card_grid.setVisible(self._show_cards and found > 0)
        self.list_box.setVisible(not self._show_cards and found > 0)

    def _build_recipes_page(self) -> QWidget:
        scroll, layout = self._scroll_page()
        layout.addWidget(
            self._page_banner(
                "Bugün ne pişirsek?",
                "Dolabınızdaki malzemelere en çok uyan tarifler.",
                ("tomato", "egg", "pasta", "onion"),
            )
        )
        layout.addWidget(self._build_fridge_only_card())
        layout.addWidget(self._build_recipe_card())
        layout.addStretch()
        return scroll

    def _build_fridge_only_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("Card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.addWidget(
            self._section_label(
                "Hiçbir Şey Almadan",
                "Miktarı da yeten tarifler ve dolabınıza göre fikirler. "
                "Tuz, su, yağ ve baharat evde var sayılır.",
            )
        )
        box = QWidget()
        self.fridge_only_grid = QGridLayout(box)
        self.fridge_only_grid.setContentsMargins(0, 0, 0, 0)
        self.fridge_only_grid.setSpacing(10)
        self.fridge_only_grid.setColumnStretch(0, 1)
        self.fridge_only_grid.setColumnStretch(1, 1)
        lay.addWidget(box)
        return card

    def _build_menu_page(self) -> QWidget:
        scroll, layout = self._scroll_page()
        layout.addWidget(
            self._page_banner(
                "Günün menüsü",
                "Dolabınızdakiler üç öğüne paylaştırılır, aynı malzeme iki kez sayılmaz.",
                ("egg", "pasta", "chicken", "tomato"),
            )
        )
        self.menu_view = DailyMenuView(self._create_menu, self._open_meal, self._shop_for_menu)
        layout.addWidget(self.menu_view)
        layout.addStretch()
        return scroll

    def _refresh_menu(self) -> None:
        rows = self._snapshot.stock_rows if self._snapshot is not None else []
        self._menu_views = menu_view(load_today_menu(), rows, date.today())
        self.menu_view.show_menu(self._menu_views)

    def _create_menu(self, allow_missing: bool) -> None:
        if self._snapshot is None:
            return
        planned = any(view.meal is not None for view in self._menu_views)
        self._menu_variation = self._menu_variation + 1 if planned else 0
        try:
            create_today_menu(
                self._snapshot.stock_rows,
                self.menu_view.spin_servings.value(),
                allow_missing=allow_missing,
                variation=self._menu_variation,
            )
        except Exception as exc:
            QMessageBox.warning(self, "Menü Oluşturulamadı", str(exc))
            return
        self.reload_data()
        if not any(view.meal is not None for view in self._menu_views):
            QMessageBox.information(
                self,
                "Menü Çıkmadı",
                "Dolaptakiler tek başına bir öğüne yetmiyor. \"Birkaç eksik olabilir\" "
                "seçeneğini açıp yeniden deneyin ya da dolaba temel malzeme ekleyin.",
            )

    def _open_meal(self, view: MealView) -> None:
        if view.recipe is not None and view.meal is not None:
            self._open_recipe(view.recipe, None if view.meal.cooked else view.slot)

    def _shop_for_menu(self) -> None:
        items = [
            (ingredient_name(plan.token).capitalize(), plan.to_buy, plan.unit)
            for view in self._menu_views
            for plan in view.plans
            if plan.to_buy > 0
        ]
        if items and self._add_to_shopping(items):
            self._set_active_tab(_PAGE_SHOPPING)

    def _build_recipe_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("Card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.addWidget(
            self._section_label(
                "Az Eksikle Yapılabilenler",
                "Dolapta en az bir malzemesi olan tarifler. Eksikleri listeye ekleyebilirsiniz.",
            )
        )
        self.recipe_box = QWidget()
        self.recipe_grid = QGridLayout(self.recipe_box)
        self.recipe_grid.setContentsMargins(0, 0, 0, 0)
        self.recipe_grid.setSpacing(10)
        self.recipe_grid.setColumnStretch(0, 1)
        self.recipe_grid.setColumnStretch(1, 1)
        lay.addWidget(self.recipe_box)
        self.lbl_allergen_note = QLabel()
        self.lbl_allergen_note.setObjectName("MutedHint")
        self.lbl_allergen_note.setWordWrap(True)
        lay.addWidget(self.lbl_allergen_note)
        return card

    def _recipe_tile(self, recipe: RankedRecipe) -> QFrame:
        tile = QFrame()
        tile.setObjectName("RecipeCard")
        lay = QVBoxLayout(tile)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(4)

        top = QHBoxLayout()
        top.setSpacing(10)
        top.addWidget(Figure(figure_for_token((*recipe.available, *recipe.missing)[0]), 44))
        title = QLabel(recipe.title)
        title.setObjectName("RecipeTitle")
        title.setWordWrap(True)
        household = self._snapshot.servings if self._snapshot is not None else 0
        if recipe.missing:
            chip_text = f"{len(recipe.missing)} eksik"
        elif recipe.servings is not None and recipe.servings < household:
            chip_text = f"{recipe.servings} kişiye yeter"
        else:
            chip_text = "Hepsi var"
        chip = QLabel(chip_text)
        chip.setProperty("chip", "warn" if recipe.missing else "ok")
        top.addWidget(title, stretch=1)
        top.addWidget(chip, alignment=Qt.AlignmentFlag.AlignTop)
        lay.addLayout(top)

        lines = [f"{recipe.prep_minutes} dk"]
        lines.append("Dolapta: " + ", ".join(ingredient_name(i) for i in recipe.available))
        if recipe.missing:
            lines.append("Eksik: " + ", ".join(ingredient_name(i) for i in recipe.missing))
        if recipe.uses_expiring:
            lines.append("Tarihi yaklaşan bir ürünü değerlendirir")
        for text in lines:
            line = QLabel(text)
            line.setObjectName("MutedHint")
            line.setWordWrap(True)
            lay.addWidget(line)
        lay.addStretch()
        open_button = QPushButton("Tarifi Aç")
        open_button.clicked.connect(lambda: self._open_recipe(recipe, None))
        lay.addWidget(open_button, alignment=Qt.AlignmentFlag.AlignLeft)
        return tile

    def _open_recipe(self, recipe: RankedRecipe, slot: str | None) -> None:
        if self._snapshot is None:
            return
        dialog = RecipeDialog(
            recipe,
            self._snapshot.stock_rows,
            recipe.servings or self._snapshot.servings,
            self,
            on_shop=self._add_to_shopping,
        )
        if not dialog.exec():
            return
        confirm = CookDialog(dialog.plans, self)
        if confirm.exec():
            self._finish_cooking(recipe.title, confirm.amounts(), slot)

    def _finish_cooking(
        self, title: str, amounts: list[tuple[StockRow, Decimal]], slot: str | None = None
    ) -> None:
        try:
            removed = cook_with(amounts)
        except Exception as exc:
            QMessageBox.warning(self, "Stoktan Düşülemedi", str(exc))
            return
        if slot is not None:
            set_meal_cooked(slot, True)
        if removed:
            self._show_undo(removed, f"{title} için {len(removed)} ürün dolaptan düşüldü.")
            self._cooked_slot = slot
        self.reload_data()
        self._set_active_tab(_PAGE_FRIDGE)

    def _show_undo(self, ledger_ids: tuple[int, ...], text: str) -> None:
        self._last_removal = ledger_ids
        self._cooked_slot = None
        self.lbl_undo.setText(text)
        self.undo_bar.show()

    @staticmethod
    def _clear_grid(grid: QGridLayout) -> None:
        while grid.count():
            item = grid.takeAt(0)
            widget = item.widget() if item is not None else None
            if widget is not None:
                widget.hide()
                widget.deleteLater()

    def _fill_recipe_grid(
        self, grid: QGridLayout, recipes: list[RankedRecipe], empty_text: str
    ) -> None:
        self._clear_grid(grid)
        if not recipes:
            empty = QLabel(empty_text)
            empty.setObjectName("EmptyState")
            empty.setWordWrap(True)
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            grid.addWidget(empty, 0, 0, 1, 2)
            return
        for idx, recipe in enumerate(recipes):
            grid.addWidget(self._recipe_tile(recipe), idx // 2, idx % 2)

    def _show_recipes(self, recipes: list[RankedRecipe], rows: list[StockRow]) -> None:
        ready = load_fridge_only(rows)
        self._fill_recipe_grid(
            self.fridge_only_grid,
            ready,
            "Dolaptakiler henüz tek başına bir yemeğe yetmiyor. Yumurta, pirinç, makarna veya "
            "patates eklediğinizde burada fikir çıkar.",
        )
        shown = {recipe.recipe_id for recipe in ready}
        self._fill_recipe_grid(
            self.recipe_grid,
            [recipe for recipe in recipes if recipe.recipe_id not in shown],
            "Şu an az eksikle yapılabilecek başka tarif yok.",
        )

    def _show_stock(self, rows: list[StockRow]) -> None:
        today = date.today()
        self.tbl_stock.clearSelection()
        self.tbl_stock.setRowCount(len(rows))
        for r_idx, stock in enumerate(rows):
            status, level = expiry_status(stock.expires_on, today)
            cells = (
                stock.product_name,
                f"{format_quantity(stock.quantity)} {stock.unit}",
                stock.expires_on.strftime("%d.%m.%Y") if stock.expires_on else "-",
                status,
                stock.lot_code or "-",
            )
            for c_idx, text in enumerate(cells):
                item = QTableWidgetItem(text)
                if c_idx == 3 and level in _STATUS_COLORS:
                    background, foreground = _STATUS_COLORS[level]
                    item.setBackground(QColor(background))
                    item.setForeground(QColor(foreground))
                self.tbl_stock.setItem(r_idx, c_idx, item)

        title, detail = fridge_headline(rows, len(self._recipes()), today)
        self.lbl_hero_title.setText(title)
        self.lbl_hero_text.setText(detail)
        self._hero_target = _PAGE_RECIPES if self._recipes() else _PAGE_ADD
        self.btn_hero.setText("Tariflere Bak" if self._recipes() else "Ürün Ekle")
        self.fridge_figure.set_products([stock.product_name for stock in rows])
        self.card_grid.set_cards(
            [
                ProductCard(
                    stock,
                    today,
                    lambda chosen: self._remove_stock(chosen, "consume"),
                    lambda chosen: self._remove_stock(chosen, "spoilage"),
                    self._correct_stock,
                )
                for stock in rows
            ]
        )
        shown = min(max(len(rows), 3), 10)
        header_height = max(self.tbl_stock.horizontalHeader().sizeHint().height(), 36)
        self.tbl_stock.setFixedHeight(header_height + shown * _STOCK_ROW_HEIGHT + 6)
        self._filter_stock(self.inp_search.text())
        self._update_stock_buttons()

    def _recipes(self) -> list[RankedRecipe]:
        return self._snapshot.recipes if self._snapshot is not None else []

    def _filter_stock(self, text: str) -> None:
        needle = fold_tr(text.strip())
        self.tbl_stock.clearSelection()
        for row in range(self.tbl_stock.rowCount()):
            item = self.tbl_stock.item(row, 0)
            name = fold_tr(item.text()) if item is not None else ""
            self.tbl_stock.setRowHidden(row, needle not in name)
        self.card_grid.set_filter(needle)
        self._sync_stock_view()

    def _update_stock_buttons(self) -> None:
        selected = self._selected_stock() is not None
        self.btn_consume.setEnabled(selected)
        self.btn_spoiled.setEnabled(selected)
        self.btn_correct.setEnabled(selected)

    def _build_add_page(self) -> QWidget:
        scroll, layout = self._scroll_page()

        photo_card = QFrame()
        photo_card.setObjectName("Card")
        photo_lay = QVBoxLayout(photo_card)
        photo_lay.setContentsMargins(16, 14, 16, 14)
        photo_lay.addWidget(
            self._section_label(
                "1. Etiket fotoğrafları (isteğe bağlı)",
                "Ön yüz, barkodlu arka yüz ve SKT baskısının yakın çekimi yeterli.",
            )
        )

        photo_row = QHBoxLayout()
        photo_row.setSpacing(8)
        self.btn_add_photos = QPushButton("Fotoğraf Seç")
        self.btn_camera = QPushButton("Kamera Aç")
        self.btn_remove_photo = QPushButton("Seçileni Kaldır")
        self.btn_clear_photos = QPushButton("Tümünü Temizle")
        self.btn_analyze = QPushButton("Etiketi Oku")
        self.btn_analyze.setProperty("tone", "warn")
        self.btn_add_photos.clicked.connect(self._pick_photos)
        self.btn_camera.clicked.connect(self._open_camera_fallback)
        self.btn_remove_photo.clicked.connect(self._remove_selected_photo)
        self.btn_clear_photos.clicked.connect(self._clear_photos)
        self.btn_analyze.clicked.connect(self._analyze_selected_photos)
        for button in (
            self.btn_add_photos,
            self.btn_camera,
            self.btn_remove_photo,
            self.btn_clear_photos,
        ):
            photo_row.addWidget(button)
        photo_row.addStretch()
        photo_row.addWidget(self.btn_analyze)
        photo_lay.addLayout(photo_row)

        self.lst_photos = QListWidget()
        self.lst_photos.setFixedHeight(92)
        photo_lay.addWidget(self.lst_photos)

        self.thumb_scroll = QScrollArea()
        self.thumb_scroll.setWidgetResizable(True)
        self.thumb_scroll.setFixedHeight(128)
        self.thumb_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.thumb_container = QWidget()
        self.thumb_layout = QHBoxLayout(self.thumb_container)
        self.thumb_layout.setContentsMargins(2, 2, 2, 2)
        self.thumb_layout.setSpacing(8)
        self.thumb_layout.addStretch()
        self.thumb_scroll.setWidget(self.thumb_container)
        photo_lay.addWidget(self.thumb_scroll)

        self.lbl_photo_status = QLabel("Henüz fotoğraf eklenmedi.")
        self.lbl_photo_status.setObjectName("MutedHint")
        self.lbl_photo_status.setWordWrap(True)
        photo_lay.addWidget(self.lbl_photo_status)

        self.reading_box = QWidget()
        reading_row = QHBoxLayout(self.reading_box)
        reading_row.setContentsMargins(0, 0, 0, 0)
        self.bar_reading = QProgressBar()
        self.bar_reading.setTextVisible(False)
        self.bar_reading.setFixedHeight(6)
        self.btn_cancel_reading = QPushButton("İptal")
        self.btn_cancel_reading.clicked.connect(self._cancel_reading)
        reading_row.addWidget(self.bar_reading, stretch=1)
        reading_row.addWidget(self.btn_cancel_reading)
        self.reading_box.hide()
        photo_lay.addWidget(self.reading_box)

        self.txt_analysis_result = QTextEdit()
        self.txt_analysis_result.setReadOnly(True)
        self.txt_analysis_result.setFixedHeight(130)
        photo_lay.addWidget(self.txt_analysis_result)

        layout.addWidget(self._build_buying_bar())
        layout.addWidget(self._build_entry_form())
        layout.insertWidget(0, photo_card)
        layout.insertWidget(
            0,
            self._page_banner(
                "Dolaba ne ekliyoruz?",
                "Etiketin fotoğrafını okutun ya da bilgileri kendiniz yazın.",
                ("milk", "cheese", "bread", "pepper"),
            ),
        )
        layout.addStretch()
        self._refresh_photo_list()
        return scroll

    def _build_entry_form(self) -> QFrame:
        card = QFrame()
        card.setObjectName("Card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.addWidget(
            self._section_label(
                "2. Ürün bilgileri", "Etiketten okunanları kontrol edin veya elle doldurun."
            )
        )

        self.inp_product = QLineEdit()
        self.inp_product.setPlaceholderText("Örneğin Günlük Süt")
        self.inp_lot = QLineEdit()
        self.inp_lot.setPlaceholderText("Boş bırakılırsa otomatik verilir")
        self.inp_qty = QDoubleSpinBox()
        self.inp_qty.setRange(0.1, 9999.0)
        self.inp_qty.setValue(1.0)
        self.inp_qty.setDecimals(2)
        self.inp_unit = QComboBox()
        self.inp_unit.addItems(["adet", "g", "kg", "ml", "l"])
        self.inp_exp = QDateEdit()
        self.inp_exp.setDisplayFormat("dd.MM.yyyy")
        self.inp_exp.setCalendarPopup(True)
        self.inp_exp.setDate(QDate.currentDate().addDays(7))
        self.inp_exp.dateChanged.connect(self._mark_expiry_checked)
        self.inp_price = QDoubleSpinBox()
        self.inp_price.setRange(0.0, 9_999_999.0)
        self.inp_price.setDecimals(2)
        self.inp_price.setSuffix(" TL")
        self.inp_price.setSpecialValueText("Girilmedi")
        self.inp_price.setToolTip("Bu alış için ödediğiniz toplam tutar")
        self.inp_bought = QDateEdit()
        self.inp_bought.setDisplayFormat("dd.MM.yyyy")
        self.inp_bought.setCalendarPopup(True)
        self.inp_bought.setMaximumDate(QDate.currentDate())
        self.inp_bought.setDate(QDate.currentDate())
        self.btn_add_stock = QPushButton("Dolaba Ekle")
        self.btn_add_stock.setProperty("tone", "primary")
        self.btn_add_stock.clicked.connect(self._handle_add_stock)

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(4)
        fields: tuple[tuple[str, QWidget, int], ...] = (
            ("Ürün adı", self.inp_product, 4),
            ("Miktar", self.inp_qty, 2),
            ("Birim", self.inp_unit, 1),
            ("Son tüketim", self.inp_exp, 2),
            ("Parti kodu", self.inp_lot, 3),
        )
        for column, (text, widget, stretch) in enumerate(fields):
            label = QLabel(text)
            label.setObjectName("FieldLabel")
            grid.addWidget(label, 0, column)
            grid.addWidget(widget, 1, column)
            grid.setColumnStretch(column, stretch)
        lay.addLayout(grid)
        lay.addSpacing(4)

        bottom = QGridLayout()
        bottom.setHorizontalSpacing(12)
        bottom.setVerticalSpacing(4)
        extras: tuple[tuple[str, QWidget], ...] = (
            ("Toplam fiyat (isteğe bağlı)", self.inp_price),
            ("Alış tarihi", self.inp_bought),
        )
        for column, (text, widget) in enumerate(extras):
            label = QLabel(text)
            label.setObjectName("FieldLabel")
            widget.setMinimumWidth(170)
            bottom.addWidget(label, 0, column)
            bottom.addWidget(widget, 1, column)
        bottom.setColumnStretch(2, 1)
        bottom.addWidget(self.btn_add_stock, 1, 3)
        lay.addLayout(bottom)
        return card

    def _build_settings_page(self) -> QWidget:
        scroll, layout = self._scroll_page()
        layout.addWidget(
            self._page_banner(
                "Ayarlar",
                "Alerjenlerinizi seçin, tarifler ve uyarılar ona göre değişsin.",
                ("fish", "egg", "bread", "milk"),
            )
        )
        card = QFrame()
        card.setObjectName("Card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.addWidget(
            self._section_label(
                "Hanedeki Alerjenler", "Seçtiklerini içeren tarifler önerilmez."
            )
        )
        grid = QGridLayout()
        self._allergen_boxes: dict[str, QCheckBox] = {}
        saved = load_household_allergens()
        self._custom_allergens = [code for code in saved if code not in ALLERGENS_TR]
        for idx, (code, name) in enumerate(ALLERGENS_TR.items()):
            box = QCheckBox(name)
            box.setChecked(code in saved)
            box.toggled.connect(lambda _checked: self._save_settings())
            self._allergen_boxes[code] = box
            grid.addWidget(box, idx // 2, idx % 2)
        lay.addLayout(grid)

        lay.addSpacing(8)
        lay.addWidget(
            self._section_label(
                "Listede olmayan alerjen", "Örneğin çilek, kivi veya domates yazıp ekleyin."
            )
        )
        custom_row = QHBoxLayout()
        self.inp_allergen = QLineEdit()
        self.inp_allergen.setPlaceholderText("Alerjen adı")
        self.inp_allergen.setMaxLength(40)
        self.inp_allergen.setFixedWidth(260)
        self.inp_allergen.returnPressed.connect(self._add_custom_allergen)
        self.btn_add_allergen = QPushButton("Ekle")
        self.btn_add_allergen.clicked.connect(self._add_custom_allergen)
        custom_row.addWidget(self.inp_allergen)
        custom_row.addWidget(self.btn_add_allergen)
        custom_row.addStretch()
        lay.addLayout(custom_row)
        self.custom_grid = QGridLayout()
        self.custom_grid.setHorizontalSpacing(8)
        self.custom_grid.setColumnStretch(4, 1)
        lay.addLayout(self.custom_grid)
        self.lbl_settings_status = QLabel("Değişiklikler hemen kaydedilir.")
        self.lbl_settings_status.setObjectName("MutedHint")
        self.lbl_settings_status.setWordWrap(True)
        lay.addWidget(self.lbl_settings_status)
        self._show_custom_allergens()

        warning = QLabel(
            "Uygulama yalnızca tarifteki temel malzemelere ve ürün adına bakar. Paketli "
            "ürünlerdeki katkı ve eser miktar bilgisini her zaman etiketten kontrol edin."
        )
        warning.setObjectName("MutedHint")
        warning.setWordWrap(True)
        lay.addWidget(warning)
        layout.addWidget(card)

        tools_card = QFrame()
        tools_card.setObjectName("Card")
        tools_lay = QVBoxLayout(tools_card)
        tools_lay.setContentsMargins(18, 16, 18, 16)
        tools_lay.addWidget(
            self._section_label("Diğer ekranlar", "Günlük kullanımda gerekmeyen araçlar.")
        )
        tools_row = QHBoxLayout()
        for text, target in (("Şüpheli Girdiler", _PAGE_SECURITY), ("Demo", _PAGE_DEMO)):
            button = QPushButton(text)
            button.clicked.connect(lambda _checked=False, i=target: self._set_active_tab(i))
            tools_row.addWidget(button)
        tools_row.addStretch()
        tools_lay.addLayout(tools_row)
        layout.addWidget(tools_card)
        layout.addStretch()
        return scroll

    def _save_settings(self) -> bool:
        codes = [code for code, box in self._allergen_boxes.items() if box.isChecked()]
        try:
            save_household_allergens(codes + self._custom_allergens)
        except Exception as exc:
            QMessageBox.warning(self, "Ayarlar Kaydedilemedi", str(exc))
            return False
        self.lbl_settings_status.setText("Kaydedildi. Tarifler ve ürün uyarıları güncellendi.")
        self.reload_data()
        return True

    def _add_custom_allergen(self) -> None:
        name = " ".join(self.inp_allergen.text().split())
        if len(name) < 3:
            self.lbl_settings_status.setText("En az 3 harfli bir alerjen adı yazın.")
            return
        standard = standard_allergen_for(name)
        if standard is not None:
            # "süt" yazan kişi peynir ve tereyağından da korunmalı
            self._allergen_boxes[standard].setChecked(True)
            self.inp_allergen.clear()
            self.lbl_settings_status.setText(
                f"{name}, listedeki \"{allergen_label(standard)}\" olarak seçildi."
            )
            return
        if fold_tr(name) in {fold_tr(item) for item in self._custom_allergens}:
            self.lbl_settings_status.setText(f"{name} zaten ekli.")
            return
        self._custom_allergens.append(name)
        if not self._save_settings():
            self._custom_allergens.remove(name)
            return
        self.inp_allergen.clear()
        self._show_custom_allergens()
        known = tokens_with_allergen(name)
        self.lbl_settings_status.setText(
            f"{name} eklendi. İçeren tarifler elendi, ürün adında geçerse uyarılacaksınız."
            if known
            else f"{name} eklendi. Tariflerimizde yok; ürün adında geçerse uyarılacaksınız."
        )

    def _remove_custom_allergen(self, name: str) -> None:
        self._custom_allergens = [item for item in self._custom_allergens if item != name]
        if self._save_settings():
            self._show_custom_allergens()

    def _show_custom_allergens(self) -> None:
        self._clear_grid(self.custom_grid)
        for idx, name in enumerate(self._custom_allergens):
            chip = QPushButton(f"{name}  ×")
            chip.setProperty("chip", "remove")
            chip.setToolTip(f"{name} alerjenini kaldır")
            chip.clicked.connect(lambda _checked=False, n=name: self._remove_custom_allergen(n))
            self.custom_grid.addWidget(chip, idx // 4, idx % 4)

    def _build_security_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(12)
        layout.setContentsMargins(0, 0, 6, 0)
        back = QPushButton("Ayarlara Dön")
        back.clicked.connect(lambda: self._set_active_tab(_PAGE_SETTINGS))
        layout.addWidget(back, alignment=Qt.AlignmentFlag.AlignLeft)

        card = QFrame()
        card.setObjectName("Card")
        lay = QVBoxLayout(card)
        lay.addWidget(
            self._section_label(
                "Onay Bekleyen Şüpheli Fiş & Metinler",
                "Kişisel veri veya komut enjeksiyonu şüphesi taşıyan girdiler önce buraya düşer.",
            )
        )
        self.tbl_quarantine = self._make_table(["#", "Kaynak", "Risk", "Durum", "Özet"])
        lay.addWidget(self.tbl_quarantine)

        actions = QHBoxLayout()
        self.btn_approve = QPushButton("Seçileni Onayla")
        self.btn_approve.setProperty("tone", "primary")
        self.btn_reject = QPushButton("Seçileni Reddet")
        self.btn_reject.setProperty("tone", "danger")
        self.btn_approve.clicked.connect(lambda: self._review_selected("approved"))
        self.btn_reject.clicked.connect(lambda: self._review_selected("rejected"))
        actions.addWidget(self.btn_approve)
        actions.addWidget(self.btn_reject)
        actions.addStretch()
        lay.addLayout(actions)
        layout.addWidget(card)
        return page

    def _build_crisis_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(14)
        layout.setContentsMargins(0, 0, 6, 0)
        back = QPushButton("Ayarlara Dön")
        back.clicked.connect(lambda: self._set_active_tab(_PAGE_SETTINGS))
        layout.addWidget(back, alignment=Qt.AlignmentFlag.AlignLeft)

        intro = QFrame()
        intro.setObjectName("Card")
        intro_lay = QVBoxLayout(intro)
        intro_lay.setContentsMargins(18, 16, 18, 16)
        intro_lay.addWidget(
            self._section_label(
                "Bu sayfa ne işe yarar?",
                "Günlük kullanım için değildir. Uygulamanın üç özelliğini örnek durumlarla "
                "gösterir; dolabınızdaki ürünler ve harcamalarınız değişmez.",
            )
        )
        layout.addWidget(intro)

        cards = QHBoxLayout()
        cards.setSpacing(14)

        cards.addWidget(
            self._scenario_card(
                "Bozuk ürün nereye karıştı?",
                "Örnek: Süt partisi bozuk çıkarsa ondan yapılan sosun da bulunmasını gösterir.",
                "Örneği Çalıştır",
                "danger",
                self._run_spoiled_lot_crisis,
            )
        )
        cards.addWidget(
            self._scenario_card(
                "Zararlı fiş yakalanıyor mu?",
                "Örnek: İçine gizli komut ve IBAN yazılmış bir fişin engellenmesini gösterir.",
                "Örneği Çalıştır",
                "warn",
                self._run_malicious_receipt_crisis,
            )
        )
        cards.addWidget(
            self._scenario_card(
                "Elektrik 6 saat kesilirse?",
                "Dolabınızdaki hangi ürünlerin soğukta kalması gerektiğini listeler.",
                "Listele",
                "primary",
                self._run_outage_sim,
            )
        )
        layout.addLayout(cards)

        log_card = QFrame()
        log_card.setObjectName("Card")
        log_lay = QVBoxLayout(log_card)
        log_lay.addWidget(self._section_label("Sonuç", "Çalıştırdığınız örneğin açıklaması"))
        self.lbl_crisis_log = QLabel("Henüz bir örnek çalıştırmadınız.")
        self.lbl_crisis_log.setWordWrap(True)
        self.lbl_crisis_log.setStyleSheet(
            "background:#F5F0E6; border:1px solid #E0D7C5; border-radius:10px; padding:14px;"
        )
        log_lay.addWidget(self.lbl_crisis_log)
        layout.addWidget(log_card)
        layout.addStretch()
        return page

    @staticmethod
    def _scenario_card(
        title: str,
        desc: str,
        btn_text: str,
        tone: str,
        handler: object,
    ) -> QFrame:
        card = QFrame()
        card.setObjectName("Card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)
        lbl_t = QLabel(title)
        lbl_t.setObjectName("SectionTitle")
        lbl_d = QLabel(desc)
        lbl_d.setObjectName("MutedHint")
        lbl_d.setWordWrap(True)
        btn = QPushButton(btn_text)
        btn.setProperty("tone", tone)
        btn.clicked.connect(handler)  # type: ignore[arg-type]
        lay.addWidget(lbl_t)
        lay.addWidget(lbl_d)
        lay.addStretch()
        lay.addWidget(btn)
        return card

    @staticmethod
    def _section_label(title: str, hint: str) -> QWidget:
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 4)
        lay.setSpacing(1)
        t = QLabel(title)
        t.setObjectName("SectionTitle")
        h = QLabel(hint)
        h.setObjectName("MutedHint")
        lay.addWidget(t)
        lay.addWidget(h)
        return box

    @staticmethod
    def _make_table(headers: list[str]) -> QTableWidget:
        tbl = QTableWidget(0, len(headers))
        tbl.setHorizontalHeaderLabels(headers)
        tbl.setAlternatingRowColors(True)
        tbl.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        tbl.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        tbl.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        tbl.verticalHeader().setVisible(False)
        header = tbl.horizontalHeader()
        header.setStretchLastSection(True)
        for i in range(len(headers) - 1):
            header.setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        return tbl

    def reload_data(self, *, outage_hours: int = 6) -> None:
        snap = load_dashboard_snapshot(outage_hours=outage_hours, use_ollama=False)
        self._snapshot = snap
        self.menu_view.spin_servings.setValue(snap.servings)
        self.lbl_household.setText(f"Hane: {snap.household_name}")

        self._show_stock(snap.stock_rows)
        self._show_recipes(snap.recipes, snap.stock_rows)
        self._refresh_menu()
        allergen_names = [allergen_label(code) for code in load_household_allergens()]
        self.lbl_allergen_note.setText(
            f"Elenen alerjenler: {', '.join(allergen_names)}. Paketli ürünün etiketine de bakın."
            if allergen_names
            else "Alerjen seçilmedi. Ayarlar sekmesinden ekleyebilirsiniz."
        )

        self.tbl_quarantine.setRowCount(len(snap.quarantine_rows))
        for r_idx, q in enumerate(snap.quarantine_rows):
            status_map = {
                "quarantined": "Bekliyor",
                "approved": "Onaylandı",
                "rejected": "Reddedildi",
            }
            durum_tr = status_map.get(
                q.status, q.status
            )
            self.tbl_quarantine.setItem(r_idx, 0, QTableWidgetItem(str(q.id)))
            self.tbl_quarantine.setItem(r_idx, 1, QTableWidgetItem(q.source_type))
            self.tbl_quarantine.setItem(r_idx, 2, QTableWidgetItem(f"{q.risk_score}/100"))
            self.tbl_quarantine.setItem(r_idx, 3, QTableWidgetItem(durum_tr))
            self.tbl_quarantine.setItem(r_idx, 4, QTableWidgetItem(q.redacted_preview[:90]))

        self._refresh_shopping()
        self.spending_view.show_spending(load_spending())
        self.summary_view.show_summary(snap.stock_rows, load_usage_summary(), date.today())

    def _run_spoiled_lot_crisis(self) -> None:
        self._show_demo_result(trigger_spoiled_lot_crisis().summary)

    def _run_malicious_receipt_crisis(self) -> None:
        self._show_demo_result(trigger_malicious_receipt_crisis().summary)

    def _run_outage_sim(self) -> None:
        rows = self._snapshot.stock_rows if self._snapshot is not None else []
        self._show_demo_result(outage_advice([row.product_name for row in rows]))

    def _show_demo_result(self, text: str) -> None:
        self.reload_data()
        self.lbl_crisis_log.setText(text)

    def _refresh_photo_list(self) -> None:
        has_photos = bool(self._product_photos)
        self.lst_photos.setVisible(has_photos)
        self.thumb_scroll.setVisible(has_photos)
        self.txt_analysis_result.setVisible(has_photos)
        for button in (self.btn_remove_photo, self.btn_clear_photos, self.btn_analyze):
            button.setEnabled(has_photos)
        self.lst_photos.clear()
        while self.thumb_layout.count() > 0:
            item = self.thumb_layout.takeAt(0)
            if item is None:
                continue
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        for idx, p in enumerate(self._product_photos, start=1):
            self.lst_photos.addItem(f"{idx}. {p.name}")

            card = QFrame()
            card.setObjectName("KpiCard")
            card.setFixedWidth(126)
            col = QVBoxLayout(card)
            col.setContentsMargins(6, 6, 6, 6)
            col.setSpacing(3)

            img_lbl = QLabel()
            img_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            pixmap = QPixmap(str(p))
            if not pixmap.isNull():
                img_lbl.setPixmap(
                    pixmap.scaled(
                        110,
                        70,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )
            else:
                img_lbl.setText("Önizleme yok")
            name_lbl = QLabel(p.name[:16])
            name_lbl.setObjectName("MutedHint")
            name_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            col.addWidget(img_lbl)
            col.addWidget(name_lbl)
            self.thumb_layout.addWidget(card)

        self.thumb_layout.addStretch()

    def _pick_photos(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Ürün Fotoğrafları Seç",
            "",
            "Görseller (*.png *.jpg *.jpeg *.webp *.bmp)",
        )
        if not files:
            return
        existing = set(self._product_photos)
        for raw in files:
            p = Path(raw)
            if p not in existing:
                self._product_photos.append(p)
                existing.add(p)
        self._refresh_photo_list()
        self.lbl_photo_status.setText(f"Toplam {len(self._product_photos)} fotoğraf eklendi.")

    def _remove_selected_photo(self) -> None:
        row = self.lst_photos.currentRow()
        if row < 0 or row >= len(self._product_photos):
            return
        self._product_photos.pop(row)
        self._reset_detection()
        self._refresh_photo_list()
        self.lbl_photo_status.setText(f"Toplam {len(self._product_photos)} fotoğraf kaldı.")

    def _mark_expiry_checked(self, _date: QDate) -> None:
        self._expiry_needs_check = False

    def _reset_detection(self) -> None:
        """Eski fotoğrafın barkodu sonraki ürüne bağlanmasın."""
        self._cancel_reading()
        self._last_detected_barcode = ""
        self._last_detected_category = "Genel Mutfak"

    def _clear_photos(self) -> None:
        self._product_photos.clear()
        self._reset_detection()
        self._refresh_photo_list()
        self.lbl_photo_status.setText("Fotoğraf listesi temizlendi.")
        self.txt_analysis_result.clear()

    def _open_camera_fallback(self) -> None:
        save_dir = Path("data/captured_photos")
        dlg = CameraCaptureDialog(save_dir, self)
        if dlg.exec() and dlg.captured_path is not None:
            if dlg.captured_path not in self._product_photos:
                self._product_photos.append(dlg.captured_path)
            self._refresh_photo_list()
            self.lbl_photo_status.setText(
                f"Kamera ile eklendi: {dlg.captured_path.name} "
                f"(Toplam {len(self._product_photos)} fotoğraf)"
            )

    def _analyze_selected_photos(self) -> None:
        if not self._product_photos:
            QMessageBox.information(
                self,
                "Fotoğraf Gerekli",
                "Önce en az bir ürün fotoğrafı ekleyin.",
            )
            return
        self._cancel_reading()
        self._read_token += 1
        bundle = ProductPhotoBundle(photos=tuple(self._product_photos))
        reader = LabelReader(self._read_token, bundle, self)
        reader.progress.connect(self._on_read_progress)
        reader.done.connect(self._on_read_done)
        reader.failed.connect(self._on_read_failed)
        self._reader = reader
        self._set_reading(True)
        self._on_read_progress(self._read_token, 1, len(bundle.photos))
        reader.start()

    def _set_reading(self, active: bool) -> None:
        self.reading_box.setVisible(active)
        has_photos = bool(self._product_photos)
        self.btn_analyze.setEnabled(has_photos and not active)
        self.btn_add_photos.setEnabled(not active)
        self.btn_camera.setEnabled(not active)

    def _on_read_progress(self, token: int, current: int, total: int) -> None:
        if token != self._read_token:
            return
        self.bar_reading.setRange(0, total)
        self.bar_reading.setValue(current - 1)
        self.lbl_photo_status.setText(
            f"{current}/{total} fotoğraf okunuyor. Bu sırada diğer ekranları kullanabilirsiniz."
        )

    def _cancel_reading(self) -> None:
        if self._reader is None:
            return
        # Süren fotoğraf arka planda biter, sonucu yok sayılır
        self._read_token += 1
        self._reader.requestInterruption()
        self._reader = None
        self._set_reading(False)
        self.lbl_photo_status.setText("Okuma iptal edildi.")

    def _on_read_failed(self, token: int, message: str) -> None:
        if token != self._read_token:
            return
        self._reader = None
        self._set_reading(False)
        self.lbl_photo_status.setText(f"Etiket okunamadı: {message}")

    def _on_read_done(self, token: int, draft: PhotoAnalysisDraft) -> None:
        if token != self._read_token:
            return
        self._reader = None
        self._set_reading(False)
        self._apply_draft(draft)

    def closeEvent(self, event: QCloseEvent) -> None:
        self._cancel_reading()
        for reader in self.findChildren(LabelReader):
            reader.wait()
        super().closeEvent(event)

    def _apply_draft(self, draft: PhotoAnalysisDraft) -> None:
        self._expiry_needs_check = draft.expiry_iso_hint is None
        self.txt_analysis_result.setPlainText(draft.summary_text)
        filled: list[str] = []
        if draft.product_name:
            self.inp_product.setText(draft.product_name)
            filled.append("ürün adı")
        current_lot = self.inp_lot.text().strip().upper()
        if draft.lot_code:
            self.inp_lot.setText(draft.lot_code)
            filled.append("parti kodu")
        elif current_lot in {"", "NO", "NONE", "N/A", "-"}:
            self.inp_lot.clear()
        if draft.expiry_iso_hint:
            parsed = QDate.fromString(draft.expiry_iso_hint, "yyyy-MM-dd")
            if parsed.isValid():
                self.inp_exp.setDate(parsed)
                filled.append("SKT")
        if draft.unit_hint != "adet":
            try:
                self.inp_qty.setValue(float(draft.quantity_hint))
            except ValueError:
                pass
            else:
                self.inp_unit.setCurrentText(draft.unit_hint)
                filled.append("miktar")

        found = ", ".join(filled) if filled else "bir şey okunamadı"
        self.lbl_photo_status.setText(f"Dolduruldu: {found}. Etiketle karşılaştırın.")

        self._last_detected_category = draft.category or "Genel Mutfak"
        self._last_detected_barcode = draft.barcode

    def _handle_add_stock(self) -> None:
        product = self.inp_product.text().strip()
        lot = self.inp_lot.text().strip()
        if lot.upper() in {"NO", "NONE", "N/A", "-"}:
            lot = ""
        if not product:
            QMessageBox.warning(self, "Eksik Bilgi", "Lütfen ürün adını girin.")
            return
        if self._expiry_needs_check:
            shown = self.inp_exp.date().toString("dd.MM.yyyy")
            answer = QMessageBox.question(
                self,
                "Tarihi Kontrol Edin",
                f"Son tüketim tarihini girmediniz. {shown} tarihiyle kaydedilsin mi?",
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        qty = Decimal(str(self.inp_qty.value()))
        price = Decimal(str(round(self.inp_price.value(), 2)))
        exp_iso = self.inp_exp.date().toString("yyyy-MM-dd")
        effective_lot = lot
        if not effective_lot:
            barcode_tail = self._last_detected_barcode[-6:] if self._last_detected_barcode else ""
            stamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
            exp_tail = self.inp_exp.date().toString("yyMMdd")
            effective_lot = f"LOT-{barcode_tail}-{exp_tail}" if barcode_tail else f"AUTO-{stamp}"
        try:
            ledger_id = add_purchase(
                product_name=product,
                lot_code=effective_lot,
                quantity=qty,
                expires_on_iso=exp_iso,
                unit=self.inp_unit.currentText(),
                price=price if price > 0 else None,
                purchased_on=date.fromisoformat(self.inp_bought.date().toString("yyyy-MM-dd")),
            )
        except Exception as exc:
            QMessageBox.warning(self, "Kayıt Eklenemedi", str(exc))
            return

        self.inp_product.clear()
        self.inp_lot.clear()
        self.inp_qty.setValue(1.0)
        self.inp_price.setValue(0.0)
        if self._last_detected_barcode:
            save_catalog_entry(
                BarcodeCatalogEntry(
                    barcode=self._last_detected_barcode,
                    product_name=product,
                    category=self._last_detected_category or "Genel Mutfak",
                    quantity_hint=str(qty),
                    unit_hint=self.inp_unit.currentText(),
                )
            )
        if self._buying is not None:
            remove_shopping_item(self._buying.id)
            self._stop_buying()
        matches = product_allergens(product, load_household_allergens())
        allergen_note = (
            f"\n\nDikkat, hanenizdeki alerjen: {', '.join(matches)}. Etiketi kontrol edin."
            if matches
            else ""
        )
        self._clear_photos()
        self.inp_unit.setCurrentIndex(0)
        self.inp_exp.setDate(QDate.currentDate().addDays(7))
        self._expiry_needs_check = True
        self.reload_data()
        QMessageBox.information(
            self,
            "Kaydedildi",
            f"{product} dolaba eklendi (kayıt #{ledger_id}).{allergen_note}",
        )

    def _selected_stock(self) -> StockRow | None:
        if self._snapshot is None:
            return None
        selected = self.tbl_stock.selectionModel().selectedRows()
        if not selected:
            return None
        row = selected[0].row()
        rows = self._snapshot.stock_rows
        return rows[row] if 0 <= row < len(rows) else None

    def _remove_selected_stock(self, reason: Literal["consume", "spoilage"]) -> None:
        stock = self._selected_stock()
        if stock is None:
            QMessageBox.warning(self, "Seçim Gerekli", "Önce listeden bir ürün seçin.")
            return
        self._remove_stock(stock, reason)

    def _remove_stock(self, stock: StockRow, reason: Literal["consume", "spoilage"]) -> None:
        title = "Tüket" if reason == "consume" else "Bozuldu"
        available = float(stock.quantity)
        value, accepted = QInputDialog.getDouble(
            self,
            title,
            f"{stock.product_name}: ne kadar düşülsün?\n"
            f"Stokta {format_quantity(stock.quantity)} {stock.unit} var.",
            min(1.0, available) if stock.unit == "adet" else available,
            0.001,
            available,
            3,
        )
        if not accepted:
            return
        try:
            removed = remove_stock_entry(
                product_name=stock.product_name,
                lot_code=stock.lot_code,
                quantity=Decimal(str(value)),
                reason=reason,
            )
        except Exception as exc:
            QMessageBox.warning(self, "Stoktan Düşülemedi", str(exc))
            return
        amount = format_quantity(Decimal(str(value)))
        self._show_undo((removed,), f"{stock.product_name}: {amount} {stock.unit} düşüldü.")
        self.reload_data()

    def _undo_last_removal(self) -> None:
        if not self._last_removal:
            return
        try:
            undo_removals(self._last_removal)
            if self._cooked_slot is not None:
                set_meal_cooked(self._cooked_slot, False)
        except Exception as exc:
            QMessageBox.warning(self, "Geri Alınamadı", str(exc))
            return
        self._last_removal = ()
        self.undo_bar.hide()
        self.reload_data()

    def _correct_selected_stock(self) -> None:
        stock = self._selected_stock()
        if stock is not None:
            self._correct_stock(stock)

    def _correct_stock(self, stock: StockRow) -> None:
        dialog = CorrectionDialog(stock, self)
        if not dialog.exec():
            return
        quantity, expires_on_iso = dialog.values()
        try:
            correct_stock_entry(
                product_name=stock.product_name,
                lot_code=stock.lot_code,
                quantity=quantity,
                expires_on_iso=expires_on_iso,
            )
        except Exception as exc:
            QMessageBox.warning(self, "Düzeltilemedi", str(exc))
            return
        # Düzeltmeden sonra eski düşümü geri almak miktarı yeniden bozar
        self._last_removal = ()
        self.undo_bar.hide()
        self.reload_data()

    def _review_selected(self, decision: Literal["approved", "rejected"]) -> None:
        row = self.tbl_quarantine.currentRow()
        if row < 0:
            QMessageBox.warning(self, "Seçim Gerekli", "Lütfen listeden bir kayıt seçin.")
            return
        id_item = self.tbl_quarantine.item(row, 0)
        if id_item is None:
            return
        qid = int(id_item.text())
        decide_quarantine(qid, decision=decision, note="UI inceleme")
        self.reload_data()


def outage_advice(product_names: list[str]) -> str:
    cold = list(dict.fromkeys(name for name in product_names if needs_cold(name)))
    if not cold:
        return (
            "Dolabınızda süt, et, yumurta gibi soğukta kalması gereken bir ürün görünmüyor. "
            "Tanınmayan ürünlerin etiketine bakın."
        )
    return (
        f"Soğukta kalması gereken {len(cold)} ürününüz var: {', '.join(cold)}. "
        "Kesintide buzdolabının kapağını açmayın. Kapalı bir buzdolabı yaklaşık 4 saat soğuk "
        "kalır; 6 saatlik kesintiden sonra bu ürünler bozulmuş olabilir, tadarak denemeyin."
    )


def apply_theme(app: QApplication) -> None:
    """Windows koyu temada olsa bile okunur, tutarlı açık renkler kullanır."""
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 10))
    role = QPalette.ColorRole
    colors = {
        role.Window: "#F6F2EA",
        role.WindowText: "#2B332C",
        role.Base: "#FFFFFF",
        role.AlternateBase: "#F7F3EA",
        role.Text: "#2B332C",
        role.Button: "#EFE9DD",
        role.ButtonText: "#26382C",
        role.ToolTipBase: "#FFFDF9",
        role.ToolTipText: "#2B332C",
        role.PlaceholderText: "#8A9388",
        role.Highlight: "#3E634D",
        role.HighlightedText: "#FFFDF9",
    }
    palette = QPalette()
    for color_role, value in colors.items():
        palette.setColor(color_role, QColor(value))
    app.setPalette(palette)


def run_app() -> int:
    app = QApplication(sys.argv)
    apply_theme(app)
    window = MainWindow()
    window.show()
    return app.exec()
