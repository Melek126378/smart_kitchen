from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.ledger import CurrentStockProjection
from app.db.models.product import ProductVariant

_Q3 = Decimal("0.001")
_Q2 = Decimal("0.01")


@dataclass(frozen=True)
class SpoilageItem:
    product_id: int
    lot_code: str
    quantity: Decimal
    unit: str
    at_risk_qty: Decimal
    hours_to_expiry: float | None
    reason: str


@dataclass(frozen=True)
class OutageSimulationResult:
    household_id: int
    outage_hours: int
    ambient_temp_c: float
    total_at_risk_items: int
    estimated_spoilage_qty: Decimal
    items: list[SpoilageItem]


@dataclass(frozen=True)
class ShrinkflationFinding:
    product_id: int
    baseline_variant_id: int
    current_variant_id: int
    baseline_weight_g: Decimal
    current_weight_g: Decimal
    weight_drop_pct: Decimal
    unit_price_change_pct: Decimal
    flagged: bool


def _quantize_qty(val: Decimal) -> Decimal:
    return val.quantize(_Q3, rounding=ROUND_HALF_UP)


def _quantize_pct(val: Decimal) -> Decimal:
    return val.quantize(_Q2, rounding=ROUND_HALF_UP)


def simulate_power_outage(
    session: Session,
    household_id: int,
    *,
    as_of: datetime,
    outage_hours: int = 6,
    ambient_temp_c: float = 28.0,
) -> OutageSimulationResult:
    if outage_hours < 0:
        raise ValueError("outage_hours negatif olamaz.")

    projections = list(
        session.scalars(
            select(CurrentStockProjection).where(
                CurrentStockProjection.household_id == household_id,
                CurrentStockProjection.quantity > Decimal("0"),
            )
        )
    )

    # Kesinti süresi + ortam sıcaklığına göre basit bozulma çarpanı (MVP deterministik model)
    temp_factor = Decimal("1.0") + (
        Decimal(str(max(0.0, ambient_temp_c - 20.0))) * Decimal("0.03")
    )
    horizon = as_of + timedelta(hours=outage_hours)

    items: list[SpoilageItem] = []
    total_at_risk_qty = Decimal("0")

    for proj in projections:
        qty = Decimal(str(proj.quantity))
        hours_left: float | None = None
        risk_ratio = Decimal("0")
        reason = "SKT penceresi dışında"

        if proj.nearest_expiry is not None:
            exp = proj.nearest_expiry
            if exp.tzinfo is None and as_of.tzinfo is not None:
                exp = exp.replace(tzinfo=as_of.tzinfo)
            hours_left = round((exp - as_of).total_seconds() / 3600.0, 2)

            if exp <= horizon:
                risk_ratio = min(Decimal("1.0"), Decimal("0.35") * temp_factor)
                reason = f"Kesinti ufkunda SKT ({outage_hours}s)"
            elif outage_hours >= 6 and proj.unit.lower() in ("ml", "l", "g", "kg"):
                risk_ratio = min(Decimal("0.60"), Decimal("0.10") * temp_factor)
                reason = "Soğuk zincir sapması riski"

        at_risk = _quantize_qty(qty * risk_ratio)
        if at_risk > Decimal("0"):
            total_at_risk_qty += at_risk
            items.append(
                SpoilageItem(
                    product_id=proj.product_id,
                    lot_code=proj.lot_code,
                    quantity=_quantize_qty(qty),
                    unit=proj.unit,
                    at_risk_qty=at_risk,
                    hours_to_expiry=hours_left,
                    reason=reason,
                )
            )

    return OutageSimulationResult(
        household_id=household_id,
        outage_hours=outage_hours,
        ambient_temp_c=ambient_temp_c,
        total_at_risk_items=len(items),
        estimated_spoilage_qty=_quantize_qty(total_at_risk_qty),
        items=items,
    )


def detect_shrinkflation(
    session: Session,
    product_id: int,
    *,
    weight_drop_threshold_pct: Decimal = Decimal("5.0"),
) -> ShrinkflationFinding | None:
    variants = list(
        session.scalars(
            select(ProductVariant)
            .where(ProductVariant.product_id == product_id)
            .order_by(ProductVariant.valid_from.asc(), ProductVariant.id.asc())
        )
    )
    if len(variants) < 2:
        return None

    base = variants[0]
    curr = variants[-1]

    base_w = Decimal(str(base.net_weight_g))
    curr_w = Decimal(str(curr.net_weight_g))
    if base_w <= Decimal("0") or curr_w <= Decimal("0"):
        return None

    weight_drop_pct = _quantize_pct(((base_w - curr_w) / base_w) * Decimal("100"))

    base_unit_price = Decimal(str(base.price_try)) / base_w
    curr_unit_price = Decimal(str(curr.price_try)) / curr_w
    unit_price_change_pct = _quantize_pct(
        ((curr_unit_price - base_unit_price) / base_unit_price) * Decimal("100")
    )

    flagged = weight_drop_pct >= weight_drop_threshold_pct and unit_price_change_pct > Decimal("0")

    return ShrinkflationFinding(
        product_id=product_id,
        baseline_variant_id=base.id,
        current_variant_id=curr.id,
        baseline_weight_g=base_w,
        current_weight_g=curr_w,
        weight_drop_pct=weight_drop_pct,
        unit_price_change_pct=unit_price_change_pct,
        flagged=flagged,
    )
