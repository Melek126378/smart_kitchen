from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.ingredients import (
    ALLERGENS_TR,
    INGREDIENTS,
    needs_cold,
    product_allergens,
    standard_allergen_for,
    tokens_for_product,
)
from app.db.base import Base
from app.db.models import Household
from app.recipes.catalog import BUILTIN_RECIPES
from app.safety.engine import evaluate_recipe_safety
from app.ui.dashboard_service import load_dashboard_snapshot
from app.ui.household_service import load_household_allergens, save_household_allergens
from app.ui.stock_entry_service import add_stock_entry


def _session() -> Session:
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, class_=Session)()


def _add(session: Session, name: str, days: int = 60) -> None:
    add_stock_entry(
        product_name=name,
        lot_code="L-1",
        quantity=Decimal("1"),
        expires_on_iso=(date.today() + timedelta(days=days)).isoformat(),
        session=session,
    )
    session.commit()


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Yayla Osmancık Pirinç", {"rice"}),
        ("Bizim Vatan Tatlı Ketçap", {"ketchup"}),
        ("GÜNLÜK SÜT 1 L", {"milk"}),
        ("Tat Domates Salçası", {"tomato_paste"}),
        ("Süt Mısır", {"corn"}),
        ("Pirinç Unu", {"special_flour"}),
        ("Domates Çorbası", set()),
        ("Mis Çikolatalı Hazır Puding", set()),
        ("Sütlü Nescafe", set()),
        ("Pul Biber", set()),
        ("Taze Fasulye", set()),
        ("Konserve Ton Balığı", set()),
        ("Kuru Fasulye", {"beans"}),
        ("Kapya Biber", {"pepper"}),
    ],
)
def test_product_names_map_to_ingredients(name: str, expected: set[str]) -> None:
    assert tokens_for_product(name) == expected


def test_builtin_recipes_only_use_known_ingredients() -> None:
    for recipe in BUILTIN_RECIPES:
        assert set(recipe.ingredients) <= set(INGREDIENTS), recipe.title
    for item in INGREDIENTS.values():
        assert item.allergens <= set(ALLERGENS_TR)


@pytest.mark.parametrize(
    ("ingredients", "status"),
    [(["butter", "rice"], "block"), (["mystery_sauce"], "uncertain"), (["rice"], "allow")],
)
def test_milk_allergy(ingredients: list[str], status: str) -> None:
    household = Household(name="H", servings=2, allergens=["milk"], medications=[])
    result = evaluate_recipe_safety(_session(), household, ingredients, as_of=datetime.now(UTC))
    assert result.status == status


def test_recipes_use_stock_and_skip_expired_products() -> None:
    session = _session()
    _add(session, "Kırmızı Mercimek")
    _add(session, "Kuru Soğan")
    _add(session, "Yumurta", days=-3)
    recipes = load_dashboard_snapshot(session=session).recipes
    assert recipes[0].title == "Mercimek Çorbası"
    assert recipes[0].missing == ()
    assert all("eggs" not in recipe.available for recipe in recipes)


def test_allergen_settings_roundtrip() -> None:
    session = _session()
    assert load_household_allergens(session=session) == []
    save_household_allergens(["milk", "gluten"], session=session)
    assert load_household_allergens(session=session) == ["gluten", "milk"]
    save_household_allergens(["Çilek", "milk", "Çilek"], session=session)
    assert load_household_allergens(session=session) == ["milk", "Çilek"]
    with pytest.raises(ValueError):
        save_household_allergens(["a"], session=session)


@pytest.mark.parametrize(
    ("allergen", "ingredients", "status"),
    [
        ("Domates", ["potato", "ketchup"], "block"),
        ("domates", ["onion", "tomato_paste"], "block"),
        ("Çilek", ["rice"], "allow"),
    ],
)
def test_custom_allergen_blocks_recipes(
    allergen: str, ingredients: list[str], status: str
) -> None:
    household = Household(name="H", servings=2, allergens=[allergen], medications=[])
    result = evaluate_recipe_safety(_session(), household, ingredients, as_of=datetime.now(UTC))
    assert result.status == status


def test_product_name_warnings_and_synonyms() -> None:
    assert product_allergens("Çilekli Reçel", ["çilek"]) == ("çilek",)
    assert product_allergens("Kaşar Peyniri", ["milk"]) == ("Süt ve süt ürünleri",)
    assert product_allergens("Sabun", ["un"]) == ()
    assert standard_allergen_for(" SÜT ") == "milk"
    assert standard_allergen_for("Yer Fıstığı") == "peanuts"
    assert standard_allergen_for("Süt ürünleri") == "milk"
    assert standard_allergen_for("çilek") is None
    for name, code in (
        ("Yer Fıstığı", "peanuts"),
        ("Fındık Ezmesi", "nuts"),
        ("Ayran", "milk"),
        ("Mayonez", "eggs"),
        ("Galeta Unu", "gluten"),
        ("Konserve Ton Balığı", "fish"),
    ):
        assert product_allergens(name, [code]) == (ALLERGENS_TR[code],), name
    assert product_allergens("Süt Mısır", ["milk"]) == ()
    assert product_allergens("Hindistan Cevizi", ["nuts"]) == ()
    assert needs_cold("Dondurulmuş Köfte") and not needs_cold("Köftelik Bulgur")
    assert needs_cold("Günlük Süt") and not needs_cold("Yayla Osmancık Pirinç")
