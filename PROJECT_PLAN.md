# Akıllı Mutfak: Proje Planı (2026-12-23)

## Tamamlananlar
- **Kayıt defteri:** Aynı ürünün ikinci kaydı kaybolmuyor, hash zinciri veritabanından okunduktan sonra da doğrulanıyor, demo senaryosu gerçek stoğu değiştirmiyor.
- **Stok:** Tüket ve Bozuldu işlemleri, birim seçimi, aynı partide g/kg ve ml/l dönüşümü, eksi stok engeli.
- **Etiket okuma:** SKT etikete göre seçiliyor, noktalı baskı çoğunluk oyuyla okunuyor, net miktar ve EAN-13 kontrol hanesi doğrulanıyor.
- **Tarifler:** 18 yerleşik tarif dolaptaki malzemelere göre sıralanıyor, tarihi geçen ürün kullanılmıyor.
- **Alerjenler:** Ayarlar'dan 14 alerjen seçilebiliyor, içeriği bilinmeyen malzeme güvenli sayılmıyor.
- **Arayüz:** Dolabım açılış ekranı, tarif kartları, Ürün Ekle akışı, açık tema.

## Bilinen sınırlar
- Tariflerde miktar hesabı yok; yalnızca malzemenin dolapta olup olmadığına bakılır.
- Alerjen süzgeci etiketteki katkı ve eser miktarları bilmez.
- Çok silik baskılarda parti kodu ve SKT elle girilmelidir.
- Etiket okuma sırasında pencere kısa süre yanıt vermez.

## Sıradaki işler
1. **Migration'lar:** `households`, `products`, `product_variants`, `allergen_catalog`, `drug_food_rules` ve `lot_lineages` tabloları hiçbir migration'da yok. SQLite'ta uygulama tabloları açılışta kendisi oluşturur; PostgreSQL'e geçmeden önce eklenmeli.
2. **Etiket okumayı arka plana almak:** Pencerenin donmaması için ayrı iş parçacığı.
3. **Bağlanmamış modüller:** Ollama planlayıcı, tarif geçmişi, raf ömrü ve shrinkflation ya arayüze bağlanmalı ya da kaldırılmalı.
4. **Hash kapsamı:** Son tüketim tarihi ve not alanı henüz hash'e dahil değil.
