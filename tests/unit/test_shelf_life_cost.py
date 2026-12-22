from decimal import Decimal

import pytest

from app.simulation.shelf_life import (
    compute_effective_remaining_days,
    compute_risk_adjusted_unit_cost,
)


def test_effective_remaining_days_respects_storage_zone() -> None:
    fridge = compute_effective_remaining_days(
        base_remaining_days=Decimal("5.0"),
        outage_hours=6,
        storage_zone="fridge",
        ambient_temp_c=30.0,
    )
    freezer = compute_effective_remaining_days(
        base_remaining_days=Decimal("5.0"),
        outage_hours=6,
        storage_zone="freezer",
        ambient_temp_c=30.0,
    )
    assert freezer > fridge
    assert fridge >= Decimal("0")


def test_risk_adjusted_cost_and_shrinkflation() -> None:
    res = compute_risk_adjusted_unit_cost(
        total_price=Decimal("120.00"),
        quantity=Decimal("1.0"),
        spoilage_probability=Decimal("0.20"),
        previous_unit_price=Decimal("100.00"),
    )
    assert res.unit_price == Decimal("120.00")
    assert res.expected_effective_cost == Decimal("150.00")
    assert res.shrinkflation_ratio == Decimal("1.2000")


def test_risk_adjusted_cost_rejects_non_positive_qty() -> None:
    with pytest.raises(ValueError):
        compute_risk_adjusted_unit_cost(
            total_price=Decimal("50.00"),
            quantity=Decimal("0"),
            spoilage_probability=Decimal("0.10"),
        )