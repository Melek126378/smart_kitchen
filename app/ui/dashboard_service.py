from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.ingredients import product_allergens, tokens_for_product
from app.db.models import CurrentStockProjection, Household, Product, QuarantineQueue
from app.db.session import SessionLocal
from app.ingest.guardrail import review_quarantine_item
from app.recipes.catalog import BUILTIN_RECIPES
from app.recipes.engine import RankedRecipe, select_diverse_safe_recipes
from app.simulation.engine import OutageSimulationResult, simulate_power_outage

_EXPIRING_DAYS = 5


@dataclass(frozen=True)
class QuarantineSummary:
    id: int
    source_type: str
    risk_score: int
    triggered_rules: str
    status: str
    redacted_preview: str


@dataclass(frozen=True)
class StockRow:
    product_id: int
    product_name: str
    lot_code: str
    quantity: Decimal
    unit: str
    expires_on: date | None
    allergens: tuple[str, ...] = ()


@dataclass(frozen=True)
class DashboardSnapshot:
    household_name: str
    stock_rows: list[StockRow]
    quarantine_rows: list[QuarantineSummary]
    outage: OutageSimulationResult
    recipes: list[RankedRecipe]
    servings: int = 2


def expiry_status(expires_on: date | None, today: date) -> tuple[str, str]:
    """(gösterilecek metin, düzey) döndürür; düzey: ok, soon, expired."""
    if expires_on is None:
        return ("-", "ok")
    days = (expires_on - today).days
    if days < 0:
        return ("Tarihi geçti", "expired")
    if days == 0:
        return ("Bugün son gün", "soon")
    return (f"{days} gün kaldı", "soon" if days <= _EXPIRING_DAYS else "ok")


def freshness_percent(expires_on: date | None, today: date) -> int:
    """Tazelik çubuğu: 30 gün ve üzeri dolu, son gün neredeyse boş."""
    if expires_on is None:
        return 100
    days = (expires_on - today).days
    return max(4, min(100, round(days * 100 / 30)))


def fridge_headline(rows: list[StockRow], recipe_count: int, today: date) -> tuple[str, str]:
    """Dolabım ekranının üstündeki başlık ve açıklama."""
    if not rows:
        return (
            "Dolabınız sizi bekliyor",
            "İlk ürünü ekleyin; tarihini takip edip tarif önerelim.",
        )
    recipes = f"{recipe_count} tarif hazır." if recipe_count else "Henüz uyan tarif yok."
    expired = [row for row in rows if expiry_status(row.expires_on, today)[1] == "expired"]
    soon = [row for row in rows if expiry_status(row.expires_on, today)[1] == "soon"]
    if expired:
        return (
            f"{len(expired)} ürünün tarihi geçmiş",
            f"Önce {expired[0].product_name} ürününü kontrol edin. {recipes}",
        )
    if soon:
        return (
            f"Önce bunu değerlendirin: {soon[0].product_name}",
            f"{len(soon)} ürünün tarihi yaklaşıyor. {recipes}",
        )
    return ("Dolabınız iyi durumda", f"{len(rows)} ürün var, acele eden yok. {recipes}")


def load_dashboard_snapshot(
    *,
    session: Session | None = None,
    outage_hours: int = 6,
    ambient_temp_c: float = 28.0,
    use_ollama: bool = False,
) -> DashboardSnapshot:
    owns_session = session is None
    db = session or SessionLocal()
    try:
        household = db.scalar(select(Household).order_by(Household.id.asc()).limit(1))
        if household is None:
            household = Household(
                name="Varsayılan Hane",
                servings=2,
                equipment=["stove", "oven"],
                allergens=[],
                medications=[],
            )
            db.add(household)
            db.flush()

        projections = db.execute(
            select(CurrentStockProjection, Product.name)
            .join(Product, Product.id == CurrentStockProjection.product_id)
            .where(
                CurrentStockProjection.household_id == household.id,
                CurrentStockProjection.quantity > Decimal("0"),
            )
            .order_by(
                CurrentStockProjection.nearest_expiry.is_(None),
                CurrentStockProjection.nearest_expiry.asc(),
                Product.name.asc(),
            )
        ).all()
        stock_rows: list[StockRow] = []
        stock_map: dict[str, Decimal] = {}
        expiring: set[str] = set()
        today = date.today()
        for p, product_name in projections:
            stock_rows.append(
                StockRow(
                    product_id=p.product_id,
                    product_name=product_name,
                    lot_code=p.lot_code,
                    quantity=Decimal(str(p.quantity)),
                    unit=p.unit,
                    expires_on=p.nearest_expiry.date() if p.nearest_expiry else None,
                    allergens=product_allergens(product_name, household.allergens),
                )
            )
            expires_on = stock_rows[-1].expires_on
            if expires_on is not None and expires_on < today:
                continue  # tarihi geçen ürün tarife önerilmez
            for token in tokens_for_product(product_name):
                stock_map[token] = Decimal(str(p.quantity))
                if expires_on is not None and expires_on <= today + timedelta(days=_EXPIRING_DAYS):
                    expiring.add(token)

        q_items = list(
            db.scalars(select(QuarantineQueue).order_by(QuarantineQueue.id.desc()).limit(30))
        )
        quarantine_rows = [
            QuarantineSummary(
                id=q.id,
                source_type=q.source_type,
                risk_score=q.risk_score,
                triggered_rules=q.triggered_rules,
                status=q.status,
                redacted_preview=q.redacted_preview,
            )
            for q in q_items
        ]

        now = datetime.now(UTC)
        outage = simulate_power_outage(
            db,
            household.id,
            as_of=now,
            outage_hours=outage_hours,
            ambient_temp_c=ambient_temp_c,
        )
        recipes = select_diverse_safe_recipes(
            db,
            household,
            list(BUILTIN_RECIPES),
            stock_map,
            as_of=now,
            use_ollama=use_ollama,
            expiring_tokens=expiring,
            limit=8,
        )
        recipes = [recipe for recipe in recipes if recipe.available]

        return DashboardSnapshot(
            household_name=household.name,
            stock_rows=stock_rows,
            quarantine_rows=quarantine_rows,
            outage=outage,
            recipes=recipes,
            servings=household.servings,
        )
    finally:
        if owns_session:
            db.close()


def decide_quarantine(
    quarantine_id: int,
    *,
    decision: Literal["approved", "rejected"],
    note: str | None = None,
    session: Session | None = None,
) -> None:
    owns_session = session is None
    db = session or SessionLocal()
    try:
        review_quarantine_item(db, quarantine_id, decision=decision, reviewer_note=note)
        db.commit()
    finally:
        if owns_session:
            db.close()
