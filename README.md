# Akıllı Mutfak (Smart Kitchen)

PySide6, SQLAlchemy 2.0 (SQLite) ve Ollama tabanlı append-only mutfak yönetim ve stok takip uygulaması; barkod/fotoğraf içe aktarma akışıyla çalışır.

## Mevcut Durum (Aralık 2026)
- **Deftere Ekle servisi:** `add_stock_entry` aktif ve `ledger_id` üretiyor; `Product` SKU üretimi ve `slug` kapsamı düzeltildi.
- **Test & tip kontrolü:** `mypy` (44 dosya) temiz, `pytest` (29/29) geçiyor.
- **Son commit'ler:** `c44e2c1`, `e7d1c01`, `d1b3caf`, `cda8bf4`, `7de70c6`, `c730109`, `61f0933`.
- **Bilinen UI eksikleri:** **Dolaptaki Güncel Stok** tablosunda alt satır kırpması ve seçili ürünü defterden düşme/silme butonunun henüz arayüze bağlanmamış olması.

## Hızlı Çalıştırma ve Doğrulama
- `.\.venv\Scripts\Activate.ps1`
- `$env:PYTHONPATH = (Get-Location).Path`
- `python -m ruff check .`
- `python -m mypy --namespace-packages --explicit-package-bases --ignore-missing-imports app tests\unit\test_photo_ingest_service.py tests\unit\test_camera_dialog.py tests\unit\test_stock_catalog_persistence.py`
- `python -m pytest -q`
- `python -m app.main`

## Notlar
- Nokta-matris SKT (`STT`) alanları otomatik okunamadığında kayıt öncesi manuel kontrol edilmelidir.
- Katalog öğrenme doğrulaması için işlem sonrası `data/barcode_catalog.json` içeriğini kontrol edin.
