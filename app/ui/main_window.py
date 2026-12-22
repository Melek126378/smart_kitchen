import sys
from typing import Literal

from PySide6.QtCharts import QBarCategoryAxis, QBarSeries, QBarSet, QChart, QChartView, QValueAxis
from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.ui.crisis_actions import (
    trigger_malicious_receipt_crisis,
    trigger_outage_crisis,
    trigger_spoiled_lot_crisis,
)
from app.ui.dashboard_service import DashboardSnapshot, decide_quarantine, load_dashboard_snapshot


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Akıllı Mutfak — Güvenlik, Simülasyon ve Çeşitlilik")
        self.resize(1220, 780)
        self._snapshot: DashboardSnapshot | None = None

        root = QWidget(self)
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)

        # Üst bar: canlı kriz aksiyonları ve yenileme
        top_bar = QHBoxLayout()
        self.lbl_household = QLabel("Hane: -")
        self.btn_spoil_lot = QPushButton("Bozuk Parti Enjekte Et")
        self.btn_bad_receipt = QPushButton("Hileli Fiş Yükle")
        self.btn_outage = QPushButton("6 Saat Kesinti")
        self.btn_refresh = QPushButton("Yenile")

        self.btn_spoil_lot.clicked.connect(self._run_spoiled_lot_crisis)
        self.btn_bad_receipt.clicked.connect(self._run_malicious_receipt_crisis)
        self.btn_outage.clicked.connect(self._run_outage_sim)
        self.btn_refresh.clicked.connect(self.reload_data)

        top_bar.addWidget(self.lbl_household)
        top_bar.addStretch()
        top_bar.addWidget(self.btn_spoil_lot)
        top_bar.addWidget(self.btn_bad_receipt)
        top_bar.addWidget(self.btn_outage)
        top_bar.addWidget(self.btn_refresh)
        layout.addLayout(top_bar)

        # Orta alan: Stok + Karantina tabloları
        tables_row = QHBoxLayout()

        stock_box = QVBoxLayout()
        stock_box.addWidget(QLabel("Güncel Stok Projeksiyonu"))
        self.tbl_stock = QTableWidget(0, 4)
        self.tbl_stock.setHorizontalHeaderLabels(["Ürün ID", "Lot", "Miktar", "En Yakın SKT"])
        stock_box.addWidget(self.tbl_stock)
        tables_row.addLayout(stock_box)

        q_box = QVBoxLayout()
        q_box.addWidget(QLabel("Karantina Kuyruğu"))
        self.tbl_quarantine = QTableWidget(0, 5)
        self.tbl_quarantine.setHorizontalHeaderLabels(
            ["ID", "Kaynak", "Risk", "Durum", "Önizleme"]
        )
        q_box.addWidget(self.tbl_quarantine)

        q_actions = QHBoxLayout()
        self.btn_approve = QPushButton("Onayla")
        self.btn_reject = QPushButton("Reddet")
        self.btn_approve.clicked.connect(lambda: self._review_selected("approved"))
        self.btn_reject.clicked.connect(lambda: self._review_selected("rejected"))
        q_actions.addWidget(self.btn_approve)
        q_actions.addWidget(self.btn_reject)
        q_box.addLayout(q_actions)
        tables_row.addLayout(q_box)

        layout.addLayout(tables_row)

        # Alt alan: MVP 2 grafik (İsraf Riski + Çeşitlilik Skoru)
        charts_row = QHBoxLayout()
        self.waste_chart_view = QChartView(self._build_chart("Tahmini İsraf Riski", "Miktar"))
        self.waste_chart_view.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.diversity_chart_view = QChartView(self._build_chart("Tarif Çeşitlilik Skoru", "Skor"))
        self.diversity_chart_view.setRenderHint(QPainter.RenderHint.Antialiasing)
        charts_row.addWidget(self.waste_chart_view)
        charts_row.addWidget(self.diversity_chart_view)
        layout.addLayout(charts_row)

        self.reload_data()

    @staticmethod
    def _build_chart(title: str, y_title: str) -> QChart:
        chart = QChart()
        chart.setTitle(title)
        axis_x = QBarCategoryAxis()
        axis_y = QValueAxis()
        axis_y.setTitleText(y_title)
        axis_y.setRange(0, 10)
        chart.addAxis(axis_x, Qt.AlignmentFlag.AlignBottom)
        chart.addAxis(axis_y, Qt.AlignmentFlag.AlignLeft)
        return chart

    def reload_data(self, *, outage_hours: int = 6) -> None:
        snap = load_dashboard_snapshot(outage_hours=outage_hours, use_ollama=False)
        self._snapshot = snap
        self.lbl_household.setText(f"Hane: {snap.household_name}")

        self.tbl_stock.setRowCount(len(snap.stock_rows))
        for r_idx, (pid, lot, qty, exp) in enumerate(snap.stock_rows):
            self.tbl_stock.setItem(r_idx, 0, QTableWidgetItem(str(pid)))
            self.tbl_stock.setItem(r_idx, 1, QTableWidgetItem(lot))
            self.tbl_stock.setItem(r_idx, 2, QTableWidgetItem(qty))
            self.tbl_stock.setItem(r_idx, 3, QTableWidgetItem(exp))

        self.tbl_quarantine.setRowCount(len(snap.quarantine_rows))
        for r_idx, q in enumerate(snap.quarantine_rows):
            self.tbl_quarantine.setItem(r_idx, 0, QTableWidgetItem(str(q.id)))
            self.tbl_quarantine.setItem(r_idx, 1, QTableWidgetItem(q.source_type))
            self.tbl_quarantine.setItem(r_idx, 2, QTableWidgetItem(str(q.risk_score)))
            self.tbl_quarantine.setItem(r_idx, 3, QTableWidgetItem(q.status))
            self.tbl_quarantine.setItem(r_idx, 4, QTableWidgetItem(q.redacted_preview[:80]))

        self._update_waste_chart(snap)
        self._update_diversity_chart(snap)

    def _update_waste_chart(self, snap: DashboardSnapshot) -> None:
        series = QBarSeries()
        bar_set = QBarSet("Riskli Miktar")
        categories: list[str] = []
        max_val = 1.0
        for item in snap.outage.items[:6]:
            val = float(item.at_risk_qty)
            bar_set.append(val)
            categories.append(f"P{item.product_id}:{item.lot_code or '-'}")
            max_val = max(max_val, val * 1.25)
        series.append(bar_set)

        chart = self._build_chart(f"İsraf Riski ({snap.outage.outage_hours}s)", "Miktar")
        chart.addSeries(series)
        axis_x = QBarCategoryAxis()
        axis_x.append(categories or ["Yok"])
        axis_y = QValueAxis()
        axis_y.setRange(0, max_val)
        chart.addAxis(axis_x, Qt.AlignmentFlag.AlignBottom)
        chart.addAxis(axis_y, Qt.AlignmentFlag.AlignLeft)
        series.attachAxis(axis_x)
        series.attachAxis(axis_y)
        self.waste_chart_view.setChart(chart)

    def _update_diversity_chart(self, snap: DashboardSnapshot) -> None:
        series = QBarSeries()
        bar_set = QBarSet("Çeşitlilik (0-100)")
        categories: list[str] = []
        for rec in snap.recipes[:5]:
            bar_set.append(rec.diversity_score * 100.0)
            categories.append(rec.title[:14])
        series.append(bar_set)

        chart = self._build_chart("Tarif Çeşitliliği", "Skor (%)")
        chart.addSeries(series)
        axis_x = QBarCategoryAxis()
        axis_x.append(categories or ["Yok"])
        axis_y = QValueAxis()
        axis_y.setRange(0, 100)
        chart.addAxis(axis_x, Qt.AlignmentFlag.AlignBottom)
        chart.addAxis(axis_y, Qt.AlignmentFlag.AlignLeft)
        series.attachAxis(axis_x)
        series.attachAxis(axis_y)
        self.diversity_chart_view.setChart(chart)

    def _run_spoiled_lot_crisis(self) -> None:
        report = trigger_spoiled_lot_crisis()
        self.reload_data()
        QMessageBox.information(self, "Bozuk Parti Kriz Raporu", report.summary)

    def _run_malicious_receipt_crisis(self) -> None:
        report = trigger_malicious_receipt_crisis()
        self.reload_data()
        QMessageBox.warning(self, "Hileli Fiş Karantina Raporu", report.summary)

    def _run_outage_sim(self) -> None:
        report = trigger_outage_crisis(outage_hours=6)
        self.reload_data(outage_hours=6)
        QMessageBox.information(self, "Kesinti Simülasyonu", report.summary)

    def _review_selected(self, decision: Literal["approved", "rejected"]) -> None:
        row = self.tbl_quarantine.currentRow()
        if row < 0:
            QMessageBox.warning(self, "Seçim Gerekli", "Lütfen bir karantina satırı seçin.")
            return
        id_item = self.tbl_quarantine.item(row, 0)
        if id_item is None:
            return
        qid = int(id_item.text())
        decide_quarantine(qid, decision=decision, note="UI inceleme")
        self.reload_data()


def run_app() -> int:
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    return app.exec()