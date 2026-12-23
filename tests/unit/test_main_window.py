import os
from collections.abc import Iterator
from datetime import date, timedelta
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QApplication, QLabel
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.ui import dashboard_service, household_service, main_window, stock_entry_service


class _FakeMessageBox:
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
