import json
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

import httpx
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models.household import Household
from app.safety.engine import evaluate_recipe_safety


class OllamaRecipeItem(BaseModel):
    bucket: Literal["fast_safe", "diverse_cuisine", "waste_rescue"]
    title: str = Field(min_length=2, max_length=120)
    cuisine: str = Field(min_length=2, max_length=40)
    technique: str = Field(min_length=2, max_length=40)
    prep_minutes: int = Field(ge=1, le=240)
    ingredients: list[str] = Field(min_length=1, max_length=25)


class OllamaPlanResponse(BaseModel):
    recipes: list[OllamaRecipeItem] = Field(min_length=1, max_length=6)


@dataclass(frozen=True)
class ValidatedPlanResult:
    source: Literal["ollama", "rule_fallback"]
    accepted: list[OllamaRecipeItem]
    rejected_reasons: list[str]


def validate_ollama_json_payload(
    session: Session,
    household: Household,
    raw_json_text: str,
    *,
    allowed_stock_tokens: set[str],
    as_of: datetime,
) -> ValidatedPlanResult:
    try:
        data = json.loads(raw_json_text)
        parsed = OllamaPlanResponse.model_validate(data)
    except (json.JSONDecodeError, ValidationError) as exc:
        return ValidatedPlanResult(
            source="rule_fallback",
            accepted=[],
            rejected_reasons=[f"JSON şema hatası: {exc}"],
        )

    accepted: list[OllamaRecipeItem] = []
    rejected: list[str] = []

    for item in parsed.recipes:
        norm_ings = [i.strip().lower() for i in item.ingredients if i.strip()]
        unknown = sorted(set(norm_ings) - allowed_stock_tokens)
        if unknown:
            rejected.append(f"{item.title}: stokta olmayan malzeme ({', '.join(unknown)})")
            continue

        safety = evaluate_recipe_safety(session, household, norm_ings, as_of=as_of)
        if not safety.is_safe_to_serve:
            rejected.append(f"{item.title}: güvenlik engeli ({safety.status})")
            continue

        accepted.append(item)

    if not accepted:
        return ValidatedPlanResult(
            source="rule_fallback",
            accepted=[],
            rejected_reasons=rejected or ["Geçerli tarif üretilemedi"],
        )

    return ValidatedPlanResult(
        source="ollama",
        accepted=accepted,
        rejected_reasons=rejected,
    )


def fetch_and_validate_ollama_plan(
    session: Session,
    household: Household,
    *,
    allowed_stock_tokens: set[str],
    as_of: datetime,
    prompt_context: str,
    base_url: str | None = None,
    model: str | None = None,
    timeout_s: float = 6.0,
) -> ValidatedPlanResult:
    url = (base_url or settings.ollama_base_url).rstrip("/") + "/api/generate"
    model_name = model or settings.ollama_model
    schema_hint = (
        '{"recipes":[{"bucket":"fast_safe|diverse_cuisine|waste_rescue",'
        '"title":"...","cuisine":"...","technique":"...","prep_minutes":20,'
        '"ingredients":["..."]}]}'
    )
    prompt = f"Return ONLY valid JSON matching {schema_hint}. Context: {prompt_context}"
    try:
        with httpx.Client(timeout=timeout_s) as client:
            resp = client.post(
                url,
                json={"model": model_name, "prompt": prompt, "format": "json", "stream": False},
            )
            resp.raise_for_status()
            raw_response = str(resp.json().get("response", ""))
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        return ValidatedPlanResult(
            source="rule_fallback",
            accepted=[],
            rejected_reasons=[f"Ollama erişim hatası: {exc}"],
        )

    return validate_ollama_json_payload(
        session,
        household,
        raw_response,
        allowed_stock_tokens=allowed_stock_tokens,
        as_of=as_of,
    )
