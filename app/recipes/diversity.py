from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal

from app.recipes.engine import RecipeCandidate

SUBSTITUTION_GRAPH: dict[str, list[str]] = {
    "lemon_juice": ["apple_cider_vinegar", "white_vinegar"],
    "cream": ["milk", "yogurt"],
    "coriander": ["parsley", "cumin"],
    "butter": ["olive_oil", "ghee"],
}


@dataclass(frozen=True)
class RecipeHistoryEntry:
    recipe_id: str
    cuisine: str
    technique: str
    cooked_at: datetime
    rating: int | None = None


@dataclass(frozen=True)
class FlavorProfile:
    preferred_tags: list[str] = field(default_factory=list)
    disliked_tags: list[str] = field(default_factory=list)
    max_prep_minutes: int | None = None


@dataclass(frozen=True)
class DiversityBreakdown:
    score: float
    category: str
    substitutions_used: dict[str, str]
    expiring_matches: int
    reasons: list[str]


def resolve_substitutions(
    ingredients: list[str],
    available_stock: set[str],
) -> tuple[list[str], dict[str, str]]:
    resolved: list[str] = []
    used: dict[str, str] = {}
    for raw in ingredients:
        token = raw.strip().lower()
        if not token:
            continue
        if token in available_stock:
            resolved.append(token)
            continue
        alts = SUBSTITUTION_GRAPH.get(token, [])
        replacement = next((alt for alt in alts if alt in available_stock), None)
        if replacement is not None:
            resolved.append(replacement)
            used[token] = replacement
        else:
            resolved.append(token)
    return resolved, used


def evaluate_five_mechanism_diversity(
    candidate: RecipeCandidate,
    *,
    technique: str,
    tags: list[str],
    as_of: datetime,
    history: list[RecipeHistoryEntry],
    flavor: FlavorProfile,
    stock_quantities: dict[str, Decimal],
    expiring_tokens: set[str],
) -> DiversityBreakdown:
    reasons: list[str] = []
    score = 0.75

    # 1. Tekrar cezası (son 14 gün)
    cutoff = as_of - timedelta(days=14)
    recent = [h for h in history if h.cooked_at >= cutoff]
    if any(h.recipe_id == candidate.recipe_id for h in recent):
        score -= 0.30
        reasons.append("Son 14 günde aynı tarif yapıldı")
    same_cuisine = sum(1 for h in recent if h.cuisine.lower() == candidate.cuisine.lower())
    same_tech = sum(1 for h in recent if h.technique.lower() == technique.lower())
    if same_cuisine:
        score -= min(0.25, 0.10 * same_cuisine)
        reasons.append(f"Mutfak tekrarı ({candidate.cuisine} x{same_cuisine})")
    if same_tech:
        score -= min(0.20, 0.08 * same_tech)
        reasons.append(f"Teknik tekrarı ({technique} x{same_tech})")

    # 2. Mutfak & teknik rotasyonu
    if same_cuisine == 0 and same_tech == 0:
        score += 0.15
        reasons.append("Yeni mutfak ve pişirme tekniği")

    # 3. İkame grafı
    available = {k.strip().lower() for k, v in stock_quantities.items() if v > Decimal("0")}
    _, subs_used = resolve_substitutions(candidate.ingredients, available)
    if subs_used:
        score += 0.05
        reasons.append(f"İkame uygulandı: {subs_used}")

    # 4. FEFO + keşif dengesi
    cand_tokens = {i.strip().lower() for i in candidate.ingredients}
    expiring_matches = len(cand_tokens.intersection({t.lower() for t in expiring_tokens}))
    if expiring_matches > 0:
        score += min(0.20, 0.10 * expiring_matches)
        reasons.append(f"Bozulmaya yakın {expiring_matches} ürün kurtarılıyor")

    # 5. Kişisel damak hafızası
    tag_set = {t.strip().lower() for t in tags}
    pref_hits = tag_set.intersection({t.lower() for t in flavor.preferred_tags})
    dislike_hits = tag_set.intersection({t.lower() for t in flavor.disliked_tags})
    if pref_hits:
        score += 0.10
        reasons.append(f"Damak uyumu: {', '.join(sorted(pref_hits))}")
    if dislike_hits:
        score -= 0.35
        reasons.append(f"İstenmeyen etiket: {', '.join(sorted(dislike_hits))}")
    if flavor.max_prep_minutes is not None and candidate.prep_minutes > flavor.max_prep_minutes:
        score -= 0.15
        reasons.append("Hazırlama süresi limitinin üzerinde")

    if expiring_matches > 0:
        category = "waste_rescue"
    elif same_cuisine == 0:
        category = "diverse_cuisine"
    else:
        category = "fast_safe"

    clamped = max(0.0, min(1.0, round(score, 4)))
    return DiversityBreakdown(
        score=clamped,
        category=category,
        substitutions_used=subs_used,
        expiring_matches=expiring_matches,
        reasons=reasons,
    )
