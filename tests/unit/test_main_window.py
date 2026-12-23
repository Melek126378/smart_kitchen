import os
from collections.abc import Iterator
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QByteArray
from PySide6.QtGui import QPalette
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox, QPushButton
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.ingredients import INGREDIENTS
from app.db.base import Base
from app.ui import (
    art,
    cooking_service,
    crisis_actions,
    dashboard_service,
    household_service,
    label_reader,
    main_window,
    menu_service,
    shopping_service,
    spending_service,
    stock_entry_service,
    summary_service,
)
from app.ui.photo_ingest_service import ProductPhotoBundle, analyze_product_photos
from app.ui.recipe_dialogs import CookDialog, RecipeDialog
from app.ui.widgets import CorrectionDialog, ProductCard


class _FakeMessageBox:
    StandardButton = QMessageBox.StandardButton

    @staticmethod
    def question(*_args: object) -> QMessageBox.StandardButton:
        return QMessageBox.StandardButton.Yes

    @staticmethod
    def information(*_args: object) -> None: ...

    @staticmethod
    def warning(_parent: object, title: str, text: str) -> None:
        raise AssertionError(f"{title}: {text}")


class _FakeInputDialog:
    @staticmethod
    def getDouble(*_args: object) -> tuple[float, bool]:
        return 200.0, True


@pytest.fixture
def window(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Iterator[main_window.MainWindow]:
    _app = QApplication.instance() or QApplication([])
    engine = create_engine(f"sqlite:///{(tmp_path / 'ui.db').as_posix()}", future=True)
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, class_=Session)
    monkeypatch.setattr(dashboard_service, "SessionLocal", factory)
    monkeypatch.setattr(stock_entry_service, "SessionLocal", factory)
    monkeypatch.setattr(household_service, "SessionLocal", factory)
    monkeypatch.setattr(summary_service, "SessionLocal", factory)
    monkeypatch.setattr(cooking_service, "SessionLocal", factory)
    monkeypatch.setattr(shopping_service, "SessionLocal", factory)
    monkeypatch.setattr(menu_service, "SessionLocal", factory)
    monkeypatch.setattr(spending_service, "SessionLocal", factory)
    monkeypatch.setattr(crisis_actions, "SessionLocal", factory)
    monkeypatch.setattr(main_window, "QMessageBox", _FakeMessageBox)
    monkeypatch.setattr(main_window, "QInputDialog", _FakeInputDialog)

    win = main_window.MainWindow()
    yield win
    win.close()
    engine.dispose()


def test_add_and_consume_from_window(window: main_window.MainWindow) -> None:
    window.inp_product.setText("Pirinç")
    window.inp_lot.setText("L-7")
    window.inp_qty.setValue(500)
    window.inp_unit.setCurrentText("g")
    window._handle_add_stock()

    def cells() -> list[str]:
        items = [window.tbl_stock.item(0, col) for col in (0, 4, 1)]
        return [item.text() if item is not None else "" for item in items]

    assert cells() == ["Pirinç", "L-7", "500 g"]
    window.tbl_stock.selectRow(0)
    window._remove_selected_stock("consume")
    assert cells() == ["Pirinç", "L-7", "300 g"]


def test_barcode_is_forgotten_when_photos_are_cleared(window: main_window.MainWindow) -> None:
    window._last_detected_barcode = "8682214709058"
    window._clear_photos()
    assert window._last_detected_barcode == ""


def test_recipes_follow_stock_and_allergen_settings(window: main_window.MainWindow) -> None:
    def titles() -> list[str]:
        found: list[str] = []
        for index in range(window.recipe_grid.count()):
            tile = window.recipe_grid.itemAt(index).widget()
            label = tile.findChild(QLabel, "RecipeTitle")
            if isinstance(label, QLabel):
                found.append(label.text())
        return found

    assert titles() == []
    window.inp_product.setText("Yayla Osmancık Pirinç")
    window._handle_add_stock()
    assert "Tereyağlı Pirinç Pilavı" in titles()

    window._allergen_boxes["milk"].setChecked(True)
    window._save_settings()
    assert titles() == ["Tofu Wok"]


def test_search_hides_other_rows_and_buttons_follow_selection(
    window: main_window.MainWindow,
) -> None:
    for name in ("Pirinç", "Süt"):
        window.inp_product.setText(name)
        window._handle_add_stock()
    assert not window.btn_consume.isEnabled()
    window.tbl_stock.selectRow(0)
    assert window.btn_consume.isEnabled()

    window.inp_search.setText("PİRİNÇ")
    hidden: dict[str, bool] = {}
    for row in range(2):
        item = window.tbl_stock.item(row, 0)
        assert item is not None
        hidden[item.text()] = window.tbl_stock.isRowHidden(row)
    assert hidden == {"Pirinç": False, "Süt": True}
    assert not window.btn_consume.isEnabled()


