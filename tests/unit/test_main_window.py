import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.ui import dashboard_service, main_window, stock_entry_service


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


def test_add_and_consume_from_window(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _app = QApplication.instance() or QApplication([])
    engine = create_engine(f"sqlite:///{(tmp_path / 'ui.db').as_posix()}", future=True)
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, class_=Session)
    monkeypatch.setattr(dashboard_service, "SessionLocal", factory)
    monkeypatch.setattr(stock_entry_service, "SessionLocal", factory)
    monkeypatch.setattr(main_window, "QMessageBox", _FakeMessageBox)
    monkeypatch.setattr(main_window, "QInputDialog", _FakeInputDialog)

    window = main_window.MainWindow()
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

    window.close()
    engine.dispose()
