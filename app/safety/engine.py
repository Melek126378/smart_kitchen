from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.ingredients import INGREDIENTS
from app.db.models.household import Household
from app.db.models.safety import AllergenCatalog, DrugFoodRule

DecisionStatus = Literal["allow", "warn", "block", "uncertain"]


@dataclass(frozen=True)
class SafetyFinding:
    code: str
    status: DecisionStatus
    reason: str
    source: str | None = None
    timing_window_hours: int | None = None


@dataclass(frozen=True)
class SafetyEvaluation:
    status: DecisionStatus
    findings: list[SafetyFinding]

    @property
    def is_safe_to_serve(self) -> bool:
        return self.status in ("allow", "warn")


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _collect_allergen_descendants(session: Session, root_code: str) -> set[str]:
    rows = list(session.scalars(select(AllergenCatalog)))
    id_to_code = {r.id: r.code for r in rows}
    parent_to_ids: dict[int | None, list[int]] = {}
    for r in rows:
        parent_to_ids.setdefault(r.parent_id, []).append(r.id)

    root = next((r for r in rows if r.code == root_code), None)
    result = {root_code}
    if root is None:
        return result

    stack = [root.id]
    while stack:
        curr_id = stack.pop()
        for child_id in parent_to_ids.get(curr_id, []):
            child_code = id_to_code.get(child_id)
            if child_code:
                result.add(child_code)
            stack.append(child_id)
    return result


def evaluate_recipe_safety(
    session: Session,
    household: Household,
    ingredient_tokens: list[str],
    *,
    as_of: datetime,
    max_rule_age_days: int = 365,
) -> SafetyEvaluation:
    findings: list[SafetyFinding] = []
    normalized_tokens = {t.strip().lower() for t in ingredient_tokens if t.strip()}
    as_of_utc = _as_utc(as_of)

    if not normalized_tokens:
        findings.append(
            SafetyFinding(
                code="EMPTY_INGREDIENTS",
                status="uncertain",
                reason="Tarif malzeme listesi boş; fail-closed belirsiz karar.",
            )
        )
        return SafetyEvaluation(status="uncertain", findings=findings)

    # 1. Alerjen kontrolü (hiyerarşi dahil)
    for allergen_code in household.allergens:
        code = allergen_code.strip().lower()
        expanded = _collect_allergen_descendants(session, code)
        matched = sorted(
            token
            for token in normalized_tokens
            if token in expanded
            or (token in INGREDIENTS and code in INGREDIENTS[token].allergens)
        )
        if matched:
            findings.append(
                SafetyFinding(
                    code="ALLERGEN_MATCH",
                    status="block",
                    reason=f"Alerjen çakışması ({code}): {', '.join(matched)}",
                    source="EU_1169_2011_ANNEX_II",
                )
            )

    # Alerjisi olan hanede içeriği bilinmeyen malzeme güvenli sayılmaz.
    if household.allergens:
        catalog_codes = set(session.scalars(select(AllergenCatalog.code)))
        unknown = sorted(normalized_tokens - set(INGREDIENTS) - catalog_codes)
        if unknown:
            findings.append(
                SafetyFinding(
                    code="UNKNOWN_INGREDIENT",
                    status="uncertain",
                    reason=f"Alerjen bilgisi olmayan malzeme: {', '.join(unknown)}",
                )
            )

    # 2. İlaç-gıda etkileşim kontrolü (fail-closed)
    for med in household.medications:
        drug_class = str(med.get("drug_class", "")).strip().lower()
        if not drug_class:
            findings.append(
                SafetyFinding(
                    code="MISSING_DRUG_CLASS",
                    status="uncertain",
                    reason="İlaç sınıfı tanımlı değil; fail-closed inceleme gerekli.",
                )
            )
            continue

        rules = list(
            session.scalars(select(DrugFoodRule).where(DrugFoodRule.drug_class == drug_class))
        )
        if not rules:
            findings.append(
                SafetyFinding(
                    code="NO_DRUG_RULE",
                    status="uncertain",
                    reason=f"'{drug_class}' için aktif ilaç-gıda kuralı bulunamadı.",
                )
            )
            continue

        for rule in rules:
            if rule.food.lower() not in normalized_tokens:
                continue

            effective_utc = _as_utc(rule.effective_from)
            age_days = (as_of_utc - effective_utc).total_seconds() / 86400.0
            if age_days > max_rule_age_days or rule.confidence < Decimal("0.50"):
                findings.append(
                    SafetyFinding(
                        code="STALE_OR_LOW_CONF_RULE",
                        status="uncertain",
                        reason=f"Kural bayat veya düşük güvenli: {drug_class}/{rule.food}",
                        source=rule.source,
                    )
                )
                continue

            if rule.severity == "contraindicated":
                status: DecisionStatus = "block"
            elif rule.severity in ("avoid", "timing", "monitor"):
                status = "warn"
            else:
                status = "uncertain"

            findings.append(
                SafetyFinding(
                    code=f"DRUG_FOOD_{rule.severity.upper()}",
                    status=status,
                    reason=f"{drug_class} + {rule.food} ({rule.mechanism or 'interaction'})",
                    source=rule.source,
                    timing_window_hours=rule.timing_window_hours,
                )
            )

    if any(f.status == "block" for f in findings):
        final_status: DecisionStatus = "block"
    elif any(f.status == "uncertain" for f in findings):
        final_status = "uncertain"
    elif any(f.status == "warn" for f in findings):
        final_status = "warn"
    else:
        final_status = "allow"

    return SafetyEvaluation(status=final_status, findings=findings)
