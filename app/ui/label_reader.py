from PySide6.QtCore import QObject, QThread, Signal

from app.ui.photo_ingest_service import ProductPhotoBundle, analyze_product_photos


class _ReadingCancelled(Exception):
    """Kullanıcı okumayı iptal etti."""


class LabelReader(QThread):
    """Etiketleri arka planda okur. Sinyallerdeki ilk değer, hangi okumaya ait olduğudur."""

    progress = Signal(int, int, int)
    done = Signal(int, object)
    failed = Signal(int, str)

    def __init__(self, token: int, bundle: ProductPhotoBundle, parent: QObject) -> None:
        super().__init__(parent)
        self._token = token
        self._bundle = bundle

    def _report(self, current: int, total: int) -> None:
        if self.isInterruptionRequested():
            raise _ReadingCancelled
        self.progress.emit(self._token, current, total)

    def run(self) -> None:
        try:
            draft = analyze_product_photos(self._bundle, on_progress=self._report)
        except _ReadingCancelled:
            return
        except Exception as exc:
            self.failed.emit(self._token, str(exc))
            return
        self.done.emit(self._token, draft)
