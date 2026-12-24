# Akıllı Mutfak

Dolabınızda ne olduğunu, neyin tarihinin yaklaştığını ve bugün ne pişirebileceğinizi gösteren masaüstü uygulaması. Python, PySide6 ve SQLite ile yazıldı; verileriniz kendi bilgisayarınızda kalır.

![Dolabım ekranı](docs/images/dolabim.png)

## Neler yapar?

- **Dolabım:** Ürünleri son tüketim tarihine göre sıralar, yaklaşanları renkle uyarır. Buzdolabı çiziminin rafları gerçek ürünlerinize göre dolar.
- **Etiket okuma:** Fotoğraftan barkodu, son tüketim tarihini ve net miktarı okur. Noktalı baskıda emin olamazsa tahmin etmez, size sorar.
- **Tarifler:** Dolaba uyan tarifleri önerir, miktarı kişi sayısına göre hesaplar. "Pişirdim" deyince onayınızla stoktan düşer.
- **Hiçbir şey almadan:** Yalnızca dolaptakilerle, miktarı da yeten yemekler; hazır tarif yoksa dolaba göre fikir üretir.
- **Günlük menü:** Kahvaltı, öğle ve akşamı planlar, aynı malzemeyi iki öğüne birden yazmaz.
- **Alışveriş listesi:** Tarifteki eksikleri ve biten ürünleri toplar, aldıklarınızı dolaba aktarır.
- **Harcama:** Ürün eklerken yazdığınız fiyatlardan aylık toplamı ve son altı ayın karşılaştırmasını çıkarır.
- **Özet:** Neyi kullandığınızı, neyin bozulduğunu ve önce ne tüketmeniz gerektiğini gösterir.
- **Alerjenler:** 14 hazır alerjenden seçin veya kendinizinkini ekleyin; tarifler elenir, ürünlerde uyarı çıkar.

| Tarif | Alışveriş |
|---|---|
| ![Tarif ekranı](docs/images/tarif.png) | ![Alışveriş listesi](docs/images/alisveris.png) |

| Günlük menü | Harcama |
|---|---|
| ![Günlük menü](docs/images/menu.png) | ![Aylık harcama](docs/images/harcama.png) |

| Tarifler | Özet |
|---|---|
| ![Tarif önerileri](docs/images/tarifler.png) | ![Özet ekranı](docs/images/ozet.png) |

## Kurulum (Windows, Python 3.11 veya üstü)

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt opencv-python pytesseract pyzbar
```

Etiket okuma için ayrıca [Tesseract OCR](https://github.com/tesseract-ocr/tesseract) gerekir. Türkçe harflerin doğru okunması için Türkçe dil verisini (`tur`) de kurun. Tesseract olmadan uygulama çalışır, ürünleri elle girersiniz.

## Çalıştırma

```powershell
py -m app.main
```

Veritabanı ilk açılışta proje klasöründe `smart_kitchen.db` adıyla oluşur. Yedek almak için bu dosyayı kopyalamanız yeterlidir.

### Dolu bir dolapla deneme

```powershell
python -m scripts.seed_products --ac
```

100 örnek ürünü ayrı bir `deneme_mutfak.db` dosyasına ekler ve uygulamayı onunla açar; kendi dolabınız değişmez. Fiyatlar örnektir.

## Nasıl çalışıyor?

Her ekleme, tüketim ve düzeltme silinmeyen bir kayıt defterine yazılır; her kayıt bir öncekine hash ile bağlıdır. Dolapta gördüğünüz miktarlar bu defterden hesaplanır, bu yüzden "Geri Al" ve "Düzelt" geçmişi silmeden çalışır.

| Klasör | İçerik |
|---|---|
| `app/ledger` | Kayıt defteri ve hash zinciri |
| `app/ingest` | Etiket, barkod okuma ve girdi güvenliği |
| `app/recipes`, `app/safety` | Tarifler, sıralama ve alerjen kontrolü |
| `app/ui` | Ekranlar, çizimler ve ekran servisleri |

## Geliştirme

```powershell
pip install -r requirements-dev.txt
python -m ruff check .
python -m mypy --namespace-packages --explicit-package-bases app
python -m pytest -q
```

Bu sayfadaki görüntüler örnek verilerle üretilir: `python -m scripts.make_screenshots`

## Dikkat

- Okunan son tüketim tarihini kaydetmeden önce etiketle karşılaştırın.
- Alerjen kontrolü ürün adına ve tarifin temel malzemelerine bakar. Paketli ürünlerdeki katkı ve eser miktarları etiketten kontrol edin.

Bilinen sınırlar ve sıradaki işler [PROJECT_PLAN.md](PROJECT_PLAN.md) dosyasında.

## Lisans

MIT, ayrıntılar [LICENSE](LICENSE) dosyasında. Uygulamadaki çizimler bu proje için hazırlandı.
