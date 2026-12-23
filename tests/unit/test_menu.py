from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.ingredients import INGREDIENTS
from app.db.base import Base
from app.recipes.details import scale_step
from app.recipes.ideas import _AMOUNTS, TEMPLATES, make_idea_id, recipe_detail, recipe_heading
from app.ui.dashboard_service import StockRow, load_dashboard_snapshot
from app.ui.household_service import save_household_allergens
from app.ui.menu_service import (
    create_today_menu,
    fridge_only_recipes,
    generate_menu,
    load_today_menu,
    menu_view,
    set_meal_cooked,
)
from app.ui.stock_entry_service import add_stock_entry

TODAY = date(2026, 12, 23)


def _rows(*items: tuple[str, str, str]) -> list[StockRow]:
    return [
        StockRow(index, name, "L", Decimal(quantity), unit, date(2027, 6, 1))
        for index, (name, quantity, unit) in enumerate(items, start=1)
    ]


def _safe(_tokens: list[str]) -> bool:
    return True


def test_every_template_combination_builds_a_recipe() -> None:
    for template in TEMPLATES.values():
        for main in template.required[0]:
            base = [main, *(group[0] for group in template.required[1:])]
            for helpers in ([], *([helper] for helper in template.helpers), template.helpers[:3]):
                tokens = base + [helper for helper in helpers if helper not in base]
                recipe_id = make_idea_id(template.code, tokens)
                detail = recipe_detail(recipe_id)
                assert list(detail.amounts) == tokens
                assert set(tokens) <= set(INGREDIENTS)
                assert len(detail.steps) >= 2 and all(step.strip() for step in detail.steps)
                assert recipe_heading(recipe_id)[0]
        assert set(template.helpers) <= set(_AMOUNTS)


def test_only_rice_gives_plain_pilaf() -> None:
    [recipe] = fridge_only_recipes(_rows(("Osmancık Pirinç", "500", "g")), 2, TODAY, _safe)
    assert recipe.title == "Sade Pilav (pirinç)"
    assert recipe.missing == ()


def test_quantity_must_really_be_enough() -> None:
    assert fridge_only_recipes(_rows(("Pirinç", "20", "g")), 2, TODAY, _safe) == []
    [recipe] = fridge_only_recipes(_rows(("Pirinç", "160", "g")), 4, TODAY, _safe)
    assert recipe.servings == 2


def test_unsafe_ingredient_never_appears() -> None:
    rows = _rows(("Yumurta", "10", "adet"), ("Kaşar Peyniri", "300", "g"))
    found = fridge_only_recipes(rows, 2, TODAY, lambda tokens: "cheese" not in tokens)
    assert [recipe.title for recipe in found] == ["Sade Omlet"]


def test_menu_shares_ingredients_between_meals() -> None:
    rows = _rows(
        ("Yumurta", "4", "adet"), ("Pirinç", "300", "g"), ("Makarna", "200", "g")
    )
    meals = generate_menu(rows, 2, TODAY, _safe)
    assert [meal.slot for meal in meals] == ["breakfast", "lunch", "dinner"]
    assert len({meal.recipe_id for meal in meals}) == 3
    for variation in range(4):
        again = generate_menu(rows, 2, TODAY, _safe, variation=variation)
        mains = [next(iter(recipe_detail(meal.recipe_id).amounts)) for meal in again]
        assert len(set(mains)) == len(mains)
    views = menu_view(meals, rows, TODAY)
    assert all(view.recipe is not None and view.recipe.missing == () for view in views)


def test_menu_can_allow_missing_items() -> None:
    rows = _rows(("Domates", "2", "adet"))
    assert generate_menu(rows, 2, TODAY, _safe) == []
    assert generate_menu(rows, 2, TODAY, _safe, allow_missing=True)


@pytest.mark.parametrize(
    ("step", "servings", "expected"),
    [
        ("450 ml sıcak su ekleyin.", 2, "225 ml sıcak su ekleyin."),
        ("1,5 litre su", 2, "0,75 litre su"),
        ("1,5 litre su", 4, "1,5 litre su"),
        ("25 dakika pişirin", 2, "25 dakika pişirin"),
    ],
)
def test_liquid_in_steps_is_scaled(step: str, servings: int, expected: str) -> None:
    assert scale_step(step, servings) == expected


def test_saved_menu_keeps_cooked_meals_and_respects_new_allergen() -> None:
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(bind=engine)
    session: Session = sessionmaker(
        bind=engine, autoflush=False, expire_on_commit=False, class_=Session
    )()
    for name, quantity, unit in (("Yumurta", "10", "adet"), ("Pirinç", "900", "g")):
        add_stock_entry(
            product_name=name,
            lot_code="L",
            quantity=Decimal(quantity),
            unit=unit,
            expires_on_iso=(date.today() + timedelta(days=60)).isoformat(),
            session=session,
        )
    session.commit()
    rows = load_dashboard_snapshot(session=session).stock_rows
    create_today_menu(rows, 2, allow_missing=False, variation=0, session=session)
    set_meal_cooked("lunch", True, session=session)
    lunch = next(meal for meal in load_today_menu(session=session) if meal.slot == "lunch")
    assert lunch.cooked

    create_today_menu(rows, 2, allow_missing=False, variation=1, session=session)
    assert lunch in load_today_menu(session=session)
    save_household_allergens(["eggs"], session=session)
    assert all(meal.slot != "breakfast" for meal in load_today_menu(session=session))