@pytest.mark.parametrize(
    ("days", "expected"),
    [
        (-1, ("Tarihi geçti", "expired")),
        (0, ("Bugün son gün", "soon")),
        (5, ("5 gün kaldı", "soon")),
        (6, ("6 gün kaldı", "ok")),
    ],
)
def test_expiry_status(days: int, expected: tuple[str, str]) -> None:
    today = date(2026, 12, 23)
    assert dashboard_service.expiry_status(today + timedelta(days=days), today) == expected


def test_theme_applies() -> None:
    app = QApplication.instance() or QApplication([])
    assert isinstance(app, QApplication)
    main_window.apply_theme(app)
    assert app.palette().color(QPalette.ColorRole.Window).name() == "#f6f2ea"


def test_card_actions_and_headline(window: main_window.MainWindow) -> None:
    assert window.lbl_hero_title.text() == "Dolabınız sizi bekliyor"
    window.inp_product.setText("Bulgur")
    window.inp_qty.setValue(500)
    window.inp_unit.setCurrentText("g")
    window._handle_add_stock()
    assert window.card_grid.visible_count == 1
    assert window.lbl_hero_title.text() == "Dolabınız iyi durumda"

    card = window.card_grid.findChild(ProductCard)
    assert isinstance(card, ProductCard)
    next(b for b in card.findChildren(QPushButton) if b.text() == "Tüket").click()
    quantity = window.tbl_stock.item(0, 1)
    assert quantity is not None and quantity.text() == "300 g"

    window.inp_search.setText("yok böyle ürün")
    assert window.card_grid.visible_count == 0


def test_every_page_and_view_opens(window: main_window.MainWindow) -> None:
    for page in range(window.stack.count()):
        window._set_active_tab(page)
        assert window.stack.currentIndex() == page
    window._set_stock_view(False)
    window._set_stock_view(True)


def test_figures_are_valid_and_match_products() -> None:
    for body in art.FIGURES.values():
        assert QSvgRenderer(QByteArray(art.svg_document(body, 48, 48))).isValid()
    assert set(art._TOKEN_FIGURES) == set(INGREDIENTS)
    assert set(art._TOKEN_FIGURES.values()) <= set(art.FIGURES)
    assert art.figure_for_product("Yayla Osmancık Pirinç") == "sack"
    assert art.figure_for_product("Bizim Vatan Tatlı Ketçap") == "ketchup"
    assert art.figure_for_product("Bilinmeyen Şey") == "jar"


def test_removal_can_be_undone(window: main_window.MainWindow) -> None:
    window.inp_product.setText("Bulgur")
    window.inp_qty.setValue(500)
    window.inp_unit.setCurrentText("g")
    window._handle_add_stock()
    window.tbl_stock.selectRow(0)
    window._remove_selected_stock("consume")
    window._undo_last_removal()
    quantity = window.tbl_stock.item(0, 1)
    assert quantity is not None and quantity.text() == "500 g"


