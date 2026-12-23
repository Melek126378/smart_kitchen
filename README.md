# Akıllı Mutfak (Smart Kitchen)

Dolabınızda ne olduğunu, neyin tarihinin yaklaştığını ve bugün ne pişirebileceğinizi gösteren masaüstü uygulaması. Python, PySide6 ve SQLite ile yazıldı; verileriniz kendi bilgisayarınızda kalır.

## Neler yapar?
- **Dolabım:** Ürünleri son tüketim tarihine göre sıralar, yaklaşanları renkle uyarır. Ürünü tek tıkla "Tüket" veya "Bozuldu" olarak düşersiniz.
- **Ürün Ekle:** Elle girin ya da etiket fotoğrafından barkod, son tüketim tarihi ve miktarı okutun.
- **Tarifler:** Dolaptaki malzemelere uyan tarifleri ve eksikleri gösterir.
- **Alerjenler:** Ayarlar'da seçtiğiniz alerjenleri içeren tarifleri eler.
- **Değişmez kayıt defteri:** Hareketler silinmez; her kayıt bir öncekine hash ile bağlıdır.

## Kurulum (Windows, Python 3.11 veya üstü)

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt opencv-python pytesseract pyzbar
```

Etiket okuma için ayrıca [Tesseract OCR](https://github.com/tesseract-ocr/tesseract) kurulu olmalıdır. Türkçe harflerin doğru okunması için Türkçe dil verisini (`tur`) de ekleyin. Tesseract olmadan uygulama çalışır, ürünleri elle girersiniz.

## Çalıştırma

```powershell
py -m app.main
```

Veritabanı ilk açılışta proje klasöründe `smart_kitchen.db` adıyla oluşur. Yedek almak için bu dosyayı kopyalamanız yeterlidir.

## Geliştirme

```powershell
pip install -r requirements-dev.txt
python -m ruff check .
python -m mypy --namespace-packages --explicit-package-bases app
python -m pytest -q
```

## Dikkat
- Okunan son tüketim tarihini kaydetmeden önce etiketle karşılaştırın.
- Alerjen süzgeci yalnızca tarifin temel malzemelerine bakar. Paketli ürünlerdeki katkı ve eser miktarları etiketten kontrol edin.

Bilinen sınırlar ve sıradaki işler için [PROJECT_PLAN.md](PROJECT_PLAN.md) dosyasına bakın.

## Lisans
MIT, ayrıntılar [LICENSE](LICENSE) dosyasında.
