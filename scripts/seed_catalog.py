from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select

from app.db.base import Base
from app.db.models import AllergenCatalog, DrugFoodRule, Household, Product, ProductVariant
from app.db.session import SessionLocal, engine


def seed() -> None:
    Base.metadata.create_all(bind=engine)
    effective = datetime(2026, 1, 1, tzinfo=UTC)

    with SessionLocal() as session:
        allergens = [
            ("milk", "Süt", None),
            ("lactose", "Laktoz", "milk"),
            ("gluten", "Gluten / Buğday", None),
            ("eggs", "Yumurta", None),
            ("peanuts", "Yer Fıstığı", None),
        ]
        code_to_id: dict[str, int] = {}
        for code, name_tr, parent_code in allergens:
            existing = session.scalar(select(AllergenCatalog).where(AllergenCatalog.code == code))
            if existing is None:
                parent_id = code_to_id.get(parent_code) if parent_code else None
                row = AllergenCatalog(
                    code=code,
                    name_tr=name_tr,
                    parent_id=parent_id,
                    source="EU_1169_2011_ANNEX_II",
                    source_version="2026.1",
                    effective_from=effective,
                    confidence=Decimal("1.00"),
                )
                session.add(row)
                session.flush()
                code_to_id[code] = row.id
            else:
                code_to_id[code] = existing.id

        rules = [
            ("statin", "grapefruit", "CYP3A4", "avoid", None, False),
            ("warfarin", "kale", "VIT_K_ANTAGONISM", "monitor", None, True),
            ("levothyroxine", "calcium", "ABSORPTION", "timing", 4, False),
        ]
        for drug_class, food, mech, sev, window_h, dose_dep in rules:
            exists = session.scalar(
                select(DrugFoodRule).where(
                    DrugFoodRule.drug_class == drug_class,
                    DrugFoodRule.food == food,
                )
            )
            if exists is None:
                session.add(
                    DrugFoodRule(
                        drug_class=drug_class,
                        food=food,
                        mechanism=mech,
                        severity=sev,
                        timing_window_hours=window_h,
                        dose_dependent=dose_dep,
                        source="FDA_EMA_TITCK",
                        source_version="2026.1",
                        effective_from=effective,
                        confidence=Decimal("0.95"),
                    )
                )

        prod = session.scalar(select(Product).where(Product.sku == "SKU-SUT-1L"))
        if prod is None:
            prod = Product(
                sku="SKU-SUT-1L",
                name="Tam Yağlı Süt",
                base_unit="ml",
                barcode="869000000001",
            )
            session.add(prod)
            session.flush()
            session.add(
                ProductVariant(
                    product_id=prod.id,
                    label="1000 ml Kutu",
                    net_weight_g=Decimal("1030.00"),
                    price_try=Decimal("38.50"),
                    valid_from=effective,
                    source="GS1_TR_SEED",
                    source_version="2026.1",
                    effective_from=effective,
                    confidence=Decimal("1.00"),
                )
            )

        hh = session.scalar(select(Household).where(Household.name == "Varsayılan Hane"))
        if hh is None:
            session.add(
                Household(
                    name="Varsayılan Hane",
                    servings=2,
                    diet_tags=[],
                    equipment=["stove", "oven"],
                    allergens=[],
                    medications=[],
                )
            )

        session.commit()


if __name__ == "__main__":
    seed()
