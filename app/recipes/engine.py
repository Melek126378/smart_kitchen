from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from typing import Literal

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models.household import Household
from app.safety.engine import DecisionStatus, evaluate_recipe_safety

PlannerSource = Literal["ollama", "rule_fallback"]


@dataclass(frozen=True)
class RecipeCandidate:
    recipe_id: str
    title: str
    cuisine: str
    main_protein: str
    ingredients: list[str]
    required_equipment: list[str]
    prep_minutes: int


@dataclass(frozen=True)
class RankedRecipe:
    recipe_id: str
    title: str
    cuisine: str
    safety_status: DecisionStatus
    stock_coverage: float
    diversity_score: float
    total_score: float
    planner_source: PlannerSource
    reasons: list[str]
    available: tuple[str, ...] = ()
    missing: tuple[str, ...] = ()
    prep_minutes: int = 0
    uses_expiring: bool = False
    servings: int | None = None  # dolaptakinin yettiği kişi sayısı, biliniyorsa


def compute_diversity_score(
    candidate: RecipeCandidate,
    recent_cuisines: list[str],
    recent_proteins: list[str],
    *,
    available_equipment: list[str] | None = None,
) -> tuple[float, list[str]]:
    reasons: list[str] = []
    score = 0.70

    cuisines_norm = {c.strip().lower() for c in recent_cuisines if c.strip()}
    proteins_norm = {p.strip().lower() for p in recent_proteins if p.strip()}

    if candidate.cuisine.strip().lower() in cuisines_norm:
        score -= 0.35
        reasons.append(f"Son menülerde {candidate.cuisine} mutfağı tekrarlandı")
    else:
        score += 0.15
        reasons.append(f"Yeni mutfak çeşitliliği ({candidate.cuisine})")

    if candidate.main_protein.strip().lower() in proteins_norm:
        score -= 0.30
        reasons.append(f"Ana malzeme tekrarı ({candidate.main_protein})")
    else:
        score += 0.15
        reasons.append(f"Farklı ana bileşen ({candidate.main_protein})")

    if available_equipment is not None:
        equip_set = {e.strip().lower() for e in available_equipment}
        missing = [eq for eq in candidate.required_equipment if eq.strip().lower() not in equip_set]
        if missing:
            score -= 0.25
            reasons.append(f"Eksik ekipman: {', '.join(missing)}")

    clamped = max(0.0, min(1.0, round(score, 4)))
    return clamped, reasons


def _compute_stock_coverage(candidate: RecipeCandidate, stock_tokens: set[str]) -> float:
    if not candidate.ingredients:
        return 0.0
    tokens = {ing.strip().lower() for ing in candidate.ingredients if ing.strip()}
    if not tokens:
        return 0.0
    matched = len(tokens.intersection(stock_tokens))
    return round(matched / len(tokens), 4)


def _try_ollama_rerank_order(
    candidate_ids: list[str],
    *,
    base_url: str | None = None,
    model: str | None = None,
    timeout_s: float | None = None,
) -> list[str] | None:
    if not candidate_ids:
        return []
    url = (base_url or settings.ollama_base_url).rstrip("/") + "/api/generate"
    model_name = model or settings.ollama_model
    timeout = timeout_s if timeout_s is not None else min(float(settings.ollama_timeout_s), 5.0)

    prompt = (
        "Return ONLY comma-separated recipe_ids from this allowed list, no extra text: "
        + ", ".join(candidate_ids)
    )
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(
                url,
                json={"model": model_name, "prompt": prompt, "stream": False},
            )
            resp.raise_for_status()
            raw = str(resp.json().get("response", ""))
    except (httpx.HTTPError, ValueError, KeyError):
        return None

    allowed = set(candidate_ids)
    ordered: list[str] = []
    for part in raw.replace("\n", ",").split(","):
        token = part.strip()
        if token in allowed and token not in ordered:
            ordered.append(token)
    for cid in candidate_ids:
        if cid not in ordered:
            ordered.append(cid)
    return ordered


def select_diverse_safe_recipes(
    session: Session,
    household: Household,
    candidates: list[RecipeCandidate],
    stock_quantities: dict[str, Decimal],
    *,
    as_of: datetime,
    recent_cuisines: list[str] | None = None,
    recent_proteins: list[str] | None = None,
    limit: int = 5,
    use_ollama: bool = True,
    expiring_tokens: set[str] | None = None,
) -> list[RankedRecipe]:
    recent_c = recent_cuisines or []
    recent_p = recent_proteins or []
    stock_tokens = {k.strip().lower() for k, v in stock_quantities.items() if v > Decimal("0")}

    scored: list[tuple[RankedRecipe, RecipeCandidate]] = []
    for cand in candidates:
        safety = evaluate_recipe_safety(session, household, cand.ingredients, as_of=as_of)
        if not safety.is_safe_to_serve:
            continue

        coverage = _compute_stock_coverage(cand, stock_tokens)
        div_score, div_reasons = compute_diversity_score(
            cand,
            recent_c,
            recent_p,
            available_equipment=household.equipment or None,  # boş liste: girilmemiş
        )
        warn_penalty = 0.20 if safety.status == "warn" else 0.0
        rescued = sorted((expiring_tokens or set()).intersection(cand.ingredients))
        rescue_bonus = 0.10 if rescued else 0.0
        total = round((0.70 * coverage) + (0.20 * div_score) + rescue_bonus - warn_penalty, 4)

        reasons = list(div_reasons)
        reasons.append(f"Stok kapsamı: {int(coverage * 100)}%")
        if rescued:
            reasons.append("SKT'si yaklaşan ürünü değerlendirir")
        if safety.status == "warn":
            reasons.append("Güvenlik uyarısı (warn) ile sıralandı")

        ranked = RankedRecipe(
            recipe_id=cand.recipe_id,
            title=cand.title,
            cuisine=cand.cuisine,
            safety_status=safety.status,
            stock_coverage=coverage,
            diversity_score=div_score,
            total_score=total,
            planner_source="rule_fallback",
            reasons=reasons,
            available=tuple(i for i in cand.ingredients if i in stock_tokens),
            missing=tuple(i for i in cand.ingredients if i not in stock_tokens),
            prep_minutes=cand.prep_minutes,
            uses_expiring=bool(rescued),
        )
        scored.append((ranked, cand))

    scored.sort(key=lambda item: (-item[0].total_score, item[0].recipe_id))
    top_scored = scored[:limit]
    if not top_scored:
        return []

    source: PlannerSource = "rule_fallback"
    if use_ollama:
        ids = [item[0].recipe_id for item in top_scored]
        reranked_ids = _try_ollama_rerank_order(ids)
        if reranked_ids is not None:
            source = "ollama"
            order_map = {cid: idx for idx, cid in enumerate(reranked_ids)}
            top_scored.sort(key=lambda item: order_map.get(item[0].recipe_id, 999))

    return [replace(r, planner_source=source) for r, _ in top_scored]
