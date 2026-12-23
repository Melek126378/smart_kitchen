import sys
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Literal

from PySide6.QtCharts import QBarCategoryAxis, QBarSeries, QBarSet, QChart, QChartView, QValueAxis
from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPalette, QPixmap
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
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.core.ingredients import ALLERGENS_TR, fold_tr, ingredient_name
from app.ingest.barcode_adapter import (
    BarcodeCatalogEntry,
    save_catalog_entry,
)
from app.recipes.engine import RankedRecipe
from app.ui.camera_dialog import CameraCaptureDialog
from app.ui.crisis_actions import (
    trigger_malicious_receipt_crisis,
    trigger_outage_crisis,
    trigger_spoiled_lot_crisis,
)
from app.ui.dashboard_service import (
    DashboardSnapshot,
    StockRow,
    decide_quarantine,
    expiry_status,
    load_dashboard_snapshot,
)
from app.ui.household_service import load_household_allergens, save_household_allergens
from app.ui.photo_ingest_service import (
    ProductPhotoBundle,
    analyze_product_photos,
)
from app.ui.stock_entry_service import add_stock_entry, format_quantity, remove_stock_entry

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
QPushButton[nav="true"][active="true"] {
    background-color: #3E634D;
    color: #FFFDF9;
    border: 1px solid #3E634D;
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
QDoubleSpinBox, QComboBox, QDateEdit {
    min-height: 30px;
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
QLabel[chip="ok"], QLabel[chip="warn"] {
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
"""

_STOCK_ROW_HEIGHT = 36
_STATUS_COLORS = {"expired": ("#F6D9D5", "#7A2A23"), "soon": ("#FBE8C8", "#7A4A12")}


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Akıllı Mutfak Defteri")
        self.resize(1180, 740)
        self.setMinimumSize(960, 600)
        self._snapshot: DashboardSnapshot | None = None
        self._product_photos: list[Path] = []
        self._last_detected_barcode: str = ""
        self._expiry_needs_check = False
        self._last_detected_category: str = "Genel Mutfak"
        self._nav_buttons: list[QPushButton] = []

        root = QWidget(self)
        root.setObjectName("RootCanvas")
        self.setCentralWidget(root)
        self.setStyleSheet(APP_QSS)

        shell = QVBoxLayout(root)
        shell.setContentsMargins(20, 18, 20, 18)
        shell.setSpacing(14)

        shell.addWidget(self._build_header())
        shell.addWidget(self._build_nav_bar())

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_fridge_page())
        self.stack.addWidget(self._build_add_page())
        self.stack.addWidget(self._build_overview_page())
        self.stack.addWidget(self._build_security_page())
        self.stack.addWidget(self._build_crisis_page())
        self.stack.addWidget(self._build_settings_page())
        shell.addWidget(self.stack, stretch=1)

        self._set_active_tab(0)
        self.reload_data()

    def _build_header(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("HeroHeader")
        row = QHBoxLayout(frame)
        row.setContentsMargins(18, 14, 18, 14)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        title = QLabel("Akıllı Mutfak Defteri")
        title.setObjectName("BrandTitle")
        sub = QLabel(
            "Dolabında ne var, neyin tarihi yaklaşıyor ve bugün ne pişirebilirsin?"
        )
        sub.setObjectName("BrandSub")
        text_col.addWidget(title)
        text_col.addWidget(sub)
        row.addLayout(text_col, stretch=1)

        self.lbl_household = QLabel("Hane: Yükleniyor...")
        self.lbl_household.setStyleSheet(
            "background:#EAF0EC; color:#2D4737; padding:6px 12px; "
            "border-radius:999px; font-weight:600;"
        )
        self.btn_refresh = QPushButton("Verileri Yenile")
        self.btn_refresh.clicked.connect(self.reload_data)
        row.addWidget(self.lbl_household)
        row.addWidget(self.btn_refresh)
        return frame

    def _build_kpi_strip(self) -> QFrame:
        wrapper = QFrame()
        wrapper.setObjectName("Card")
        row = QHBoxLayout(wrapper)
        row.setContentsMargins(12, 12, 12, 12)
        row.setSpacing(12)

        self.kpi_stock, self.kpi_stock_sub = self._make_kpi_card(
            "Dolaptaki Kalem", "0", "Güncel kayıt"
        )
        self.kpi_quarantine, self.kpi_quarantine_sub = self._make_kpi_card(
            "İnceleme Bekleyen", "0", "Şüpheli fiş/girdi"
        )
        self.kpi_risk, self.kpi_risk_sub = self._make_kpi_card(
            "Kesinti Riski (6 saat)", "0", "Dikkat gereken ürün"
        )
        self.kpi_recipes, self.kpi_recipes_sub = self._make_kpi_card(
            "Bugünkü Öneriler", "0", "Dolaba uygun tarif"
        )

        for card in (self.kpi_stock, self.kpi_quarantine, self.kpi_risk, self.kpi_recipes):
            row.addWidget(card, stretch=1)
        return wrapper

    @staticmethod
    def _make_kpi_card(title: str, value: str, hint: str) -> tuple[QFrame, QLabel]:
        card = QFrame()
        card.setObjectName("KpiCard")
        col = QVBoxLayout(card)
        col.setContentsMargins(14, 10, 14, 10)
        col.setSpacing(2)
        lbl = QLabel(title.upper())
        lbl.setObjectName("KpiLabel")
        val = QLabel(value)
        val.setObjectName("KpiValue")
        val.setObjectName("KpiValue")
        sub = QLabel(hint)
        sub.setObjectName("MutedHint")
        col.addWidget(lbl)
        col.addWidget(val)
        col.addWidget(sub)
        card.setProperty("value_label", val)
        return card, sub

    @staticmethod
    def _set_kpi(card: QFrame, value: str, sub: str, sub_label: QLabel) -> None:
        val_lbl = card.property("value_label")
        if isinstance(val_lbl, QLabel):
            val_lbl.setText(value)
        sub_label.setText(sub)

    def _build_nav_bar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("Banner")
        row = QHBoxLayout(bar)
        row.setContentsMargins(10, 8, 10, 8)
        row.setSpacing(8)

        labels = [
            "Dolabım",
            "Ürün Ekle",
            "Genel Bakış",
            "Şüpheli Girdiler",
            "Demo",
            "Ayarlar",
        ]
        for idx, text in enumerate(labels):
            btn = QPushButton(text)
            btn.setProperty("nav", "true")
            btn.clicked.connect(lambda _checked=False, i=idx: self._set_active_tab(i))
            row.addWidget(btn)
            self._nav_buttons.append(btn)
        row.addStretch()
        return bar

    def _set_active_tab(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        for i, btn in enumerate(self._nav_buttons):
            btn.setProperty("active", "true" if i == index else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _build_overview_page(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(14)

        self.banner_status = QLabel(
            "Durum özeti: Veriler yüklendiğinde dolap, güvenlik ve kesinti özeti burada görünür."
        )
        self.banner_status.setWordWrap(True)
        banner = QFrame()
        banner.setObjectName("Banner")
        b_lay = QHBoxLayout(banner)
        b_lay.setContentsMargins(16, 12, 16, 12)
        b_lay.addWidget(self.banner_status)
        layout.addWidget(banner)
        layout.addWidget(self._build_kpi_strip())

        charts_row = QHBoxLayout()
        charts_row.setSpacing(14)

        waste_card = QFrame()
        waste_card.setObjectName("Card")
        w_lay = QVBoxLayout(waste_card)
        w_lay.addWidget(self._section_label(
            "Kesintide Bozulma Riski", "6 saatlik kesintide ürünün yüzde kaçı riskte?"
        ))
        self.waste_chart_view = QChartView()
        self.waste_chart_view.setMinimumHeight(290)
        self.waste_chart_view.setRenderHint(QPainter.RenderHint.Antialiasing)
        w_lay.addWidget(self.waste_chart_view)
        charts_row.addWidget(waste_card, stretch=1)

        div_card = QFrame()
        div_card.setObjectName("Card")
        d_lay = QVBoxLayout(div_card)
        d_lay.addWidget(self._section_label(
            "Tariflerin Dolaba Uyumu", "Malzemelerin yüzde kaçı dolapta?"
        ))
        self.diversity_chart_view = QChartView()
        self.diversity_chart_view.setMinimumHeight(290)
        self.diversity_chart_view.setRenderHint(QPainter.RenderHint.Antialiasing)
        d_lay.addWidget(self.diversity_chart_view)
        charts_row.addWidget(div_card, stretch=1)

        layout.addLayout(charts_row)

        layout.addStretch()
        scroll.setWidget(page)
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

    def _build_fridge_page(self) -> QWidget:
        scroll, layout = self._scroll_page()

        card = QFrame()
        card.setObjectName("Card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 14)

        top = QHBoxLayout()
        top.addWidget(
            self._section_label("Dolabım", "Tarihi en yakın olan üstte. Düşmek için satır seçin."),
            stretch=1,
        )
        self.inp_search = QLineEdit()
        self.inp_search.setPlaceholderText("Ürün ara")
        self.inp_search.setClearButtonEnabled(True)
        self.inp_search.setFixedWidth(220)
        self.inp_search.textChanged.connect(self._filter_stock)
        top.addWidget(self.inp_search)
        lay.addLayout(top)

        self.lbl_expiry_summary = QLabel()
        self.lbl_expiry_summary.setProperty("chip", "warn")
        lay.addWidget(self.lbl_expiry_summary, alignment=Qt.AlignmentFlag.AlignLeft)

        self.tbl_stock = self._make_table(
            ["Ürün", "Miktar", "Son Tüketim", "Durum", "Parti Kodu"]
        )
        header = self.tbl_stock.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tbl_stock.verticalHeader().setDefaultSectionSize(_STOCK_ROW_HEIGHT)
        self.tbl_stock.itemSelectionChanged.connect(self._update_stock_buttons)
        lay.addWidget(self.tbl_stock)

        self.lbl_stock_empty = QLabel("Dolap boş. İlk ürünü \"Ürün Ekle\" sekmesinden ekleyin.")
        self.lbl_stock_empty.setObjectName("EmptyState")
        self.lbl_stock_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.lbl_stock_empty)

        actions = QHBoxLayout()
        self.btn_consume = QPushButton("Tüket")
        self.btn_consume.setProperty("tone", "primary")
        self.btn_consume.clicked.connect(lambda: self._remove_selected_stock("consume"))
        self.btn_spoiled = QPushButton("Bozuldu")
        self.btn_spoiled.setProperty("tone", "danger")
        self.btn_spoiled.clicked.connect(lambda: self._remove_selected_stock("spoilage"))
        actions.addWidget(self.btn_consume)
        actions.addWidget(self.btn_spoiled)
        actions.addStretch()
        lay.addLayout(actions)
        self._update_stock_buttons()

        layout.addWidget(card)
        layout.addWidget(self._build_recipe_card())
        layout.addStretch()
        return scroll

    def _build_recipe_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("Card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.addWidget(
            self._section_label(
                "Dolaptakilerle Ne Pişer?",
                "Miktar hesaplanmaz. Tuz, su, sıvı yağ ve baharat evde var sayılır.",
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

    @staticmethod
    def _recipe_tile(recipe: RankedRecipe) -> QFrame:
        tile = QFrame()
        tile.setObjectName("RecipeCard")
        lay = QVBoxLayout(tile)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(4)

        top = QHBoxLayout()
        title = QLabel(recipe.title)
        title.setObjectName("RecipeTitle")
        title.setWordWrap(True)
        chip = QLabel(f"{len(recipe.missing)} eksik" if recipe.missing else "Hepsi var")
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
        return tile

    def _show_recipes(self, recipes: list[RankedRecipe]) -> None:
        while self.recipe_grid.count():
            item = self.recipe_grid.takeAt(0)
            widget = item.widget() if item is not None else None
            if widget is not None:
                widget.hide()
                widget.deleteLater()
        if not recipes:
            empty = QLabel(
                "Dolaptakilere uyan tarif yok. Pirinç, yumurta, domates gibi temel "
                "malzemeler ekledikçe öneriler burada görünür."
            )
            empty.setObjectName("EmptyState")
            empty.setWordWrap(True)
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.recipe_grid.addWidget(empty, 0, 0, 1, 2)
            return
        for idx, recipe in enumerate(recipes):
            self.recipe_grid.addWidget(self._recipe_tile(recipe), idx // 2, idx % 2)

    def _show_stock(self, rows: list[StockRow]) -> None:
        today = date.today()
        self.tbl_stock.clearSelection()
        self.tbl_stock.setRowCount(len(rows))
        attention = 0
        for r_idx, stock in enumerate(rows):
            status, level = expiry_status(stock.expires_on, today)
            attention += level != "ok"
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

        self.lbl_expiry_summary.setText(f"{attention} ürünün tarihi geçti veya yaklaşıyor")
        self.lbl_expiry_summary.setVisible(attention > 0)
        self.lbl_stock_empty.setVisible(not rows)
        self.tbl_stock.setVisible(bool(rows))
        shown = min(max(len(rows), 3), 10)
        header_height = max(self.tbl_stock.horizontalHeader().sizeHint().height(), 36)
        self.tbl_stock.setFixedHeight(header_height + shown * _STOCK_ROW_HEIGHT + 6)
        self._filter_stock(self.inp_search.text())
        self._update_stock_buttons()

    def _filter_stock(self, text: str) -> None:
        needle = fold_tr(text.strip())
        self.tbl_stock.clearSelection()
        for row in range(self.tbl_stock.rowCount()):
            item = self.tbl_stock.item(row, 0)
            name = fold_tr(item.text()) if item is not None else ""
            self.tbl_stock.setRowHidden(row, needle not in name)

    def _update_stock_buttons(self) -> None:
        selected = self._selected_stock() is not None
        self.btn_consume.setEnabled(selected)
        self.btn_spoiled.setEnabled(selected)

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

        self.txt_analysis_result = QTextEdit()
        self.txt_analysis_result.setReadOnly(True)
        self.txt_analysis_result.setFixedHeight(130)
        photo_lay.addWidget(self.txt_analysis_result)

        layout.addWidget(self._build_entry_form())
        layout.insertWidget(0, photo_card)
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
        lay.addSpacing(6)
        lay.addWidget(self.btn_add_stock, alignment=Qt.AlignmentFlag.AlignRight)
        return card

    def _build_settings_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        card = QFrame()
        card.setObjectName("Card")
        lay = QVBoxLayout(card)
        lay.addWidget(
            self._section_label(
                "Hanedeki Alerjenler", "Seçtiklerini içeren tarifler önerilmez."
            )
        )
        grid = QGridLayout()
        self._allergen_boxes: dict[str, QCheckBox] = {}
        selected = set(load_household_allergens())
        for idx, (code, name) in enumerate(ALLERGENS_TR.items()):
            box = QCheckBox(name)
            box.setChecked(code in selected)
            self._allergen_boxes[code] = box
            grid.addWidget(box, idx // 2, idx % 2)
        lay.addLayout(grid)
        warning = QLabel(
            "Bu süzgeç yalnızca tarifteki temel malzemelere bakar. Paketli ürünlerdeki katkı ve "
            "eser miktar bilgisini her zaman etiketten kontrol edin."
        )
        warning.setObjectName("MutedHint")
        warning.setWordWrap(True)
        lay.addWidget(warning)
        self.btn_save_settings = QPushButton("Kaydet")
        self.btn_save_settings.setProperty("tone", "primary")
        self.btn_save_settings.clicked.connect(self._save_settings)
        lay.addWidget(self.btn_save_settings, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(card)
        layout.addStretch()
        return page

    def _save_settings(self) -> None:
        codes = [code for code, box in self._allergen_boxes.items() if box.isChecked()]
        try:
            save_household_allergens(codes)
        except Exception as exc:
            QMessageBox.warning(self, "Ayarlar Kaydedilemedi", str(exc))
            return
        self.reload_data()
        QMessageBox.information(self, "Kaydedildi", "Alerjen ayarları güncellendi.")

    def _build_security_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(12)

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

        cards = QHBoxLayout()
        cards.setSpacing(14)

        cards.addWidget(
            self._scenario_card(
                "Bozuk Parti Yayılımı",
                "Bir malzeme partisinin bozulduğunu varsayar ve etkilenen alt ürünleri listeler.",
                "Bozuk Parti Enjekte Et",
                "danger",
                self._run_spoiled_lot_crisis,
            )
        )
        cards.addWidget(
            self._scenario_card(
                "Hileli / Şüpheli Fiş",
                "IBAN veya sistem talimatı gizleyen fiş metnini karantinaya alır.",
                "Hileli Fiş Yükle",
                "warn",
                self._run_malicious_receipt_crisis,
            )
        )
        cards.addWidget(
            self._scenario_card(
                "6 Saat Elektrik Kesintisi",
                "Sıcaklık yükseldiğinde hangi ürünlerin önce tüketilmesi gerektiğini hesaplar.",
                "6 Saat Kesinti Simüle Et",
                "primary",
                self._run_outage_sim,
            )
        )
        layout.addLayout(cards)

        log_card = QFrame()
        log_card.setObjectName("Card")
        log_lay = QVBoxLayout(log_card)
        log_lay.addWidget(self._section_label("Son Kriz Raporu", "Uygulanan senaryonun sade özeti"))
        self.lbl_crisis_log = QLabel("Henüz bir kriz senaryosu çalıştırılmadı.")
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

    @staticmethod
    def _show_percent_bars(
        view: QChartView, bars: list[tuple[str, float]], color: str, empty_text: str
    ) -> None:
        bar_set = QBarSet("%")
        bar_set.setColor(QColor(color))
        for _name, value in bars:
            bar_set.append(value)
        series = QBarSeries()
        series.append(bar_set)

        chart = QChart()
        chart.setBackgroundBrush(QColor("#FFFDF9"))
        chart.legend().setVisible(False)
        chart.addSeries(series)
        axis_x = QBarCategoryAxis()
        axis_x.append([name for name, _value in bars] or [empty_text])
        axis_y = QValueAxis()
        axis_y.setRange(0, 100)
        axis_y.setLabelFormat("%.0f%%")
        chart.addAxis(axis_x, Qt.AlignmentFlag.AlignBottom)
        chart.addAxis(axis_y, Qt.AlignmentFlag.AlignLeft)
        series.attachAxis(axis_x)
        series.attachAxis(axis_y)
        view.setChart(chart)

    def reload_data(self, *, outage_hours: int = 6) -> None:
        snap = load_dashboard_snapshot(outage_hours=outage_hours, use_ollama=False)
        self._snapshot = snap
        self.lbl_household.setText(f"Hane: {snap.household_name}")

        pending_q = sum(1 for q in snap.quarantine_rows if q.status == "quarantined")
        self._set_kpi(
            self.kpi_stock,
            str(len(snap.stock_rows)),
            "Aktif stok satırı",
            self.kpi_stock_sub,
        )
        self._set_kpi(
            self.kpi_quarantine,
            str(pending_q),
            f"Toplam {len(snap.quarantine_rows)} kayıt",
            self.kpi_quarantine_sub,
        )
        self._set_kpi(
            self.kpi_risk,
            str(snap.outage.total_at_risk_items),
            f"{outage_hours} saatlik senaryo",
            self.kpi_risk_sub,
        )
        self._set_kpi(
            self.kpi_recipes,
            str(len(snap.recipes)),
            "Dolaba uygun tarif",
            self.kpi_recipes_sub,
        )

        self.banner_status.setText(
            f"Durum özeti: Dolapta {len(snap.stock_rows)} kayıt var, "
            f"{pending_q} şüpheli girdi onay bekliyor, "
            f"{outage_hours} saatlik kesintide {snap.outage.total_at_risk_items} ürün riskli."
        )

        self._show_stock(snap.stock_rows)
        self._show_recipes(snap.recipes)
        allergen_names = [ALLERGENS_TR.get(code, code) for code in load_household_allergens()]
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

        self._update_waste_chart(snap)
        self._update_diversity_chart(snap)

    def _update_waste_chart(self, snap: DashboardSnapshot) -> None:
        names = {row.product_id: row.product_name for row in snap.stock_rows}
        # Birimler farklı olduğu için miktar yerine ürünün riskli yüzdesi gösterilir.
        risks: dict[str, float] = {}
        for item in snap.outage.items:
            name = names.get(item.product_id, f"#{item.product_id}")[:16]
            share = float(item.at_risk_qty / item.quantity) * 100.0 if item.quantity else 0.0
            risks[name] = max(risks.get(name, 0.0), share)
        bars = sorted(risks.items(), key=lambda pair: -pair[1])[:5]
        self._show_percent_bars(self.waste_chart_view, bars, "#C46D3B", "Riskli ürün yok")

    def _update_diversity_chart(self, snap: DashboardSnapshot) -> None:
        bars = [(recipe.title[:16], recipe.stock_coverage * 100.0) for recipe in snap.recipes[:5]]
        self._show_percent_bars(self.diversity_chart_view, bars, "#3E634D", "Öneri yok")

    def _run_spoiled_lot_crisis(self) -> None:
        report = trigger_spoiled_lot_crisis()
        self.reload_data()
        self.lbl_crisis_log.setText(f"[Bozuk Parti] {report.summary}")
        QMessageBox.information(self, "Bozuk Parti Raporu", report.summary)

    def _run_malicious_receipt_crisis(self) -> None:
        report = trigger_malicious_receipt_crisis()
        self.reload_data()
        self.lbl_crisis_log.setText(f"[Şüpheli Fiş] {report.summary}")
        QMessageBox.warning(self, "Şüpheli Fiş Karantinada", report.summary)

    def _run_outage_sim(self) -> None:
        report = trigger_outage_crisis(outage_hours=6)
        self.reload_data(outage_hours=6)
        self.lbl_crisis_log.setText(f"[Elektrik Kesintisi] {report.summary}")
        QMessageBox.information(self, "Kesinti Simülasyonu", report.summary)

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
        self._expiry_needs_check = False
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
        self.lbl_photo_status.setText("Etiket okunuyor, bu biraz sürebilir...")
        self.lbl_photo_status.repaint()
        bundle = ProductPhotoBundle(photos=tuple(self._product_photos))
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            draft = analyze_product_photos(bundle)
        finally:
            QApplication.restoreOverrideCursor()
        self._expiry_needs_check = draft.expiry_iso_hint is None
        hints_txt = ", ".join(draft.detected_hints) if draft.detected_hints else "Yok"
        summary = (
            f"Fotoğraf: {draft.photo_count} | Kategori: {draft.category} | "
            f"Güven: {draft.confidence} | İpuçları: {hints_txt}"
        )
        self.lbl_photo_status.setText(summary)
        detail = draft.summary_text
        if hasattr(self, "txt_analysis_result"):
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

        if filled:
            detail = f"{detail}\nOtomatik doldurulan alanlar: {', '.join(filled)}"

        self._last_detected_category = draft.category or "Genel Mutfak"
        self._last_detected_barcode = draft.barcode
        self._refresh_photo_list()
        QMessageBox.information(self, "Fotoğraf Analiz Özeti", detail)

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
                "SKT Okunamadı",
                f"Fotoğraftan tarih okunamadı. {shown} tarihiyle kaydedilsin mi?",
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        qty = Decimal(str(self.inp_qty.value()))
        exp_iso = self.inp_exp.date().toString("yyyy-MM-dd")
        effective_lot = lot
        if not effective_lot:
            barcode_tail = self._last_detected_barcode[-6:] if self._last_detected_barcode else ""
            stamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
            exp_tail = self.inp_exp.date().toString("yyMMdd")
            effective_lot = f"LOT-{barcode_tail}-{exp_tail}" if barcode_tail else f"AUTO-{stamp}"
        try:
            ledger_id = add_stock_entry(
                product_name=product,
                lot_code=effective_lot,
                quantity=qty,
                expires_on_iso=exp_iso,
                unit=self.inp_unit.currentText(),
            )
        except Exception as exc:
            QMessageBox.warning(self, "Kayıt Eklenemedi", str(exc))
            return

        self.inp_product.clear()
        self.inp_lot.clear()
        self.inp_qty.setValue(1.0)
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
        self._clear_photos()
        self.inp_unit.setCurrentIndex(0)
        self.reload_data()
        QMessageBox.information(
            self,
            "Kaydedildi",
            f"{product} dolaba eklendi (kayıt #{ledger_id}).",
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
        title = "Tüket" if reason == "consume" else "Bozuldu"
        stock = self._selected_stock()
        if stock is None:
            QMessageBox.warning(self, "Seçim Gerekli", "Önce listeden bir ürün seçin.")
            return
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
            remove_stock_entry(
                product_name=stock.product_name,
                lot_code=stock.lot_code,
                quantity=Decimal(str(value)),
                reason=reason,
            )
        except Exception as exc:
            QMessageBox.warning(self, "Stoktan Düşülemedi", str(exc))
            return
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
