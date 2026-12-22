from app.db.base import Base
from app.db.models import (
    AllergenCatalog,
    CurrentStockProjection,
    DrugFoodRule,
    Household,
    Product,
    ProductVariant,
    QuarantineQueue,
    StockLedger,
)
from app.db.session import engine
from app.ui.main_window import run_app


def main() -> int:
    Base.metadata.create_all(bind=engine)
    _ = (
        AllergenCatalog,
        CurrentStockProjection,
        DrugFoodRule,
        Household,
        Product,
        ProductVariant,
        QuarantineQueue,
        StockLedger,
    )
    return run_app()


if __name__ == "__main__":
    raise SystemExit(main())
