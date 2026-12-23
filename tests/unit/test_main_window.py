import os
from collections.abc import Iterator
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication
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
        items = [window.tbl_stock.item(0, col) for col in range(3)]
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
        items = [window.tbl_recipes.item(r, 0) for r in range(window.tbl_recipes.rowCount())]
        return [item.text() for item in items if item is not None]

    assert titles() == []
    window.inp_product.setText("Yayla Osmancık Pirinç")
    window._handle_add_stock()
    assert "Tereyağlı Pirinç Pilavı" in titles()

    window._allergen_boxes["milk"].setChecked(True)
    window._save_settings()
    assert titles() == ["Tofu Wok"]