def test_label_is_read_in_background(
    window: main_window.MainWindow, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    empty = analyze_product_photos(ProductPhotoBundle())
    draft = replace(empty, product_name="Kefir", expiry_iso_hint="2027-03-24")
    monkeypatch.setattr(label_reader, "analyze_product_photos", lambda *_a, **_k: draft)
    app = QApplication.instance()
    assert app is not None

    window._product_photos = [tmp_path / "a.jpg"]
    window._analyze_selected_photos()
    reader = window._reader
    assert reader is not None and reader.wait(5000)
    app.processEvents()
    assert window.inp_product.text() == "Kefir"
    assert window.inp_exp.date().toString("yyyy-MM-dd") == "2027-03-24"

    window.inp_product.clear()
    window._analyze_selected_photos()
    reader = window._reader
    window._cancel_reading()
    assert reader is not None and reader.wait(5000)
    app.processEvents()
    assert window.inp_product.text() == ""


def test_correction_dialog_returns_values(window: main_window.MainWindow) -> None:
    row = dashboard_service.StockRow(1, "Süt", "L", Decimal("9.5"), "g", date(2026, 12, 30))
    dialog = CorrectionDialog(row, window)
    dialog.spin.setValue(1000)
    assert dialog.values() == (Decimal("1000.0"), "2026-12-30")


def test_custom_allergen_can_be_added_and_removed(window: main_window.MainWindow) -> None:
    window.inp_product.setText("Çilekli Reçel")
    window._handle_add_stock()

    window.inp_allergen.setText("çilek")
    window._add_custom_allergen()
    assert household_service.load_household_allergens() == ["çilek"]
    assert window._snapshot is not None
    assert window._snapshot.stock_rows[0].allergens == ("çilek",)

    window.inp_allergen.setText("süt")
    window._add_custom_allergen()
    assert window._allergen_boxes["milk"].isChecked()
    window._remove_custom_allergen("çilek")
    assert household_service.load_household_allergens() == ["milk"]


def test_usage_summary_ignores_undone_removals(window: main_window.MainWindow) -> None:
    window.inp_product.setText("Süt")
    window.inp_qty.setValue(900)
    window.inp_unit.setCurrentText("ml")
    window._handle_add_stock()
    for reason in ("consume", "spoilage"):
        window.tbl_stock.selectRow(0)
        window._remove_selected_stock(reason)
    usage = summary_service.load_usage_summary()
    assert (usage.used_count, usage.spoiled_count) == (1, 1)
    assert usage.most_spoiled == (("Süt", 1),)
    window._undo_last_removal()
    assert summary_service.load_usage_summary().spoiled_count == 0


def test_recipe_opens_scales_and_updates_stock(window: main_window.MainWindow) -> None:
    window.inp_product.setText("Pirinç")
    window.inp_qty.setValue(500)
    window.inp_unit.setCurrentText("g")
    window._handle_add_stock()
    assert window._snapshot is not None
    rows = window._snapshot.stock_rows
    recipe = next(r for r in window._snapshot.recipes if r.recipe_id == "R-PILAV")

    dialog = RecipeDialog(recipe, rows, 2, window)
    assert dialog.plans[0].need_text == "150 g"
    dialog.spin_servings.setValue(4)
    assert dialog.plans[0].need_text == "300 g"

    amounts = CookDialog(dialog.plans, window).amounts()
    assert [quantity for _row, quantity in amounts] == [Decimal("300.0")]
    window._finish_cooking(recipe.title, amounts)
    quantity = window.tbl_stock.item(0, 1)
    assert quantity is not None and quantity.text() == "200 g"
    window._undo_last_removal()
    quantity = window.tbl_stock.item(0, 1)
    assert quantity is not None and quantity.text() == "500 g"


def test_missing_ingredient_goes_to_list_and_then_to_fridge(
    window: main_window.MainWindow,
) -> None:
    window.inp_product.setText("Pirinç")
    window.inp_qty.setValue(500)
    window.inp_unit.setCurrentText("g")
    window._handle_add_stock()
    assert window._snapshot is not None
    recipe = next(r for r in window._snapshot.recipes if r.recipe_id == "R-PILAV")
    dialog = RecipeDialog(
        recipe, window._snapshot.stock_rows, 4, window, on_shop=window._add_to_shopping
    )
    dialog._send_to_shopping()
    assert not dialog.btn_shop.isEnabled()

    [item] = shopping_service.load_shopping_list()
    assert (item.name, item.amount_text) == ("Tereyağı", "40 g")
    window._start_buying(item)
    assert window.stack.currentIndex() == main_window._PAGE_ADD
    assert (window.inp_product.text(), window.inp_unit.currentText()) == ("Tereyağı", "g")
    window._handle_add_stock()
    assert shopping_service.load_shopping_list() == []
    assert {row.product_name for row in window._snapshot.stock_rows} == {"Pirinç", "Tereyağı"}


def test_daily_menu_is_created_cooked_and_undone(window: main_window.MainWindow) -> None:
    window.inp_product.setText("Yumurta")
    window.inp_qty.setValue(10)
    window._handle_add_stock()
    assert window.fridge_only_grid.count() == 1

    window._create_menu(False)
    breakfast = window._menu_views[0]
    assert breakfast.meal is not None and breakfast.recipe is not None
    assert breakfast.recipe.title == "Sade Omlet"

    amounts = CookDialog(list(breakfast.plans), window).amounts()
    window._finish_cooking(breakfast.recipe.title, amounts, "breakfast")
    meal = window._menu_views[0].meal
    assert meal is not None and meal.cooked
    window._undo_last_removal()
    meal = window._menu_views[0].meal
    assert meal is not None and not meal.cooked


def test_price_is_saved_and_demo_explains_itself(window: main_window.MainWindow) -> None:
    window.inp_product.setText("Günlük Süt")
    window.inp_price.setValue(42.5)
    window._handle_add_stock()
    assert window.inp_price.value() == 0
    [item] = spending_service.load_spending().this_month
    assert item.price == Decimal("42.5")
    window._edit_price(item)
    assert spending_service.load_spending().months[-1].total == Decimal("200")

    window._run_outage_sim()
    assert "Günlük Süt" in window.lbl_crisis_log.text()
    window._run_spoiled_lot_crisis()
    assert "L-SAUCE-02" in window.lbl_crisis_log.text()
    window._run_malicious_receipt_crisis()
    assert "Şüpheli Girdiler" in window.lbl_crisis_log.text()
