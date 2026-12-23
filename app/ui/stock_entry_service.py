import hashlib
import re
import uuid
from datetime import UTC, datetime, time
from decimal import Decimal
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.unit_converter import UnitConversionError, convert_quantity
from app.db.models import CurrentStockProjection, Household, Product, StockLedger
from app.db.session import SessionLocal
from app.ledger.service import (
    LedgerAppendInput,
    append_ledger_entry,
    build_idempotency_key,
)


def format_quantity(value: Decimal) -> str:
    """1.000 -> 1, 0.500 -> 0,5"""
    text = f"{value:f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text.replace(".", ",")


def _current_stock(
    db: Session, household_id: int, product_id: int, lot_code: str
) -> tuple[Decimal, str]:
    row = db.execute(
        select(CurrentStockProjection.quantity, CurrentStockProjection.unit).where(
            CurrentStockProjection.household_id == household_id,
            CurrentStockProjection.product_id == product_id,
            CurrentStockProjection.lot_code == lot_code,
        )
    ).first()
    if row is None:
        return Decimal("0"), ""
    return Decimal(str(row[0])), str(row[1])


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
            product = Product(sku=sku_code, name=clean_name, base_unit=unit)
        db.add(product)
        db.flush()

        # Aynı partide birimler karışmasın: 1 kg, g ile tutulan partiye 1000 g olarak eklenir.
        in_stock, stock_unit = _current_stock(db, household.id, product.id, clean_lot)
        if in_stock > Decimal("0") and stock_unit != unit:
            try:
                quantity = convert_quantity(quantity, unit, stock_unit)
            except UnitConversionError as exc:
                raise ValueError(
                    f"Bu parti '{stock_unit}' ile kayıtlı, '{unit}' eklenemez. "
                    "Aynı birimi seçin veya farklı parti kodu girin."
                ) from exc
            unit = stock_unit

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
    reason: Literal["consume", "spoilage"] = "consume",
    session: Session | None = None,
) -> int:
    """Stoktan düşer: kayıt silmez, deftere eksi hareket ekler. Stoktan fazlası düşülemez."""
    owns_session = session is None
    db = SessionLocal() if session is None else session
    try:
        clean_name = product_name.strip()
        if not clean_name:
            raise ValueError("Ürün adı boş olamaz.")
        qty = (quantity if quantity is not None else Decimal("1")).quantize(Decimal("0.001"))
        if qty <= Decimal("0"):
            raise ValueError("Miktar 0'dan büyük olmalıdır.")

        household = db.scalar(select(Household).order_by(Household.id.asc()).limit(1))
        if household is None:
            raise ValueError("Aktif hane bulunamadı.")
        product = db.scalar(select(Product).where(Product.name == clean_name))
        if product is None:
            raise ValueError(f"Ürün bulunamadı: {clean_name}")

        clean_lot = (lot_code or "").strip()
        available, unit = _current_stock(db, household.id, product.id, clean_lot)
        if qty > available:
            raise ValueError(
                f"Stokta {format_quantity(available)} {unit} var, "
                f"{format_quantity(qty)} {unit} düşülemez."
            )

        now_utc = datetime.now(UTC)
        payload: dict[str, object] = {
            "op": "remove_stock",
            "request_id": uuid.uuid4().hex,
            "product_id": product.id,
            "lot": clean_lot,
            "qty": str(qty),
        }
        entry = append_ledger_entry(
            db,
            LedgerAppendInput(
                household_id=household.id,
                product_id=product.id,
                event_type=reason,
                delta_qty=-qty,
                unit=unit,
                occurred_at=now_utc,
                idempotency_key=build_idempotency_key(payload),
                lot_code=clean_lot or None,
                note="ui_stock_remove",
            ),
        )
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


def undo_stock_removal(ledger_id: int, *, session: Session | None = None) -> int:
    """Tüketim veya bozulma kaydını ters hareketle geri alır; iki kez çağrılsa da bir kez işler."""
    db = SessionLocal() if session is None else session
    try:
        removed = db.get(StockLedger, ledger_id)
        if removed is None or removed.event_type not in ("consume", "spoilage"):
            raise ValueError("Geri alınacak işlem bulunamadı.")
        last_expiry = db.scalar(
            select(StockLedger.expires_at)
            .where(
                StockLedger.household_id == removed.household_id,
                StockLedger.product_id == removed.product_id,
                StockLedger.lot_code == removed.lot_code,
                StockLedger.expires_at.is_not(None),
                StockLedger.id < removed.id,
            )
            .order_by(StockLedger.id.desc())
            .limit(1)
        )
        entry = append_ledger_entry(
            db,
            LedgerAppendInput(
                household_id=removed.household_id,
                product_id=removed.product_id,
                event_type="adjustment",
                delta_qty=-Decimal(str(removed.delta_qty)),
                unit=removed.unit,
                occurred_at=datetime.now(UTC),
                idempotency_key=f"undo-{removed.id}",
                lot_code=removed.lot_code,
                expires_at=last_expiry,
                note=f"undo:{removed.id}",
            ),
        )
        if session is None:
            db.commit()
        return entry.id
    except Exception:
        if session is None:
            db.rollback()
        raise
    finally:
        if session is None:
            db.close()


def correct_stock_entry(
    *,
    product_name: str,
    lot_code: str,
    quantity: Decimal,
    expires_on_iso: str,
    session: Session | None = None,
) -> int:
    """Yanlış girilen miktarı ve SKT'yi düzeltir: partiyi sıfırlar, doğru değerle yeniden açar."""
    qty = quantity.quantize(Decimal("0.001"))
    if qty <= Decimal("0"):
        raise ValueError("Miktar 0'dan büyük olmalıdır.")
    expires_at = datetime.combine(
        datetime.fromisoformat(expires_on_iso).date(), time(23, 59), tzinfo=UTC
    )
    db = SessionLocal() if session is None else session
    try:
        household = db.scalar(select(Household).order_by(Household.id.asc()).limit(1))
        product = db.scalar(select(Product).where(Product.name == product_name.strip()))
        if household is None or product is None:
            raise ValueError(f"Ürün bulunamadı: {product_name}")
        clean_lot = lot_code.strip()
        available, unit = _current_stock(db, household.id, product.id, clean_lot)
        if available <= Decimal("0"):
            raise ValueError("Bu parti dolapta yok.")
        request = uuid.uuid4().hex
        entry_id = 0
        for step, delta, expiry in (("close", -available, None), ("open", qty, expires_at)):
            entry_id = append_ledger_entry(
                db,
                LedgerAppendInput(
                    household_id=household.id,
                    product_id=product.id,
                    event_type="adjustment",
                    delta_qty=delta,
                    unit=unit,
                    occurred_at=datetime.now(UTC),
                    idempotency_key=f"correct-{request}-{step}",
                    lot_code=clean_lot or None,
                    expires_at=expiry,
                    note="ui_correction",
                ),
            ).id
        if session is None:
            db.commit()
        return entry_id
    except Exception:
        if session is None:
            db.rollback()
        raise
    finally:
        if session is None:
            db.close()
