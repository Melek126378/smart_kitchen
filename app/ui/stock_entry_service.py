import hashlib
import re
import uuid
from datetime import UTC, datetime, time
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Household, Product
from app.db.session import SessionLocal
from app.ledger.service import (
    LedgerAppendInput,
    append_ledger_entry,
    build_idempotency_key,
)


def add_stock_entry(
    *,
    product_name: str,
    lot_code: str,
    quantity: Decimal,
    expires_on_iso: str,
    unit: str = "adet",
    household_id: int = 1,
    request_id: str | None = None,
    session: Session | None = None,
) -> int:
    """Ürün, parti kodu, miktar ve SKT bilgisini ledger'a yeni kayıt olarak yazar.

    Her çağrı ayrı bir kayıttır; aynı request_id ile tekrar denemek ikinci kayıt açmaz.
    """
    clean_name = product_name.strip()
    clean_lot = lot_code.strip()
    if not clean_name:
        raise ValueError("Ürün adı boş olamaz.")
    if not clean_lot:
        raise ValueError("Parti kodu boş olamaz.")
    if quantity <= Decimal("0"):
        raise ValueError("Miktar 0'dan büyük olmalıdır.")

    parsed_date = datetime.fromisoformat(expires_on_iso).date()
    now_utc = datetime.now(UTC)
    expires_at = datetime.combine(parsed_date, time(23, 59), tzinfo=UTC)

    owns_session = session is None
    db = session if session is not None else SessionLocal()
    try:
        household = db.get(Household, household_id)
        if household is None:
            household = Household(id=household_id, name=f"Hane {household_id}", servings=2)
            db.add(household)
            db.flush()

        product = db.scalar(select(Product).where(Product.name == clean_name))
        if product is None:
            slug = re.sub(r"[^A-Z0-9]+", "-", clean_name.upper()).strip("-")[:12] or "ITEM"
            digest = hashlib.sha1(f"{clean_name}|{clean_lot}".encode()).hexdigest()[:6].upper()
            sku_code = f"SKU-{slug}-{digest}"
            product = Product(sku=sku_code, name=clean_name)
        db.add(product)
        db.flush()

        payload: dict[str, object] = {
            "source": "ui_form",
            "request_id": request_id or uuid.uuid4().hex,
            "product": clean_name,
            "lot": clean_lot,
            "qty": str(quantity),
            "exp": parsed_date.isoformat(),
        }
        entry_input = LedgerAppendInput(
            household_id=household.id,
            product_id=product.id,
            event_type="receipt",
            delta_qty=quantity,
            unit=unit,
            occurred_at=now_utc,
            idempotency_key=build_idempotency_key(payload),
            lot_code=clean_lot,
            expires_at=expires_at,
            note="ui_stock_form",
        )
        entry = append_ledger_entry(db, entry_input)
        if owns_session:
            db.commit()
        return entry.id
    except Exception:
        if owns_session:
            db.rollback()
        raise
    finally:
        if owns_session:
            db.close()

def remove_stock_entry(
    *,
    product_name: str,
    lot_code: str | None = None,
    quantity: Decimal | None = None,
    reason: str = "consume",
    session: Session | None = None,
) -> int:
    """Append a negative/consumption ledger movement so the item drops from active stock."""
    owns_session = session is None
    db = SessionLocal() if session is None else session
    try:
        clean_name = product_name.strip()
        if not clean_name:
            raise ValueError("Ürün adı boş olamaz.")
        household = db.scalar(select(Household).order_by(Household.id.asc()))
        if household is None:
            raise ValueError("Aktif hane bulunamadı.")
        product = db.scalar(select(Product).where(Product.name == clean_name))
        if product is None:
            raise ValueError(f"Ürün bulunamadı: {clean_name}")

        clean_lot = (lot_code or "").strip() or None
        qty = quantity if quantity is not None else Decimal("1")
        delta = -abs(qty)
        event_type = "spoilage" if reason == "spoilage" else "consume"
        now_utc = datetime.now(UTC)
        payload = {
            "op": "remove_stock",
            "product_id": product.id,
            "lot": clean_lot or "",
            "qty": str(delta),
            "ts": now_utc.isoformat(),
        }
        entry_input = LedgerAppendInput(
            household_id=household.id,
            product_id=product.id,
            event_type=event_type,
            delta_qty=delta,
            unit=product.base_unit or "g",
            occurred_at=now_utc,
            idempotency_key=build_idempotency_key(payload),
            lot_code=clean_lot,
            expires_at=None,
            note="ui_stock_remove",
        )
        entry = append_ledger_entry(db, entry_input)
        if owns_session:
            db.commit()
        return entry.id
    except Exception:
        if owns_session:
            db.rollback()
        raise
    finally:
        if owns_session:
            db.close()
