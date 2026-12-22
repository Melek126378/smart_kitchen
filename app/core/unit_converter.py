from decimal import ROUND_HALF_UP, Decimal

_Q3 = Decimal("0.001")

_MASS_TO_G: dict[str, Decimal] = {
    "g": Decimal("1"),
    "gr": Decimal("1"),
    "kg": Decimal("1000"),
}

_VOLUME_TO_ML: dict[str, Decimal] = {
    "ml": Decimal("1"),
    "l": Decimal("1000"),
    "lt": Decimal("1000"),
}


class UnitConversionError(ValueError):
    """Desteklenmeyen veya uyumsuz birim dönüşümü."""


def convert_quantity(
    qty: Decimal,
    from_unit: str,
    to_unit: str,
    *,
    density_g_per_ml: Decimal | None = None,
) -> Decimal:
    src = from_unit.strip().lower()
    dst = to_unit.strip().lower()

    if src == dst:
        return qty.quantize(_Q3, rounding=ROUND_HALF_UP)

    if src in _MASS_TO_G and dst in _MASS_TO_G:
        grams = qty * _MASS_TO_G[src]
        return (grams / _MASS_TO_G[dst]).quantize(_Q3, rounding=ROUND_HALF_UP)

    if src in _VOLUME_TO_ML and dst in _VOLUME_TO_ML:
        ml = qty * _VOLUME_TO_ML[src]
        return (ml / _VOLUME_TO_ML[dst]).quantize(_Q3, rounding=ROUND_HALF_UP)

    if density_g_per_ml is not None and density_g_per_ml > Decimal("0"):
        if src in _VOLUME_TO_ML and dst in _MASS_TO_G:
            grams = qty * _VOLUME_TO_ML[src] * density_g_per_ml
            return (grams / _MASS_TO_G[dst]).quantize(_Q3, rounding=ROUND_HALF_UP)
        if src in _MASS_TO_G and dst in _VOLUME_TO_ML:
            ml = (qty * _MASS_TO_G[src]) / density_g_per_ml
            return (ml / _VOLUME_TO_ML[dst]).quantize(_Q3, rounding=ROUND_HALF_UP)

    raise UnitConversionError(f"Birim dönüştürülemedi: {from_unit} -> {to_unit}")
