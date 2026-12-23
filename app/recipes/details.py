"""Yerleşik tariflerin 4 kişilik miktarları ve yapılışları."""

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

BASE_SERVINGS = 4
_LIQUID_RE = re.compile(r"(\d+(?:,\d+)?) (ml|litre)")


@dataclass(frozen=True)
class RecipeDetail:
    amounts: dict[str, tuple[Decimal, str]]
    pantry: str
    steps: tuple[str, ...]


def scale_step(step: str, servings: int) -> str:
    """Adımdaki su miktarını kişi sayısına uyarlar: 4 kişide 450 ml, 2 kişide 225 ml."""

    def _scaled(match: re.Match[str]) -> str:
        value = Decimal(match.group(1).replace(",", ".")) * servings / BASE_SERVINGS
        size = Decimal("25") if match.group(2) == "ml" else Decimal("0.05")
        value = (value / size).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * size
        text = f"{value:f}"
        if "." in text:
            text = text.rstrip("0").rstrip(".")
        return f"{text.replace('.', ',')} {match.group(2)}"

    return _LIQUID_RE.sub(_scaled, step)


def _detail(amounts: str, pantry: str, *steps: str) -> RecipeDetail:
    """amounts: "rice 300 g, butter 40 g" """
    parsed: dict[str, tuple[Decimal, str]] = {}
    for part in amounts.split(","):
        token, quantity, unit = part.split()
        parsed[token] = (Decimal(quantity), unit)
    return RecipeDetail(parsed, pantry, steps)


