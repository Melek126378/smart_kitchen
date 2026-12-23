"""README için örnek verilerle ekran görüntüsü üretir. Gerçek veritabanına dokunmaz.

Kullanım (proje klasöründe): python -m scripts.make_screenshots
"""

import os
import tempfile
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

OUTPUT = Path("docs/images")
PRODUCTS = (
    ("Günlük Süt", "1", "l", 2),
    ("Kaşar Peyniri", "350", "g", 12),
    ("Yumurta", "10", "adet", 16),
    ("Domates", "6", "adet", 5),
    ("Osmancık Pirinç", "1200", "g", 400),
    ("Tereyağı", "250", "g", 45),
    ("Kırmızı Mercimek", "800", "g", 320),
    ("Tatlı Ketçap", "600", "g", 290),
)


def _fill_demo_data() -> None:
    from app.ui.shopping_service import add_shopping_items
    from app.ui.stock_entry_service import add_stock_entry, remove_stock_entry

    for name, quantity, unit, days in PRODUCTS:
        add_stock_entry(
            product_name=name,
            lot_code="ORNEK-1",
            quantity=Decimal(quantity),
            unit=unit,
            expires_on_iso=(date.today() + timedelta(days=days)).isoformat(),
        )
    for name, quantity in (
        ("Yumurta", "2"),
        ("Osmancık Pirinç", "300"),
        ("Tereyağı", "40"),
        ("Kırmızı Mercimek", "250"),
    ):
        remove_stock_entry(
            product_name=name, lot_code="ORNEK-1", quantity=Decimal(quantity)
        )
    remove_stock_entry(
        product_name="Domates", lot_code="ORNEK-1", quantity=Decimal("1"), reason="spoilage"
    )
    add_shopping_items(
        [
            ("Patates", Decimal("6"), "adet"),
            ("Soğan", Decimal("1"), "kg"),
            ("Yoğurt", Decimal("500"), "g"),
        ]
    )


def main() -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        # Ayarlar ilk içe aktarmada okunduğu için adres önce verilmeli
        os.environ["DATABASE_URL"] = f"sqlite:///{(Path(folder) / 'demo.db').as_posix()}"

        from PySide6.QtWidgets import QApplication

        import app.ui.main_window as ui
        from app.db.models import Base
        from app.db.session import engine

        Base.metadata.create_all(bind=engine)
        _fill_demo_data()
        OUTPUT.mkdir(parents=True, exist_ok=True)

        qt = QApplication([])
        ui.apply_theme(qt)
        window = ui.MainWindow()
        window.show()

        def save(widget: ui.QWidget, name: str) -> None:
            for _ in range(5):
                qt.processEvents()
            widget.grab().save(str(OUTPUT / f"{name}.png"))

        window._create_menu(True)
        for page, name in (
            (ui._PAGE_MENU, "menu"),
            (ui._PAGE_FRIDGE, "dolabim"),
            (ui._PAGE_RECIPES, "tarifler"),
            (ui._PAGE_SHOPPING, "alisveris"),
            (ui._PAGE_SUMMARY, "ozet"),
        ):
            window._set_active_tab(page)
            save(window, name)

        snapshot = window._snapshot
        assert snapshot is not None
        recipe = next(item for item in snapshot.recipes if item.recipe_id == "R-PILAV")
        dialog = ui.RecipeDialog(recipe, snapshot.stock_rows, 4, window)
        dialog.show()
        save(dialog, "tarif")
        dialog.close()
        window.close()
        engine.dispose()
    print(f"Görüntüler hazır: {OUTPUT}")


if __name__ == "__main__":
    main()
