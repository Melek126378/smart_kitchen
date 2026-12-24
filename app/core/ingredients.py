"""Malzeme sözlüğü: ürün adını malzemeye, malzemeyi alerjenlere bağlar."""

import re
from dataclasses import dataclass

_FOLD_TABLE = str.maketrans("İIıŞşĞğÜüÖöÇç", "iiissgguuoocc")

# AB 1169/2011 Ek II'deki 14 alerjen
ALLERGENS_TR: dict[str, str] = {
    "gluten": "Gluten (buğday, arpa, çavdar)",
    "milk": "Süt ve süt ürünleri",
    "eggs": "Yumurta",
    "peanuts": "Yer fıstığı",
    "nuts": "Sert kabuklu yemişler",
    "soy": "Soya",
    "fish": "Balık",
    "crustaceans": "Kabuklu deniz ürünleri",
    "molluscs": "Yumuşakçalar",
    "sesame": "Susam",
    "mustard": "Hardal",
    "celery": "Kereviz",
    "lupin": "Acı bakla",
    "sulphites": "Sülfit",
}


@dataclass(frozen=True)
class Ingredient:
    name_tr: str
    aliases: tuple[str, ...]
    allergens: frozenset[str] = frozenset()
    made_of: tuple[str, ...] = ()


def _ing(
    name_tr: str,
    *aliases: str,
    allergens: tuple[str, ...] = (),
    made_of: tuple[str, ...] = (),
) -> Ingredient:
    return Ingredient(name_tr, aliases, frozenset(allergens), made_of)


INGREDIENTS: dict[str, Ingredient] = {
    "lentil": _ing("mercimek", "mercimek"),
    "chickpea": _ing("nohut", "nohut"),
    "beans": _ing("kuru fasulye", "kuru fasulye", "fasulye"),
    "rice": _ing("pirinç", "pirinc"),
    "bulgur": _ing("bulgur", "bulgur", allergens=("gluten",)),
    "pasta": _ing(
        "makarna", "makarna", "spagetti", "eriste", "eristesi", allergens=("gluten", "eggs")
    ),
    "flour": _ing("un", "un", "bugday unu", allergens=("gluten",)),
    "bread": _ing("ekmek", "ekmek", "ekmegi", allergens=("gluten",)),
    "milk": _ing("süt", "sut", "inek sutu", "keci sutu", allergens=("milk",)),
    "yogurt": _ing("yoğurt", "yogurt", "yogurdu", allergens=("milk",)),
    "cheese": _ing("peynir", "peynir", "peyniri", "kasar", "lor", allergens=("milk",)),
    "butter": _ing("tereyağı", "tereyagi", "tereyag", allergens=("milk",)),
    "cream": _ing("krema", "krema", "kremasi", allergens=("milk",)),
    "eggs": _ing("yumurta", "yumurta", "yumurtasi", allergens=("eggs",)),
    "chicken": _ing("tavuk", "tavuk", "pilic"),
    "minced_meat": _ing("kıyma", "kiyma", "kiymasi"),
    "fish": _ing(
        "balık", "balik", "baligi", "somon", "levrek", "cipura", "hamsi", allergens=("fish",)
    ),
    "tofu": _ing("tofu", "tofu", allergens=("soy",)),
    "tomato": _ing("domates", "domates", "domatesi"),
    "tomato_paste": _ing(
        "salça", "salca", "domates salcasi", "biber salcasi", made_of=("domates", "biber")
    ),
    "onion": _ing("soğan", "sogan", "sogani"),
    "garlic": _ing("sarımsak", "sarimsak"),
    "pepper": _ing("biber", "biber", "biberi"),
    "potato": _ing("patates", "patates", "patatesi"),
    "cucumber": _ing("salatalık", "salatalik", "hiyar"),
    "lemon": _ing("limon", "limon"),
    "parsley": _ing("maydanoz", "maydanoz"),
    "ketchup": _ing("ketçap", "ketcap", made_of=("domates", "sirke")),
    # Yalnızca "süt mısır", "pirinç unu" gibi adların yanlış eşleşmesini önler
    "corn": _ing("mısır", "misir", "sut misir"),
    "special_flour": _ing(
        "özel un", "pirinc unu", "misir unu", "nohut unu", made_of=("pirinc", "misir", "nohut")
    ),
}

_COLD_TOKENS = frozenset(
    "milk yogurt cheese butter cream eggs chicken minced_meat fish tofu".split()
)

# Kullanıcı bunları elle yazarsa listedeki geniş alerjen seçilir: "süt" peyniri de kapsasın.
_STANDARD_SYNONYMS: dict[str, str] = {
    word: code
    for code, words in {
        "gluten": "gluten bugday cavdar",
        "milk": "sut laktoz kazein",
        "eggs": "yumurta",
        "peanuts": "fistik yerfistigi",
        "nuts": "findik ceviz badem kaju",
        "soy": "soya",
        "fish": "balik baligi",
        "crustaceans": "karides yengec istakoz",
        "molluscs": "midye kalamar ahtapot",
        "sesame": "susam tahin",
        "mustard": "hardal",
        "celery": "kereviz",
        "lupin": "acibakla",
        "sulphites": "sulfit",
    }.items()
    for word in words.split()
} | {"yer fistigi": "peanuts", "antep fistigi": "nuts", "aci bakla": "lupin"}
# "arpa" bilerek yok: arpacık soğanla karışır.

