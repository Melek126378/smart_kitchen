# Akıllı Mutfak: Proje Planı (2026-12-23)

## Tamamlananlar
- **Kayıt defteri:** Hash zinciri veritabanından okunduktan sonra da doğrulanıyor, demo senaryosu gerçek stoğu değiştirmiyor.
- **Dolabım:** Ürün kartları, raflarında gerçek ürünlerin figürleri duran buzdolabı, arama, Tüket, Bozuldu, Düzelt ve Geri Al.
- **Etiket okuma:** Arka planda çalışıyor ve iptal edilebiliyor. SKT etikete göre seçiliyor, noktalı baskı çoğunluk oyuyla okunuyor.
- **Tarifler:** 18 yerleşik tarif, kişi sayısına göre miktar, yapılış adımları ve onaylı stok düşme.
- **Hiçbir şey almadan:** Miktarı yeten tarifler ve dolaptaki malzemeye göre biçim alan 9 kalıptan fikirler.
- **Günlük menü:** Üç öğün, malzemeyi öğünler arasında paylaştırır; pişirilen öğün işaretlenir.
- **Alışveriş listesi:** Tarifteki eksikler, biten ürünler ve listeden dolaba aktarma.
- **Harcama:** Alışlara isteğe bağlı fiyat, aylık toplam, son altı ayın karşılaştırması ve sonradan fiyat girme.
- **Örnek veri:** Ayrı deneme dolabına 100 ürün ekleyen betik.
- **Alerjenler:** 14 hazır alerjen, kullanıcının eklediği alerjenler ve ürün kartı uyarıları.
- **Özet:** Son 30 günde kullanılan ve bozulanlar, önce tüketilecekler, kesintide soğuk kalması gerekenler.

## Bilinen sınırlar
- Alerjen kontrolü ürün adına ve tarifin temel malzemelerine bakar; etiketteki katkı ve eser miktarları bilmez.
- Parça ağırlıkları (ör. 1 soğan yaklaşık 110 g) tahminidir; düşülecek miktarı kullanıcı onaylar.
- Çok silik baskılarda parti kodu ve SKT elle girilmelidir.
- İptal edilen etiket okuma, süren fotoğraf bitince durur.

## Sıradaki işler
1. **Migration'lar:** `households`, `products`, `product_variants`, `allergen_catalog`, `drug_food_rules` ve `lot_lineages` tabloları hiçbir migration'da yok. SQLite'ta uygulama tabloları açılışta kendisi oluşturur; PostgreSQL'e geçmeden önce eklenmeli.
2. **Kendi tariflerini ekleme:** Kullanıcının malzeme, miktar ve adım girebileceği bir ekran.
3. **Bağlanmamış modüller:** Ollama planlayıcı, tarif geçmişi, raf ömrü ve shrinkflation ya arayüze bağlanmalı ya da kaldırılmalı.
4. **Hash kapsamı:** Son tüketim tarihi ve not alanı henüz hash'e dahil değil.
