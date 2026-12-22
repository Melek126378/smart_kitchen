from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.lineage import LotLineage


@dataclass(frozen=True)
class ImpactedLot:
    lot_code: str
    depth: int
    cumulative_ratio: Decimal
    via_parent_lot: str


def record_lot_lineage(
    session: Session,
    *,
    household_id: int,
    product_id: int,
    parent_lot_code: str,
    child_lot_code: str,
    ratio: Decimal = Decimal("1.0000"),
    relation_type: str = "split",
) -> LotLineage:
    parent = parent_lot_code.strip()
    child = child_lot_code.strip()
    if not parent or not child:
        raise ValueError("parent_lot_code ve child_lot_code boş olamaz.")
    if ratio <= Decimal("0"):
        raise ValueError("ratio pozitif olmalıdır.")

    existing = session.scalar(
        select(LotLineage).where(
            LotLineage.household_id == household_id,
            LotLineage.parent_lot_code == parent,
            LotLineage.child_lot_code == child,
        )
    )
    if existing is not None:
        existing.ratio = ratio
        existing.relation_type = relation_type
        session.flush()
        return existing

    edge = LotLineage(
        household_id=household_id,
        product_id=product_id,
        parent_lot_code=parent,
        child_lot_code=child,
        ratio=ratio,
        relation_type=relation_type,
    )
    session.add(edge)
    session.flush()
    return edge


def get_impacted_lots(
    session: Session,
    household_id: int,
    root_lot_code: str,
    *,
    include_root: bool = False,
    max_depth: int = 16,
) -> list[ImpactedLot]:
    """Bozuk/şüpheli bir partiden türeyen tüm alt partileri özyinelemeli olarak bulur."""
    root = root_lot_code.strip()
    if not root or max_depth < 0:
        return []

    edges = list(
        session.scalars(
            select(LotLineage)
            .where(LotLineage.household_id == household_id)
            .order_by(LotLineage.id.asc())
        )
    )
    adj: dict[str, list[LotLineage]] = {}
    for edge in edges:
        adj.setdefault(edge.parent_lot_code, []).append(edge)

    results: list[ImpactedLot] = []
    if include_root:
        results.append(
            ImpactedLot(
                lot_code=root,
                depth=0,
                cumulative_ratio=Decimal("1.0000"),
                via_parent_lot="",
            )
        )

    visited: set[str] = {root}
    stack: list[tuple[str, int, Decimal]] = [(root, 0, Decimal("1.0000"))]

    while stack:
        current_lot, depth, current_ratio = stack.pop()
        if depth >= max_depth:
            continue

        for edge in adj.get(current_lot, []):
            next_ratio = (current_ratio * Decimal(str(edge.ratio))).quantize(Decimal("0.0001"))
            next_depth = depth + 1
            results.append(
                ImpactedLot(
                    lot_code=edge.child_lot_code,
                    depth=next_depth,
                    cumulative_ratio=next_ratio,
                    via_parent_lot=current_lot,
                )
            )
            if edge.child_lot_code not in visited:
                visited.add(edge.child_lot_code)
                stack.append((edge.child_lot_code, next_depth, next_ratio))

    return results
