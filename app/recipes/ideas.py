"""Dolaptaki malzemeye göre biçim alan tarif fikirleri.

Bir fikrin kimliği içindekileri de taşır: "I-OMLET:eggs,cheese". Böylece kaydedilen
menüler veritabanında ayrı tarif tutmadan yeniden kurulabilir.
"""

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal

from app.core.ingredients import ingredient_name
from app.recipes.catalog import BUILTIN_RECIPES
from app.recipes.details import RECIPE_DETAILS, RecipeDetail

IDEA_PREFIX = "I-"
_MAX_HELPERS = 3
_DRY = frozenset({"cheese", "butter", "lemon", "parsley", "tomato_paste", "rice", "eggs", "milk"})


@dataclass(frozen=True)
class IdeaTemplate:
    code: str
    title: str
    plain_title: str
    required: tuple[tuple[str, ...], ...]  # her gruptan biri bulunmalı
    helpers: tuple[str, ...]
    min_helpers: int
    amounts: str
    pantry: str
    minutes: int
    steps: Callable[[list[str], list[str]], list[str]]


def _names(tokens: list[str]) -> str:
    return ", ".join(ingredient_name(token) for token in tokens)


def _chop(helpers: list[str]) -> list[str]:
    fresh = [token for token in helpers if token not in _DRY]
    return [f"Yıkayıp doğrayın: {_names(fresh)}."] if fresh else []


def _omelette(_main: list[str], helpers: list[str]) -> list[str]:
    steps = _chop(helpers)
    if steps:
        steps.append("Doğradıklarınızı az yağda yumuşayana kadar pişirin.")
    steps.append("Yumurtaları tuz ve karabiberle çırpıp tavaya dökün.")
    if "cheese" in helpers:
        steps.append("Üzeri tutmaya başlayınca peyniri serpin.")
    if "parsley" in helpers:
        steps.append("Kıyılmış maydanozu ekleyin.")
    return [*steps, "Kapağını kapatıp kısık ateşte içi tamamen pişene kadar tutun."]


def _egg_bread(_main: list[str], helpers: list[str]) -> list[str]:
    mix = "Yumurtaları sütle çırpın." if "milk" in helpers else "Yumurtaları tuzla çırpın."
    steps = [mix, "Ekmek dilimlerini karışıma batırıp iki yüzünü de ıslatın."]
    steps.append("Yağlanmış tavada iki yüzü altın rengi olana ve yumurta pişene kadar kızartın.")
    if "cheese" in helpers:
        steps.append("Peyniri sıcak dilimlerin üzerine koyup eritin.")
    return steps


def _pilaf(main: list[str], helpers: list[str]) -> list[str]:
    water = "450 ml" if "rice" in main else "600 ml"
    steps = [f"Yıkayıp süzün: {_names(main)}.", *_chop(helpers)]
    fat = "Tereyağını eritin" if "butter" in helpers else "Az yağı ısıtın"
    rest = [token for token in helpers if token != "butter"]
    steps.append(f"{fat} ve şunları kavurun: {_names(rest)}." if rest else f"{fat}.")
    steps.append(f"Ekleyip 2-3 dakika çevirin: {_names(main)}.")
    steps.append(f"{water} sıcak su ve tuz ekleyin, kapağı kapalı kısık ateşte suyunu çektirin.")
    return [*steps, "Ocağı kapatıp 10 dakika demlendirin."]


def _pasta(_main: list[str], helpers: list[str]) -> list[str]:
    steps = ["Makarnayı tuzlu suda paketindeki süre kadar haşlayıp süzün.", *_chop(helpers)]
    sauce = [token for token in helpers if token not in ("cheese", "butter")]
    if sauce:
        steps.append(f"Yağda 10 dakika pişirip sos yapın: {_names(sauce)}.")
    fat = "tereyağıyla" if "butter" in helpers else "az zeytinyağıyla"
    steps.append(f"Makarnayı {fat} harmanlayıp varsa sosla karıştırın.")
    return [*steps, "Peyniri üzerine rendeleyin."] if "cheese" in helpers else steps


