# Smart Kitchen — Proje Planı ve Güncel Durum (2026-12-22)

## Tamamlanan Adımlar
- **Stok defteri kayıt akışı (`app/ui/stock_entry_service.py`):** Geçersiz `default_unit` argümanı kaldırıldı, yeni `Product` kayıtları için deterministik `sku` üretimi eklendi ve `if product is None:` kapsamındaki `slug` girinti/kapsam hatası giderildi.
- **Doğrudan servis doğrulaması:** `add_stock_entry` çağrısı `ledger_id = 1` üretiyor.
- **Birim testleri (`tests/unit/test_stock_catalog_persistence.py`):** Defter kaydı ve `barcode_catalog.json` okuma/yazma gidiş-dönüş testleri eklendi; `mypy` için `MonkeyPatch` tip açıklaması tamamlandı.
- **Kalite kapısı:** `mypy` (44 dosya) hatasız, `pytest` (29/29) başarılı.

## Son Commit'ler
- `c44e2c1` — `fix(ui): add lot fallback, catalog persistence, and datetime imports`
- `e7d1c01` — `fix(stock): remove invalid default_unit kwarg from Product constructor`
- `d1b3caf` — `fix(stock): generate deterministic sku for new Product records`
- `cda8bf4` — `fix(stock): repair indentation in stock_entry_service.py`
- `7de70c6` — `style(stock): remove redundant utf-8 arg in encode`
- `c730109` — `test(stock): add unit tests for ledger entry and barcode catalog persistence`
- `61f0933` — `test(stock): add MonkeyPatch type annotation for mypy`

## Devam Eden / Sıradaki İşler
1. **Stoktan düşme / silme aksiyonu:** Append-only defter bütünlüğünü koruyarak seçili ürünü `consume`/`spoilage` hareketiyle düşen `remove_stock_entry` aksiyonunu `main_window.py` arayüzüne bağlamak.
2. **Dolaptaki Güncel Stok görünümü:** Pencere yüksekliğini ve stok tablosunun minimum yüksekliğini/kaydırmasını satırlar kesilmeyecek şekilde ayarlamak.
3. **Dot-matrix SKT kontrolü:** Nokta-matris `STT` baskısı OCR'da yakalanmadığında kayıt öncesi tarih alanını (`24.03.2027`) manuel doğrulamak.
4. **Canlı katalog teyidi:** Arayüzden **Deftere Ekle** sonrası `data/barcode_catalog.json` içinde `8682214709058` kaydının oluştuğunu ve `git status -s` ile repoya istenmeyen dosya girmediğini kontrol etmek.
