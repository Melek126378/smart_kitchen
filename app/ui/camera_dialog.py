from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent, QImage
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

try:
    from PySide6.QtMultimedia import (
        QCamera,
        QImageCapture,
        QMediaCaptureSession,
        QMediaDevices,
    )
    from PySide6.QtMultimediaWidgets import QVideoWidget

    HAS_MULTIMEDIA = True
except Exception:
    HAS_MULTIMEDIA = False


class CameraCaptureDialog(QDialog):
    def __init__(self, save_dir: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Ürün Fotoğrafı Çek")
        self.resize(640, 480)
        self._save_dir = save_dir
        self._save_dir.mkdir(parents=True, exist_ok=True)
        self.captured_path: Path | None = None

        layout = QVBoxLayout(self)
        self._camera: QCamera | None = None
        self._capture: QImageCapture | None = None
        self._session: QMediaCaptureSession | None = None

        if HAS_MULTIMEDIA and QMediaDevices.videoInputs():
            view = QVideoWidget(self)
            layout.addWidget(view, stretch=1)

            self._camera = QCamera(QMediaDevices.defaultVideoInput())
            self._capture = QImageCapture()
            self._session = QMediaCaptureSession()
            self._session.setCamera(self._camera)
            self._session.setImageCapture(self._capture)
            self._session.setVideoOutput(view)
            self._capture.imageCaptured.connect(self._on_image_captured)
            self._camera.start()
        else:
            msg = QLabel(
                "Kullanılabilir kamera bulunamadı veya QtMultimedia yüklü değil.\n"
                "İstersen pencereyi kapatıp 'Fotoğraf Ekle (Çoklu)' ile galeriden seçebilirsin."
            )
            msg.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(msg, stretch=1)

        btn_row = QHBoxLayout()
        self.btn_snap = QPushButton("Fotoğraf Çek")
        self.btn_snap.setEnabled(self._capture is not None)
        self.btn_snap.clicked.connect(self._snap)

        btn_close = QPushButton("Kapat")
        btn_close.clicked.connect(self.reject)

        btn_row.addStretch()
        btn_row.addWidget(self.btn_snap)
        btn_row.addWidget(btn_close)
        layout.addLayout(btn_row)

    def _snap(self) -> None:
        if self._capture is None:
            return
        self._capture.capture()

    def _on_image_captured(self, _request_id: int, image: QImage) -> None:
        if image.isNull():
            QMessageBox.warning(self, "Kamera", "Görüntü yakalanamadı.")
            return
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        target = self._save_dir / f"cam_{stamp}.jpg"
        image.save(str(target), quality=90)
        self.captured_path = target
        self.accept()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._camera is not None:
            self._camera.stop()
        super().closeEvent(event)