RECIPE_DETAILS: dict[str, RecipeDetail] = {
    "R-LENTIL": _detail(
        "lentil 250 g, onion 1 adet",
        "sıvı yağ, tuz, pul biber, su",
        "Soğanı doğrayıp az yağda yumuşayana kadar kavurun.",
        "Yıkanmış mercimeği ve 1,5 litre sıcak suyu ekleyin.",
        "Mercimek dağılana kadar 25 dakika kısık ateşte pişirin.",
        "Tuzunu ayarlayıp blenderdan geçirin, üzerine kızdırılmış biberli yağ gezdirin.",
    ),
    "R-YAYLA": _detail(
        "yogurt 400 g, rice 80 g, eggs 1 adet, flour 20 g",
        "tuz, kuru nane, sıvı yağ, su",
        "Pirinci 1,2 litre suda yumuşayana kadar haşlayın.",
        "Yoğurt, yumurta ve unu pürüzsüz olana kadar çırpın.",
        "Sıcak çorba suyundan azar azar ekleyerek karışımı ılıtın, sonra tencereye dökün.",
        "Kaynayana kadar sürekli karıştırın, 10 dakika pişirin; naneli yağla servis edin.",
    ),
    "R-PILAV": _detail(
        "rice 300 g, butter 40 g",
        "tuz, su",
        "Pirinci ılık tuzlu suda 20 dakika bekletip nişastası gidene kadar yıkayın.",
        "Tereyağını eritip süzülmüş pirinci 3 dakika kavurun.",
        "450 ml sıcak su ve tuz ekleyin, kapağı kapalı kısık ateşte suyunu çektirin.",
        "Ocağı kapatıp 10 dakika demlendirin, sonra karıştırın.",
    ),
    "R-BULGUR": _detail(
        "bulgur 300 g, onion 1 adet, tomato_paste 30 g",
        "sıvı yağ, tuz, su",
        "Soğanı yağda kavurun, salçayı ekleyip kokusu çıkana kadar çevirin.",
        "Bulguru ekleyip 1 dakika karıştırın.",
        "600 ml sıcak su ve tuz ekleyin, kısık ateşte suyunu çektirin.",
        "10 dakika demlendirip servis edin.",
    ),
    "R-NOHUT": _detail(
        "chickpea 300 g, onion 1 adet, tomato_paste 30 g",
        "sıvı yağ, tuz, su",
        "Kuru nohudu bir gece suda bekletip süzün.",
        "Soğan ve salçayı yağda kavurun.",
        "Nohudu ve üzerini üç parmak geçecek sıcak suyu ekleyin.",
        "Yumuşayana kadar 60-75 dakika pişirin, tuzunu sona doğru ekleyin.",
    ),
    "R-FASULYE": _detail(
        "beans 300 g, onion 1 adet, tomato_paste 30 g",
        "sıvı yağ, tuz, su",
        "Fasulyeyi bir gece suda bekletin, süzüp taze suda 10 dakika kaynatın ve yine süzün.",
        "Soğan ve salçayı yağda kavurun.",
        "Fasulyeyi ve üzerini geçecek sıcak suyu ekleyin.",
        "Tamamen yumuşayana kadar 60-75 dakika pişirin, tuzunu sona doğru ekleyin.",
    ),
    "R-MENEMEN": _detail(
        "eggs 6 adet, tomato 4 adet, pepper 4 adet",
        "sıvı yağ, tuz, karabiber",
        "Biberleri doğrayıp yağda yumuşatın.",
        "Rendelenmiş domatesi ekleyip suyunu biraz çekene kadar pişirin.",
        "Yumurtaları kırıp hafifçe karıştırın.",
        "Yumurtalar pişince ocaktan alın, baharatını ekleyin.",
    ),
    "R-OMLET": _detail(
        "eggs 8 adet, cheese 120 g",
        "sıvı yağ, tuz, karabiber",
        "Yumurtaları tuz ve karabiberle çırpın.",
        "Tavayı yağlayıp orta ateşte ısıtın, yumurtayı dökün.",
        "Kenarları pişince peyniri yayıp ikiye katlayın.",
        "Her iki yüzünü de içi pişene kadar birer dakika tutun.",
    ),
    "R-SOTE": _detail(
        "chicken 600 g, onion 1 adet, pepper 3 adet, tomato 2 adet",
        "sıvı yağ, tuz, kekik",
        "Kuşbaşı tavuğu kızgın tavada suyunu çekene kadar soteleyin.",
        "Soğan ve biberi ekleyip 5 dakika çevirin.",
        "Doğranmış domatesi ve baharatı ekleyin.",
        "Tavuğun içinde pembelik kalmayana kadar 15 dakika pişirin.",
    ),
    "R-KOFTE": _detail(
        "minced_meat 500 g, onion 1 adet, bread 2 dilim, eggs 1 adet",
        "tuz, karabiber, kimyon",
        "Soğanı rendeleyip suyunu sıkın, ekmeğin içini ufalayın.",
        "Tüm malzemeyi 5 dakika yoğurun, buzdolabında 20 dakika dinlendirin.",
        "Eşit parçalar koparıp şekil verin.",
        "Kızgın tavada, içi tamamen pişene kadar iki yüzünü de pişirin.",
    ),
    "R-CACIK": _detail(
        "yogurt 500 g, cucumber 2 adet, garlic 2 diş",
        "tuz, kuru nane, zeytinyağı, su",
        "Salatalığı rendeleyin veya küçük küp doğrayın.",
        "Yoğurdu ezilmiş sarımsak, tuz ve 200 ml soğuk suyla çırpın.",
        "Salatalığı karıştırıp üzerine nane ve zeytinyağı gezdirin.",
    ),
    "R-PATATES": _detail(
        "potato 6 adet, ketchup 80 g",
        "sıvı yağ, tuz, toz biber",
        "Fırını 200 dereceye ısıtın, patatesleri elma dilimi doğrayın.",
        "Yağ, tuz ve biberle harmanlayıp tepsiye tek kat dizin.",
        "Arada bir çevirerek 35-40 dakika kızartın.",
        "Ketçapla sıcak servis edin.",
    ),
    "R-PSALATA": _detail(
        "potato 5 adet, onion 1 adet, parsley 0.5 demet, lemon 1 adet",
        "zeytinyağı, tuz, pul biber",
        "Patatesleri kabuğuyla haşlayıp ılıyınca soyun ve doğrayın.",
        "İnce doğranmış soğanı tuzla ovun, maydanozu kıyın.",
        "Limon suyu, zeytinyağı ve baharatla hepsini karıştırın.",
    ),
    "R-BALIK": _detail(
        "fish 800 g, onion 1 adet, lemon 1 adet",
        "zeytinyağı, tuz, karabiber",
        "Fırını 200 dereceye ısıtın, tepsiye soğan halkalarını dizin.",
        "Temizlenmiş balığı üzerine yerleştirip yağ, tuz ve limon dilimlerini ekleyin.",
        "Eti kolayca ayrılana kadar 20-25 dakika pişirin.",
    ),
    "R-YMAKARNA": _detail(
        "pasta 400 g, yogurt 400 g, garlic 2 diş",
        "tuz, sıvı yağ, pul biber, su",
        "Makarnayı tuzlu suda paketindeki süre kadar haşlayıp süzün.",
        "Yoğurdu ezilmiş sarımsakla çırpın.",
        "Makarnanın üzerine yoğurdu, sonra kızdırılmış biberli yağı gezdirin.",
    ),
    "R-PASTA": _detail(
        "pasta 400 g, tomato 5 adet, garlic 3 diş",
        "zeytinyağı, tuz, karabiber, su",
        "Sarımsağı yağda 1 dakika çevirin, rendelenmiş domatesi ekleyin.",
        "Sosu 15 dakika koyulaşana kadar pişirin.",
        "Makarnayı haşlayıp süzün, sosla karıştırıp 1 dakika daha pişirin.",
    ),
    "R-KREP": _detail(
        "flour 200 g, milk 500 ml, eggs 3 adet",
        "tuz, sıvı yağ",
        "Yumurta, süt ve tuzu çırpın, unu azar azar ekleyin.",
        "Pürüzsüz hamuru 15 dakika dinlendirin.",
        "Yağlanmış tavaya ince bir tabaka dökün, iki yüzünü de pişirin.",
    ),
    "R-TOFU": _detail(
        "tofu 400 g, rice 300 g",
        "sıvı yağ, tuz, karabiber, su",
        "Pirinci yıkayıp 450 ml suyla kısık ateşte pişirin.",
        "Tofuyu kurulayıp küp doğrayın.",
        "Kızgın tavada her yüzü altın rengi olana kadar kızartın.",
        "Baharatlayıp pilavın üzerinde servis edin.",
    ),
}
