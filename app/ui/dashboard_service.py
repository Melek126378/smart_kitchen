from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import CurrentStockProjection, Household, QuarantineQueue
from app.db.session import SessionLocal
from app.ingest.guardrail import review_quarantine_item
from app.recipes.engine import RankedRecipe, RecipeCandidate, select_diverse_safe_recipes
from app.simulation.engine import OutageSimulationResult, simulate_power_outage


@dataclass(frozen=True)
class QuarantineSummary:
    id: int
    source_type: str
    risk_score: int
    triggered_rules: str
    status: str
    redacted_preview: str


@dataclass(frozen=True)
class DashboardSnapshot:
    household_name: str
    stock_rows: list[tuple[int, str, str, str]]
    quarantine_rows: list[QuarantineSummary]
    outage: OutageSimulationResult
    recipes: list[RankedRecipe]


def _default_candidates() -> list[RecipeCandidate]:
    return [
        RecipeCandidate(
            recipe_id="R-LENTIL",
            title="Mercimek Çorbası",
            cuisine="Turkish",
            main_protein="lentil",
            ingredients=["lentil", "onion"],
            required_equipment=["stove"],
            prep_minutes=25,
        ),
        RecipeCandidate(
            recipe_id="R-TOFU",
            title="Tofu Wok",
            cuisine="Asian",
            main_protein="tofu",
            ingredients=["tofu", "rice"],
            required_equipment=["stove"],
            prep_minutes=15,
        ),
        RecipeCandidate(
            recipe_id="R-PASTA",
            title="Domatesli Makarna",
            cuisine="Italian",
            main_protein="wheat",
            ingredients=["gluten", "tomato"],
            required_equipment=["stove"],
            prep_minutes=18,
        ),
    ]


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

        projections = list(
            db.scalars(
                select(CurrentStockProjection).where(
                    CurrentStockProjection.household_id == household.id
                )
            )
        )
        stock_rows: list[tuple[int, str, str, str]] = []
        stock_map: dict[str, Decimal] = {}
        for p in projections:
            lot = p.lot_code or "-"
            qty_str = f"{Decimal(str(p.quantity))} {p.unit}"
            exp_str = p.nearest_expiry.isoformat() if p.nearest_expiry else "-"
            stock_rows.append((p.product_id, lot, qty_str, exp_str))
            stock_map[f"product_{p.product_id}"] = Decimal(str(p.quantity))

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
            _default_candidates(),
            stock_map,
            as_of=now,
            use_ollama=use_ollama,
        )

        return DashboardSnapshot(
            household_name=household.name,
            stock_rows=stock_rows,
            quarantine_rows=quarantine_rows,
            outage=outage,
            recipes=recipes,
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
