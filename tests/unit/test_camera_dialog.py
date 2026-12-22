import os
from pathlib import Path
from typing import cast

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSize
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication, QDialog

from app.ui import camera_dialog
from app.ui.camera_dialog import CameraCaptureDialog


def _get_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return cast(QApplication, app)


def test_camera_dialog_fallback_when_no_camera(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _get_qapp()
    monkeypatch.setattr(camera_dialog, "HAS_MULTIMEDIA", False)

    save_dir = tmp_path / "captured"
    dlg = CameraCaptureDialog(save_dir)

    assert save_dir.exists()
    assert dlg.captured_path is None
    assert not dlg.btn_snap.isEnabled()

    dlg.close()


def test_camera_dialog_saves_captured_image(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _get_qapp()
    monkeypatch.setattr(camera_dialog, "HAS_MULTIMEDIA", False)

    accepted = {"value": False}

    def fake_accept(self: QDialog) -> None:
        accepted["value"] = True

    monkeypatch.setattr(CameraCaptureDialog, "accept", fake_accept)

    save_dir = tmp_path / "captured"
    dlg = CameraCaptureDialog(save_dir)

    image = QImage(QSize(64, 48), QImage.Format.Format_RGB32)
    image.fill(QColor("#2D4737"))

    dlg._on_image_captured(1, image)

    assert accepted["value"] is True
    assert dlg.captured_path is not None
    assert dlg.captured_path.exists()
    assert dlg.captured_path.suffix == ".jpg"
    assert dlg.captured_path.parent == save_dir

    dlg.close()
