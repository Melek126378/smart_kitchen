from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

_Q4 = Decimal("0.0001")
_Q2 = Decimal("0.01")


@dataclass(frozen=True)
class RiskAdjustedCost:
    unit_price: Decimal
    spoilage_probability: Decimal
    expected_effective_cost: Decimal
    shrinkflation_ratio: Decimal | None


def compute_effective_remaining_days(
    *,
    base_remaining_days: Decimal,
    outage_hours: int,
    storage_zone: str = "fridge",
    ambient_temp_c: float = 25.0,
) -> Decimal:
    """Kesinti ve ortam sıcaklığına göre kalan raf ömrünü (gün) hesaplar."""
    zone = storage_zone.strip().lower()
    if zone == "freezer":
        hourly_decay = Decimal("0.015")
    elif zone == "pantry":
        hourly_decay = Decimal("0.025")
    else:
        hourly_decay = Decimal("0.060")

    temp_delta = max(Decimal("0"), Decimal(str(ambient_temp_c - 20.0)))
        temp_factor = Decimal("1.0") + temp_delta * Decimal("0.03")
    lost_days = Decimal(max(0, outage_hours)) * hourly_decay * temp_factor
    remaining = base_remaining_days - lost_days
    if remaining < Decimal("0"):
        return Decimal("0.0000")
    return remaining.quantize(_Q4, rounding=ROUND_HALF_UP)


def compute_risk_adjusted_unit_cost(
    *,
    total_price: Decimal,
    quantity: Decimal,
    spoilage_probability: Decimal,
    previous_unit_price: Decimal | None = None,
) -> RiskAdjustedCost:
    """Bozulma riskine göre düzeltilmiş birim maliyet ve shrinkflation oranı."""
    if quantity <= Decimal("0"):
        raise ValueError("quantity pozitif olmalıdır.")
    prob = max(Decimal("0"), min(Decimal("0.95"), spoilage_probability))
    unit_price = (total_price / quantity).quantize(_Q2, rounding=ROUND_HALF_UP)

    denom = Decimal("1") - prob
    effective = (unit_price / denom).quantize(_Q2, rounding=ROUND_HALF_UP)

    ratio: Decimal | None = None
    if previous_unit_price is not None and previous_unit_price > Decimal("0"):
        ratio = (unit_price / previous_unit_price).quantize(_Q4, rounding=ROUND_HALF_UP)

    return RiskAdjustedCost(
        unit_price=unit_price,
        spoilage_probability=prob.quantize(_Q4, rounding=ROUND_HALF_UP),
        expected_effective_cost=effective,
        shrinkflation_ratio=ratio,
    )