import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models.ledger import CurrentStockProjection, StockLedger

GENESIS_HASH = "0" * 64
_QTY_STEP = Decimal("0.001")  # delta_qty sütunu Numeric(12, 3)


class LedgerIntegrityError(RuntimeError):
    """Ledger hash zinciri veya değişmezlik kuralı bozulduğunda fırlatılır."""


@dataclass(frozen=True)
class LedgerAppendInput:
    household_id: int
    product_id: int
    event_type: str
    delta_qty: Decimal
    unit: str
    occurred_at: datetime
    idempotency_key: str
    lot_code: str | None = None
    expires_at: datetime | None = None
    note: str | None = None


@dataclass
class _StockState:
    quantity: Decimal
    unit: str
    nearest_expiry: datetime | None
    last_ledger_id: int


def build_idempotency_key(payload: dict[str, object]) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _normalize_qty(value: Decimal) -> Decimal:
    return Decimal(str(value)).quantize(_QTY_STEP, rounding=ROUND_HALF_UP)


def _as_utc(value: datetime) -> datetime:
    """SQLite saat dilimini saklamaz; dilimsiz değerler UTC kabul edilir."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def compute_entry_hash(
    *,
    household_id: int,
    product_id: int,
    lot_code: str | None,
    event_type: str,
    delta_qty: Decimal,
    unit: str,
    occurred_at: datetime,
    idempotency_key: str,
    prev_hash: str,
) -> str:
    canonical = json.dumps(
        {
            "household_id": household_id,
            "product_id": product_id,
            "lot_code": lot_code or "",
            "event_type": event_type,
            "delta_qty": format(delta_qty, "f"),
            "unit": unit,
            "occurred_at": _as_utc(occurred_at).isoformat(),
            "idempotency_key": idempotency_key,
            "prev_hash": prev_hash,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def append_ledger_entry(session: Session, data: LedgerAppendInput) -> StockLedger:
    existing = session.scalar(
        select(StockLedger).where(StockLedger.idempotency_key == data.idempotency_key)
    )
    if existing is not None:
        return existing

    delta_qty = _normalize_qty(data.delta_qty)
    last_entry = session.scalar(select(StockLedger).order_by(StockLedger.id.desc()).limit(1))
    prev_hash = last_entry.entry_hash if last_entry is not None else GENESIS_HASH

    entry_hash = compute_entry_hash(
        household_id=data.household_id,
        product_id=data.product_id,
        lot_code=data.lot_code,
        event_type=data.event_type,
        delta_qty=delta_qty,
        unit=data.unit,
        occurred_at=data.occurred_at,
        idempotency_key=data.idempotency_key,
        prev_hash=prev_hash,
    )

    row = StockLedger(
        household_id=data.household_id,
        product_id=data.product_id,
        lot_code=data.lot_code,
        event_type=data.event_type,
        delta_qty=delta_qty,
        unit=data.unit,
        occurred_at=data.occurred_at,
        expires_at=data.expires_at,
        idempotency_key=data.idempotency_key,
        prev_hash=prev_hash,
        entry_hash=entry_hash,
        note=data.note,
    )
    session.add(row)
    session.flush()
    rebuild_all_projections(session)
    return row


def verify_ledger_chain(session: Session) -> bool:
    entries = list(session.scalars(select(StockLedger).order_by(StockLedger.id.asc())))
    expected_prev = GENESIS_HASH

    for entry in entries:
        if entry.prev_hash != expected_prev:
            raise LedgerIntegrityError(f"prev_hash uyuşmazlığı: ledger_id={entry.id}")
        qty = _normalize_qty(entry.delta_qty)
        # Eski kayıtlar miktarı "1.000" yerine formdan geldiği gibi ("1.0") hash'liyordu.
        legacy_qty = Decimal(str(float(qty)))
        valid_hashes = {
            compute_entry_hash(
                household_id=entry.household_id,
                product_id=entry.product_id,
                lot_code=entry.lot_code,
                event_type=entry.event_type,
                delta_qty=candidate,
                unit=entry.unit,
                occurred_at=entry.occurred_at,
                idempotency_key=entry.idempotency_key,
                prev_hash=entry.prev_hash,
            )
            for candidate in (qty, legacy_qty)
        }
        if entry.entry_hash not in valid_hashes:
            raise LedgerIntegrityError(f"entry_hash bozulmuş: ledger_id={entry.id}")
        expected_prev = entry.entry_hash

    return True


def rebuild_all_projections(session: Session) -> int:
    session.execute(delete(CurrentStockProjection))
    entries = list(session.scalars(select(StockLedger).order_by(StockLedger.id.asc())))

    state: dict[tuple[int, int, str], _StockState] = {}
    for entry in entries:
        lot_key = entry.lot_code or ""
        expires_at = _as_utc(entry.expires_at) if entry.expires_at is not None else None
        key = (entry.household_id, entry.product_id, lot_key)
        current = state.get(key)
        if current is None:
            current = _StockState(
                quantity=Decimal("0"),
                unit=entry.unit,
                nearest_expiry=expires_at,
                last_ledger_id=entry.id,
            )
            state[key] = current

        current.quantity = current.quantity + Decimal(str(entry.delta_qty))
        current.unit = entry.unit
        current.last_ledger_id = entry.id

        if expires_at is not None:
            if current.nearest_expiry is None or expires_at < current.nearest_expiry:
                current.nearest_expiry = expires_at
        if current.quantity <= Decimal("0"):
            # Parti bitti: sonraki alış eski SKT'yi miras almasın
            current.nearest_expiry = None

    count = 0
    for (household_id, product_id, lot_key), info in state.items():
        session.add(
            CurrentStockProjection(
                household_id=household_id,
                product_id=product_id,
                lot_code=lot_key,
                quantity=info.quantity,
                unit=info.unit,
                nearest_expiry=info.nearest_expiry,
                last_ledger_id=info.last_ledger_id,
            )
        )
        count += 1

    session.flush()
    return count