def _soup(main: list[str], helpers: list[str]) -> list[str]:
    base = [token for token in helpers if token not in ("lemon", "rice")]
    steps = _chop([*helpers, *(["potato"] if "potato" in main else [])])
    if base:
        steps.append(f"Az yağda 5 dakika kavurun: {_names(base)}.")
    inside = [*main, *(["rice"] if "rice" in helpers else [])]
    steps.append(f"1,5 litre sıcak su ile tencereye ekleyin: {_names(inside)}.")
    steps.append("Her şey yumuşayana kadar 25-30 dakika pişirin.")
    steps.append("Tuzunu ayarlayın, isterseniz blenderdan geçirin.")
    return [*steps, "Limonla servis edin."] if "lemon" in helpers else steps


def _saute(main: list[str], helpers: list[str]) -> list[str]:
    steps = [*_chop(helpers), f"Kızgın tavada suyunu çekene kadar soteleyin: {_names(main)}."]
    if helpers:
        steps.append(f"Ekleyip 5 dakika çevirin: {_names(helpers)}.")
    steps.append("Baharatlayıp kapağı kapalı 15 dakika, içinde pembelik kalmayana kadar pişirin.")
    return steps


def _baked_fish(_main: list[str], helpers: list[str]) -> list[str]:
    steps = ["Fırını 200 dereceye ısıtın.", *_chop(helpers)]
    bed = [token for token in helpers if token != "lemon"]
    if bed:
        steps.append(f"Tepsiye yayın: {_names(bed)}.")
    steps.append("Temizlenmiş balığı yerleştirip yağ ve tuz ekleyin.")
    if "lemon" in helpers:
        steps.append("Limon dilimlerini üzerine dizin.")
    return [*steps, "Balığın eti kolayca ayrılana kadar 20-25 dakika pişirin."]


def _baked_vegetables(main: list[str], helpers: list[str]) -> list[str]:
    return [
        "Fırını 200 dereceye ısıtın.",
        *_chop([*main, *helpers]),
        "Yağ, tuz ve baharatla harmanlayıp tepsiye tek kat yayın.",
        "Arada bir çevirerek 35-40 dakika, yumuşayana kadar pişirin.",
    ]


def _salad(main: list[str], helpers: list[str]) -> list[str]:
    steps = _chop([*main, *helpers])
    if "parsley" in helpers:
        steps.append("Maydanozu yıkayıp kıyın.")
    sour = "limon suyu" if "lemon" in helpers else "varsa sirke"
    steps.append(f"Zeytinyağı, tuz ve {sour} ile karıştırın.")
    return [*steps, "Peyniri üzerine ufalayın."] if "cheese" in helpers else steps


_AMOUNTS: dict[str, tuple[Decimal, str]] = {
    token: (Decimal(quantity), unit)
    for token, quantity, unit in (
        ("onion", "1", "adet"),
        ("tomato", "2", "adet"),
        ("pepper", "2", "adet"),
        ("potato", "2", "adet"),
        ("cucumber", "2", "adet"),
        ("lemon", "1", "adet"),
        ("garlic", "2", "diş"),
        ("parsley", "0.5", "demet"),
        ("cheese", "80", "g"),
        ("butter", "30", "g"),
        ("tomato_paste", "20", "g"),
        ("milk", "100", "ml"),
        ("rice", "50", "g"),
    )
}

