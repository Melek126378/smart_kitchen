# Akilli Mutfak (smart_kitchen) - Guncel Plan (v0.1.0 -> v0.2.0)

> Bu plan, ilk 14 gunluk taslagin mevcut repodaki v0.1.0 mimarisiyle uyarlanmis ve butunluk/guvenlik eksikleri giderilmis halidir.

## 1. Mimari Ilkeler
- **LLM dogrudan DB'ye yazmaz:** Tum stok mutasyonlari append-only `stock_ledger` (SHA-256 zincir) ve `rebuild_all_projections` / artimli projeksiyon hattindan gecer.
- **Fail-Closed Guvenlik:** Eksik, bayat veya dusuk guvenli kurallarda `allow` yerine guvenli blok/belirsiz karar uretilir.
- **Karantina Oncelikli Alim:** PII maskeleme ve prompt-injection filtrelerinden gecemeyen girdiler `quarantine_queue` uzerinden insan onayina duser.
- **Kapsam Gercekciligi:** OpenCV/EasyOCR/Tesseract hatti cekirdek karar motorunu kilitlememesi icin opsiyonel (`[ocr]`) faz olarak ele alinir.

## 2. Tamamlanan / Aktif Durum (v0.1.0 + v0.2.0 Adim 1)
- Append-only ledger, idempotency, hash zinciri dogrulama ve `CurrentStockProjection` yeniden insasi.
- Fail-closed alerjen + ilac-gida motoru ve `quarantine_queue` onay/red akisi.
- Alembic semasi (`env.py`, `alembic.ini`, `mvp_schema` revizyonu) ve E2E smoke testleri.
- `unit_converter` (kutle/hacim/yogunluk) ve `LotLineage` + dongu korumali `get_impacted_lots`.
- PySide6 ana pencere, karantina inceleme aksiyonu ve QtCharts israf/cesitlilik grafikleri.

## 3. Siradaki Adimlar (v0.2.0)
1. **5 Mekanizmali Tarif Cesitliligi ve Ollama Dogrulamasi (Aktif Adim):**
   - `app/recipes/diversity.py`: 14 gunluk tekrar cezasi, mutfak/teknik rotasyonu, ikame grafi, FEFO + kesif dengesi ve damak hafizasi.
   - `app/recipes/ollama_adapter.py`: Pydantic v2 sema, stok kontrolu, guvenlik filtresi ve `rule_fallback`.
2. **Canli Kriz Paneli ve Demo Verisi:**
   - Tek tikla *Bozuk Parti Enjekte Et*, *Hileli Fis Yukle* ve *6 Saat Elektrik Kesintisi* aksiyonlari.
   - `sample_data/` altinda tekrarlanabilir senaryo verileri.
3. **Kalicilik, CI ve Opsiyonel OCR:**
   - `recipe_history` ve `flavor_profiles` tablolarinin DB'ye alinmasi.
   - Alembic `upgrade head -> downgrade base -> upgrade head`, `.gitattributes` ve `ruff`/`mypy`/`pytest` CI kapisi.
   - Opsiyonel goruntu/OCR adaptoru.