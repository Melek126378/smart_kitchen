"""100 örnek ürünü dolaba ekler.

Deneme dolabı (önerilen):   python -m scripts.seed_products --ac
Deneme dolabını sıfırlama:  python -m scripts.seed_products --sifirla --ac
Gerçek dolabınıza ekleme:   python -m scripts.seed_products --gercek

Fiyatlar örnektir, gerçek piyasa fiyatı değildir.
"""

import argparse
import csv
import os
import shutil
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSV_FILE = ROOT / "sample_data" / "products_100.csv"
DEMO_DB = ROOT / "deneme_mutfak.db"
LOT_PREFIX = "ORNEK-"


def read_products(path: Path = CSV_FILE) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def seed(*, with_history: bool) -> int:
    """Henüz eklenmemiş örnek ürünleri ekler; hepsi birlikte kaydedilir ya da hiçbiri."""
    from sqlalchemy import select

    from app.db.models import StockLedger
    from app.db.session import SessionLocal
    from app.ui.spending_service import add_purchase
    from app.ui.stock_entry_service import remove_stock_entry

    today = date.today()
    added = 0
    with SessionLocal() as db:
        existing = set(
            db.scalars(
                select(StockLedger.lot_code).where(StockLedger.lot_code.like(f"{LOT_PREFIX}%"))
            )
        )
        for number, row in enumerate(read_products(), start=1):
            lot = f"{LOT_PREFIX}{number:03d}"
            if lot in existing:
                continue
            add_purchase(
                product_name=row["urun"],
                lot_code=lot,
                quantity=Decimal(row["miktar"]),
                unit=row["birim"],
                expires_on_iso=(
                    today + timedelta(days=int(row["skt_kac_gun_sonra"]))
                ).isoformat(),
                price=Decimal(row["fiyat_tl"]),
                purchased_on=today - timedelta(days=int(row["kac_gun_once_alindi"])),
                session=db,
            )
            added += 1
            # Özet ekranı boş kalmasın: her beşinci üründen biraz kullanılmış,
            # tarihi geçenlerden biraz bozulmuş sayılır.
            spoiled = int(row["skt_kac_gun_sonra"]) < 0
            if with_history and (number % 5 == 0 or spoiled):
                remove_stock_entry(
                    product_name=row["urun"],
                    lot_code=lot,
                    quantity=Decimal(row["miktar"]) / 4,
                    reason="spoilage" if spoiled else "consume",
                    session=db,
                )
        db.commit()
    return added


def _back_up_real_database() -> bool:
    """Gerçek SQLite dosyasını yedekler; kullanıcı vazgeçerse False döner."""
    from app.db.session import engine

    print("DİKKAT: 100 örnek ürün GERÇEK dolabınıza eklenecek.")
    print("Kayıt defteri silinemez; geri dönmenin yolu yedeği geri yüklemektir.")
    if input("Devam etmek için 'evet' yazın: ").strip().lower() != "evet":
        return False
    source = Path(engine.url.database or "")
    if engine.url.get_backend_name() == "sqlite" and source.is_file():
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        target = source.with_name(f"{source.stem}_yedek_{stamp}.db")
        shutil.copy2(source, target)
        print(f"Yedek alındı: {target.name}")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="100 örnek ürünü dolaba ekler.")
    parser.add_argument("--gercek", action="store_true", help="gerçek dolaba ekler, önce sorar")
    parser.add_argument("--sifirla", action="store_true", help="deneme dolabını baştan kurar")
    parser.add_argument("--ac", action="store_true", help="bitince uygulamayı açar")
    args = parser.parse_args()
    if args.gercek and args.sifirla:
        parser.error("--sifirla yalnızca deneme dolabı içindir")

    if not args.gercek:
        if args.sifirla:
            DEMO_DB.unlink(missing_ok=True)
        # Ayarlar ilk içe aktarmada okunduğu için adres önce verilmeli
        os.environ["DATABASE_URL"] = f"sqlite:///{DEMO_DB.as_posix()}"

    from app.db.models import Base
    from app.db.session import engine

    if args.gercek and not _back_up_real_database():
        print("Vazgeçildi, hiçbir şey eklenmedi.")
        return 1
    Base.metadata.create_all(bind=engine)
    added = seed(with_history=not args.gercek)
    where = "gerçek dolabınıza" if args.gercek else f"deneme dolabına ({DEMO_DB.name})"
    print(f"{added} ürün {where} eklendi." if added else "Örnek ürünler zaten ekli.")

    if args.ac:
        from app.ui.main_window import run_app

        return run_app()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