# Tarif malzemesi olmayan ama adından alerjeni belli ürünler
_NAME_HINTS: dict[str, str] = {
    word: code
    for code, words in {
        "milk": "ayran kefir yogurt peynir kaymak dondurma sutlac puding",
        "eggs": "mayonez",
        "gluten": "yulaf irmik galeta kraker biskuvi ekmek lavas yufka simit eriste makarna",
    }.items()
    for word in words.split()
}
_COLD_WORDS = frozenset(
    "ayran kefir kaymak kofte koftesi kusbasi sucuk sucugu salam sosis pastirma hindi "
    "dondurulmus dondurma".split()
)
# Adı bir malzemeyi andıran ama onun yerine kullanılamayan ürünler
_NOT_INGREDIENTS = ("pul biber", "toz biber", "taze fasulye", "ton baligi", "balik yagi")

# Hazır ürünler malzeme sayılmaz: "Domates Çorbası" domates değildir.
_READY_MADE = frozenset(
    "corba corbasi cips cipsi kraker puding pudingi biskuvi biskuvisi kurabiye kurabiyesi "
    "gofret cikolata cikolatasi dondurma mama mamasi patlagi pizza kek".split()
)

_ALIASES: list[tuple[tuple[str, ...], str]] = sorted(
    [
        (tuple(alias.split()), token)
        for token, item in INGREDIENTS.items()
        for alias in item.aliases
    ]
    + [(tuple(phrase.split()), "") for phrase in _NOT_INGREDIENTS],
    key=lambda pair: -len(pair[0]),
)


def fold_tr(text: str) -> str:
    return text.translate(_FOLD_TABLE).lower()


def tokens_for_product(product_name: str) -> set[str]:
    """ "Yayla Osmancık Pirinç" -> {"rice"}; tanınmayan veya hazır ürünlerde boş küme."""
    words = re.findall(r"[a-z0-9]+", fold_tr(product_name))
    if _READY_MADE.intersection(words):
        return set()
    found: set[str] = set()
    index = 0
    while index < len(words):
        for alias, token in _ALIASES:
            if tuple(words[index : index + len(alias)]) == alias:
                if token:
                    found.add(token)
                index += len(alias)
                break
        else:
            index += 1
    return found


def ingredient_name(token: str) -> str:
    item = INGREDIENTS.get(token)
    return item.name_tr if item is not None else token


def allergen_label(code: str) -> str:
    return ALLERGENS_TR.get(code, code)


def standard_allergen_for(text: str) -> str | None:
    """Elle yazılan ad 14 alerjenden biriyse kodunu döndürür."""
    words = fold_tr(text).split()
    for candidate in (" ".join(words), *words):
        if candidate in _STANDARD_SYNONYMS:
            return _STANDARD_SYNONYMS[candidate]
    return None


def _mentions(text: str, needle: str) -> bool:
    """Her aranan kelime, metindeki bir kelimenin başında geçmeli: çilek -> Çilekli."""
    words = re.findall(r"[a-z0-9]+", fold_tr(text))
    wanted = re.findall(r"[a-z0-9]+", fold_tr(needle))
    return bool(wanted) and all(any(w.startswith(n) for w in words) for n in wanted)


def tokens_with_allergen(code: str) -> set[str]:
    if code in ALLERGENS_TR:
        return {token for token, item in INGREDIENTS.items() if code in item.allergens}
    return {
        token
        for token, item in INGREDIENTS.items()
        if any(_mentions(text, code) for text in (item.name_tr, *item.aliases, *item.made_of))
    }


def _named_allergens(product_name: str) -> set[str]:
    """Tarif malzemesi olmayan ürünler için: "Yer Fıstığı" -> peanuts, "Fındık Ezmesi" -> nuts."""
    text = fold_tr(product_name).replace("sut misir", "misir").replace("hindistan cevizi", "")
    hints = _STANDARD_SYNONYMS | _NAME_HINTS
    return {code for word, code in hints.items() if _mentions(text, word)}


def product_allergens(product_name: str, household_allergens: list[str]) -> tuple[str, ...]:
    """Ürün adından anlaşılan hane alerjenleri. Etiketteki içeriği bilmez."""
    tokens = tokens_for_product(product_name)
    named = _named_allergens(product_name)
    return tuple(
        allergen_label(code)
        for code in household_allergens
        if tokens & tokens_with_allergen(code)
        or code in named
        or (code not in ALLERGENS_TR and _mentions(product_name, code))
    )


def needs_cold(product_name: str) -> bool:
    words = set(re.findall(r"[a-z0-9]+", fold_tr(product_name)))
    return bool(tokens_for_product(product_name) & _COLD_TOKENS or words & _COLD_WORDS)