TEMPLATES: dict[str, IdeaTemplate] = {
    item.code: item
    for item in (
        IdeaTemplate(
            "OMLET", "Dolap Omleti", "Sade Omlet", (("eggs",),),
            ("cheese", "tomato", "pepper", "onion", "potato", "parsley"), 0,
            "eggs 8 adet", "sıvı yağ, tuz, karabiber", 15, _omelette,
        ),
        IdeaTemplate(
            "EKMEK", "Yumurtalı Ekmek", "Yumurtalı Ekmek", (("bread",), ("eggs",)),
            ("milk", "cheese"), 0,
            "bread 8 dilim,eggs 4 adet", "sıvı yağ, tuz", 15, _egg_bread,
        ),
        IdeaTemplate(
            "PILAV", "Dolap Pilavı", "Sade Pilav", (("rice", "bulgur"),),
            ("butter", "onion", "tomato", "pepper", "tomato_paste"), 0,
            "rice 300 g,bulgur 300 g", "sıvı yağ, tuz, su", 30, _pilaf,
        ),
        IdeaTemplate(
            "MAKARNA", "Dolap Makarnası", "Sade Makarna", (("pasta",),),
            ("tomato", "garlic", "cheese", "pepper", "butter", "tomato_paste"), 0,
            "pasta 400 g", "zeytinyağı, tuz, su", 20, _pasta,
        ),
        IdeaTemplate(
            "CORBA", "Dolap Çorbası", "Sade Çorba", (("lentil", "potato"),),
            ("onion", "garlic", "tomato_paste", "tomato", "rice", "lemon"), 0,
            "lentil 250 g,potato 5 adet", "sıvı yağ, tuz, su", 40, _soup,
        ),
        IdeaTemplate(
            "SOTE", "Dolap Sotesi", "Sade Sote", (("chicken", "minced_meat"),),
            ("onion", "pepper", "tomato", "garlic", "potato"), 0,
            "chicken 500 g,minced_meat 500 g", "sıvı yağ, tuz, kekik", 35, _saute,
        ),
        IdeaTemplate(
            "BALIK", "Fırında Balık", "Fırında Sade Balık", (("fish",),),
            ("lemon", "onion", "tomato", "potato"), 0,
            "fish 800 g", "zeytinyağı, tuz, karabiber", 35, _baked_fish,
        ),
        IdeaTemplate(
            "SEBZE", "Fırında Sebze", "Fırında Baharatlı Patates", (("potato",),),
            ("pepper", "onion", "tomato", "garlic"), 0,
            "potato 6 adet", "sıvı yağ, tuz, baharat", 50, _baked_vegetables,
        ),
        IdeaTemplate(
            "SALATA", "Dolap Salatası", "Dolap Salatası", (("tomato", "cucumber"),),
            ("cucumber", "onion", "pepper", "parsley", "lemon", "cheese"), 1,
            "tomato 4 adet,cucumber 3 adet", "zeytinyağı, tuz", 10, _salad,
        ),
    )
}


def make_idea_id(code: str, tokens: list[str]) -> str:
    return f"{IDEA_PREFIX}{code}:{','.join(tokens)}"


def _split(recipe_id: str) -> tuple[IdeaTemplate, list[str], list[str]]:
    code, _, raw = recipe_id.removeprefix(IDEA_PREFIX).partition(":")
    template = TEMPLATES[code]
    tokens = raw.split(",")
    count = len(template.required)
    return template, tokens[:count], tokens[count:]


def _parse_amounts(text: str) -> dict[str, tuple[Decimal, str]]:
    parts = (part.split() for part in text.split(","))
    return {token: (Decimal(quantity), unit) for token, quantity, unit in parts}


def recipe_detail(recipe_id: str) -> RecipeDetail:
    """Hazır tarifin ya da fikrin 4 kişilik miktarları ve adımları."""
    if not recipe_id.startswith(IDEA_PREFIX):
        return RECIPE_DETAILS[recipe_id]
    template, main, helpers = _split(recipe_id)
    own = _parse_amounts(template.amounts)
    amounts = {token: own[token] for token in main}
    amounts.update({token: _AMOUNTS[token] for token in helpers})
    return RecipeDetail(amounts, template.pantry, tuple(template.steps(main, helpers)))


def recipe_heading(recipe_id: str) -> tuple[str, int]:
    """(ad, dakika)"""
    if not recipe_id.startswith(IDEA_PREFIX):
        recipe = next(item for item in BUILTIN_RECIPES if item.recipe_id == recipe_id)
        return recipe.title, recipe.prep_minutes
    template, main, helpers = _split(recipe_id)
    if not helpers:
        choices = template.required[0]
        extra = f" ({_names(main[:1])})" if len(choices) > 1 else ""
        return template.plain_title + extra, template.minutes
    shown = [*(main[:1] if len(template.required[0]) > 1 else []), *helpers]
    return f"{template.title} ({_names(shown)})", template.minutes
