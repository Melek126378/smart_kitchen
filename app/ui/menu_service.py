"""Yalnızca dolaptakilerle tarif fikri ve günlük menü."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import DailyMenu, Household
from app.db.session import SessionLocal
from app.recipes.catalog import BUILTIN_RECIPES
from app.recipes.engine import RankedRecipe
from app.recipes.ideas import TEMPLATES, make_idea_id, recipe_detail, recipe_heading
from app.safety.engine import evaluate_recipe_safety
from app.ui.cooking_service import IngredientPlan, plan_cooking
from app.ui.dashboard_service import StockRow, expiry_status

SLOTS: dict[str, str] = {"breakfast": "Kahvaltı", "lunch": "Öğle", "dinner": "Akşam"}
_BREAKFAST = frozenset({"R-MENEMEN", "R-OMLET", "R-KREP", "I-OMLET", "I-EKMEK"})
_LIGHT = frozenset({"R-CACIK", "R-PSALATA", "I-SALATA"})
# Bir gece bekletme gerektirir; aynı günün menüsüne yazılmaz
_NEEDS_SOAKING = frozenset({"R-NOHUT", "R-FASULYE"})
_READY = ("enough", "check")
_MAX_MISSING = 2

SafetyCheck = Callable[[list[str]], bool]


@dataclass(frozen=True)
class MenuMeal:
    slot: str
    recipe_id: str
    servings: int
    cooked: bool = False


@dataclass(frozen=True)
class MealView:
    slot: str
    meal: MenuMeal | None
    recipe: RankedRecipe | None
    plans: tuple[IngredientPlan, ...] = ()


def _kind(recipe_id: str) -> str:
    return recipe_id.partition(":")[0]


def _is_ready(plans: list[IngredientPlan]) -> bool:
    return all(plan.status in _READY for plan in plans)


def _enough_for(recipe_id: str, servings: int, rows: list[StockRow], today: date) -> int:
    """Dolaptakinin yettiği en büyük kişi sayısı; hiç yetmiyorsa 0."""
    for count in range(servings, 0, -1):
        if _is_ready(plan_cooking(recipe_id, count, rows, today)):
            return count
    return 0


def _expiring_products(rows: list[StockRow], today: date) -> set[tuple[str, str]]:
    return {
        (row.product_name, row.lot_code)
        for row in rows
        if expiry_status(row.expires_on, today)[1] == "soon"
    }


def describe(
    recipe_id: str, servings: int, plans: list[IngredientPlan], expiring: set[tuple[str, str]]
) -> RankedRecipe:
    title, minutes = recipe_heading(recipe_id)
    ready = tuple(plan.token for plan in plans if plan.status in _READY)
    lacking = tuple(plan.token for plan in plans if plan.status not in _READY)
    used = {(use.stock.product_name, use.stock.lot_code) for plan in plans for use in plan.uses}
    return RankedRecipe(
        recipe_id=recipe_id,
        title=title,
        cuisine="",
        safety_status="allow",
        stock_coverage=round(len(ready) / len(plans), 4),
        diversity_score=0.0,
        total_score=0.0,
        planner_source="rule_fallback",
        reasons=[],
        available=ready,
        missing=lacking,
        prep_minutes=minutes,
        uses_expiring=bool(used & expiring),
        servings=servings,
    )


def _ideas(
    rows: list[StockRow], servings: int, today: date, is_safe: SafetyCheck
) -> list[tuple[str, int]]:
    """Her kalıp için dolaptakilerle kurulabilen en zengin fikir."""
    expiring = _expiring_products(rows, today)
    found: list[tuple[str, int]] = []
    for template in TEMPLATES.values():
        first, *others = template.required
        for main in first:
            base = [main, *(group[0] for group in others)]
            if not is_safe(base):
                continue
            count = _enough_for(make_idea_id(template.code, base), servings, rows, today)
            if count == 0:
                continue
            options: list[tuple[bool, str]] = []
            for helper in template.helpers:
                if helper in base or not is_safe([helper]):
                    continue
                plans = plan_cooking(
                    make_idea_id(template.code, [*base, helper]), count, rows, today
                )
                if _is_ready(plans):
                    urgent = any(
                        (use.stock.product_name, use.stock.lot_code) in expiring
                        for use in plans[-1].uses
                    )
                    options.append((not urgent, helper))
            # Tarihi yaklaşan malzeme önce; sıralama eşitlikte kalıptaki sırayı korur
            helpers = [name for _order, name in sorted(options, key=lambda pair: pair[0])][:3]
            if len(helpers) >= template.min_helpers:
                found.append((make_idea_id(template.code, [*base, *helpers]), count))
    return found


def _candidates(
    rows: list[StockRow], servings: int, today: date, is_safe: SafetyCheck
) -> list[tuple[str, int]]:
    """Hiçbir şey almadan yapılabilenler: önce hazır tarifler, sonra fikirler."""
    ready: list[tuple[str, int]] = []
    for recipe in BUILTIN_RECIPES:
        if not is_safe(recipe.ingredients):
            continue
        count = _enough_for(recipe.recipe_id, servings, rows, today)
        if count:
            ready.append((recipe.recipe_id, count))
    known = {frozenset(recipe_detail(recipe_id).amounts) for recipe_id, _count in ready}
    ideas = _ideas(rows, servings, today, is_safe)
    return ready + [
        item for item in ideas if frozenset(recipe_detail(item[0]).amounts) not in known
    ]


def fridge_only_recipes(
    rows: list[StockRow], servings: int, today: date, is_safe: SafetyCheck, limit: int = 6
) -> list[RankedRecipe]:
    expiring = _expiring_products(rows, today)
    found = [
        describe(recipe_id, count, plan_cooking(recipe_id, count, rows, today), expiring)
        for recipe_id, count in _candidates(rows, servings, today, is_safe)
    ]
    found.sort(key=lambda recipe: (-(recipe.servings or 0), not recipe.uses_expiring))
    return found[:limit]


def _after_cooking(rows: list[StockRow], plans: list[IngredientPlan]) -> list[StockRow]:
    """Bir öğünün kullanacağı malzemeyi düşer ki sonraki öğün aynısına güvenmesin."""
    left = {(row.product_id, row.lot_code): row for row in rows}
    for plan in plans:
        for use in plan.uses:
            key = (use.stock.product_id, use.stock.lot_code)
            row = left.get(key)
            if row is None:
                continue
            remaining = row.quantity - use.suggested if use.exact else Decimal("0")
            if remaining > 0:
                left[key] = replace(row, quantity=remaining)
            else:
                del left[key]
    return list(left.values())


def _fits(slot: str, recipe_id: str) -> bool:
    kind = _kind(recipe_id)
    if kind in _NEEDS_SOAKING:
        return False
    if slot == "breakfast":
        return kind in _BREAKFAST
    return kind not in _BREAKFAST and not (slot == "dinner" and kind in _LIGHT)


def generate_menu(
    rows: list[StockRow],
    servings: int,
    today: date,
    is_safe: SafetyCheck,
    *,
    allow_missing: bool = False,
    variation: int = 0,
    avoid: frozenset[str] = frozenset(),
) -> list[MenuMeal]:
    meals: list[MenuMeal] = []
    left = list(rows)
    used_mains: set[str] = set()
    for slot in SLOTS:
        taken = {_kind(meal.recipe_id) for meal in meals}
        options: list[tuple[tuple[int, bool, bool, int, bool], str, int]] = []
        expiring = _expiring_products(left, today)

        def consider(
            recipe_id: str,
            count: int,
            current: list[StockRow] = left,
            soon: set[tuple[str, str]] = expiring,
            out: list[tuple[tuple[int, bool, bool, int, bool], str, int]] = options,
        ) -> None:
            plans = plan_cooking(recipe_id, count, current, today)
            view = describe(recipe_id, count, plans, soon)
            main = next(iter(recipe_detail(recipe_id).amounts))
            rank = (
                len(view.missing),
                recipe_id in avoid or main in used_mains,
                not view.uses_expiring,
                -count,
                recipe_id.startswith("I-"),
            )
            out.append((rank, recipe_id, count))

        for recipe_id, count in _candidates(left, servings, today, is_safe):
            if _fits(slot, recipe_id) and _kind(recipe_id) not in taken:
                consider(recipe_id, count)
        if allow_missing:
            listed = {recipe_id for _rank, recipe_id, _count in options}
            for recipe in BUILTIN_RECIPES:
                if (
                    recipe.recipe_id in listed
                    or recipe.recipe_id in taken
                    or not _fits(slot, recipe.recipe_id)
                    or not is_safe(recipe.ingredients)
                ):
                    continue
                plans = plan_cooking(recipe.recipe_id, servings, left, today)
                lacking = sum(plan.status not in _READY for plan in plans)
                if lacking <= _MAX_MISSING and lacking < len(plans):
                    consider(recipe.recipe_id, servings)
        if not options:
            continue
        options.sort(key=lambda option: option[0])
        # Seçenek varsa aynı ana malzeme (iki kez pilav gibi) bir günde tekrarlanmaz
        different = [
            option
            for option in options
            if next(iter(recipe_detail(option[1]).amounts)) not in used_mains
        ]
        pool = different or options
        _rank, chosen, count = pool[variation % len(pool)]
        meals.append(MenuMeal(slot, chosen, count))
        used_mains.add(next(iter(recipe_detail(chosen).amounts)))
        left = _after_cooking(left, plan_cooking(chosen, count, left, today))
    return meals


def menu_view(meals: list[MenuMeal], rows: list[StockRow], today: date) -> list[MealView]:
    """Öğünleri sırayla dolaba karşı denetler; pişirilenler stok ayırmaz."""
    by_slot = {meal.slot: meal for meal in meals}
    left = list(rows)
    views: list[MealView] = []
    for slot in SLOTS:
        meal = by_slot.get(slot)
        if meal is None:
            views.append(MealView(slot, None, None))
            continue
        plans = plan_cooking(meal.recipe_id, meal.servings, left, today)
        recipe = describe(
            meal.recipe_id, meal.servings, plans, _expiring_products(left, today)
        )
        views.append(MealView(slot, meal, recipe, () if meal.cooked else tuple(plans)))
        if not meal.cooked:
            left = _after_cooking(left, plans)
    return views


def _household(db: Session) -> Household:
    household = db.scalar(select(Household).order_by(Household.id.asc()).limit(1))
    if household is None:
        household = Household(id=1, name="Hane 1", servings=2)
        db.add(household)
        db.flush()
    return household


def _safety_check(db: Session, household: Household) -> SafetyCheck:
    cache: dict[tuple[str, ...], bool] = {}

    def check(tokens: list[str]) -> bool:
        key = tuple(tokens)
        if key not in cache:
            result = evaluate_recipe_safety(db, household, tokens, as_of=datetime.now(UTC))
            cache[key] = result.is_safe_to_serve
        return cache[key]

    return check


def load_fridge_only(rows: list[StockRow], *, session: Session | None = None) -> list[RankedRecipe]:
    db = SessionLocal() if session is None else session
    try:
        household = _household(db)
        check = _safety_check(db, household)
        return fridge_only_recipes(rows, household.servings, date.today(), check)
    finally:
        if session is None:
            db.close()


def _find(db: Session, household_id: int, day: date) -> DailyMenu | None:
    return db.scalar(
        select(DailyMenu).where(
            DailyMenu.household_id == household_id, DailyMenu.day == day.isoformat()
        )
    )


def _read(record: DailyMenu | None) -> list[MenuMeal]:
    if record is None:
        return []
    return [
        MenuMeal(
            str(item["slot"]), str(item["recipe_id"]), int(item["servings"]), bool(item["cooked"])
        )
        for item in record.meals
    ]


def _write(db: Session, household_id: int, day: date, meals: list[MenuMeal]) -> None:
    payload = [
        {
            "slot": meal.slot,
            "recipe_id": meal.recipe_id,
            "servings": meal.servings,
            "cooked": meal.cooked,
        }
        for meal in meals
    ]
    record = _find(db, household_id, day)
    if record is None:
        db.add(DailyMenu(household_id=household_id, day=day.isoformat(), meals=payload))
    else:
        record.meals = payload
    db.flush()


def load_today_menu(*, session: Session | None = None) -> list[MenuMeal]:
    """Bugünün menüsü. Sonradan eklenen alerjeni içeren öğünler gösterilmez."""
    db = SessionLocal() if session is None else session
    try:
        household = _household(db)
        check = _safety_check(db, household)
        return [
            meal
            for meal in _read(_find(db, household.id, date.today()))
            if meal.cooked or check(list(recipe_detail(meal.recipe_id).amounts))
        ]
    finally:
        if session is None:
            db.close()


def create_today_menu(
    rows: list[StockRow],
    servings: int,
    *,
    allow_missing: bool,
    variation: int,
    session: Session | None = None,
) -> list[MenuMeal]:
    """Yeni menü kurar; bugün pişirilmiş öğünlere dokunmaz ve dünkü yemekleri geri plana atar."""
    db = SessionLocal() if session is None else session
    try:
        household = _household(db)
        household.servings = servings
        today = date.today()
        cooked = [meal for meal in _read(_find(db, household.id, today)) if meal.cooked]
        yesterday = _read(_find(db, household.id, today - timedelta(days=1)))
        done = {meal.slot for meal in cooked}
        fresh = generate_menu(
            rows,
            servings,
            today,
            _safety_check(db, household),
            allow_missing=allow_missing,
            variation=variation,
            avoid=frozenset(meal.recipe_id for meal in [*yesterday, *cooked]),
        )
        meals = cooked + [meal for meal in fresh if meal.slot not in done]
        _write(db, household.id, today, meals)
        if session is None:
            db.commit()
        return meals
    except Exception:
        if session is None:
            db.rollback()
        raise
    finally:
        if session is None:
            db.close()


def set_meal_cooked(slot: str, cooked: bool, *, session: Session | None = None) -> None:
    db = SessionLocal() if session is None else session
    try:
        household = _household(db)
        meals = _read(_find(db, household.id, date.today()))
        updated = [replace(meal, cooked=cooked) if meal.slot == slot else meal for meal in meals]
        _write(db, household.id, date.today(), updated)
        if session is None:
            db.commit()
    except Exception:
        if session is None:
            db.rollback()
        raise
    finally:
        if session is None:
            db.close()
