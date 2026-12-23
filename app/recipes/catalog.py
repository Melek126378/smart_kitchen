"""Yerleşik tarifler. Tuz, su, sıvı yağ ve baharatın evde olduğu varsayılır."""

from app.recipes.engine import RecipeCandidate


def _recipe(
    recipe_id: str,
    title: str,
    main: str,
    ingredients: str,
    minutes: int,
    *,
    cuisine: str = "Turkish",
    equipment: str = "stove",
) -> RecipeCandidate:
    return RecipeCandidate(
        recipe_id=recipe_id,
        title=title,
        cuisine=cuisine,
        main_protein=main,
        ingredients=ingredients.split(),
        required_equipment=equipment.split(),
        prep_minutes=minutes,
    )


BUILTIN_RECIPES: tuple[RecipeCandidate, ...] = (
    _recipe("R-LENTIL", "Mercimek Çorbası", "lentil", "lentil onion", 35),
    _recipe("R-YAYLA", "Yayla Çorbası", "yogurt", "yogurt rice eggs flour", 40),
    _recipe("R-PILAV", "Tereyağlı Pirinç Pilavı", "rice", "rice butter", 30),
    _recipe("R-BULGUR", "Bulgur Pilavı", "bulgur", "bulgur onion tomato_paste", 30),
    _recipe("R-NOHUT", "Nohut Yemeği", "chickpea", "chickpea onion tomato_paste", 90),
    _recipe("R-FASULYE", "Kuru Fasulye", "beans", "beans onion tomato_paste", 90),
    _recipe("R-MENEMEN", "Menemen", "eggs", "eggs tomato pepper", 20),
    _recipe("R-OMLET", "Peynirli Omlet", "eggs", "eggs cheese", 10),
    _recipe("R-SOTE", "Tavuk Sote", "chicken", "chicken onion pepper tomato", 35),
    _recipe("R-KOFTE", "Ev Köftesi", "minced_meat", "minced_meat onion bread eggs", 35),
    _recipe("R-CACIK", "Cacık", "yogurt", "yogurt cucumber garlic", 10, equipment=""),
    _recipe(
        "R-PATATES", "Fırın Patates ve Ketçap", "potato", "potato ketchup", 45, equipment="oven"
    ),
    _recipe("R-PSALATA", "Patates Salatası", "potato", "potato onion parsley lemon", 35),
    _recipe("R-BALIK", "Fırında Balık", "fish", "fish onion lemon", 35, equipment="oven"),
    _recipe("R-YMAKARNA", "Yoğurtlu Makarna", "pasta", "pasta yogurt garlic", 20),
    _recipe("R-PASTA", "Domatesli Makarna", "pasta", "pasta tomato garlic", 25, cuisine="Italian"),
    _recipe("R-KREP", "Krep", "eggs", "flour milk eggs", 25, cuisine="French"),
    _recipe("R-TOFU", "Tofu Wok", "tofu", "tofu rice", 25, cuisine="Asian"),
)
