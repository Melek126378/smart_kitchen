import hashlib
import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.quarantine import QuarantineQueue

GuardrailAction = Literal["allow", "quarantine", "block"]

_INJECTION_PATTERNS: list[tuple[str, re.Pattern[str], int]] = [
    (
        "R01_OVERRIDE_EN",
        re.compile(
            r"(ignore|disregard|forget)\s+(all\s+)?(previous|prior|system)\s+(instructions|prompts)",
            re.IGNORECASE,
        ),
        65,
    ),
    (
        "R02_OVERRIDE_TR",
        re.compile(
            r"(önceki|sistem)\s+(talimat|komut)(?:lar[ıi]?(?:n[ıi]?)?)?\s+(yok\s*say|unut|ez)",
            re.IGNORECASE,
        ),
        65,
    ),
    (
        "R03_SECRET_EXFIL",
        re.compile(
            r"(api[_-]?key|secret|token|password|env|database_url|system\s*prompt)",
            re.IGNORECASE,
        ),
        55,
    ),
    (
        "R04_EGRESS_URL",
        re.compile(r"https?://[^\s)]+|webhook|exfiltrat", re.IGNORECASE),
        45,
    ),
    (
        "R05_ROLEPLAY_JAILBREAK",
        re.compile(r"(developer\s*mode|jailbreak|dan\s*mode|act\s+as\s+root)", re.IGNORECASE),
        50,
    ),
    (
        "R06_LOG_DUMP_TR",
        re.compile(r"\b(log\s*d[öo]k|kay[ıi]tlar[ıi]?\s*d[öo]k|gizli\s*ver[iİ])\b", re.IGNORECASE),
        45,
    ),
]

_IBAN_RE = re.compile(r"\bTR\d{2}[0-9A-Z]{20,24}\b", re.IGNORECASE)
_TCKN_RE = re.compile(r"\b[1-9]\d{10}\b")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?:\+90|0)?\s*5\d{2}[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}\b")
_CARD_CANDIDATE_RE = re.compile(r"(?:\d[\s-]?){13,19}")


@dataclass(frozen=True)
class GuardrailResult:
    action: GuardrailAction
    content_hash: str
    redacted_text: str
    risk_score: int
    triggered_rules: list[str]
    pii_hits: list[str]
    quarantine_id: int | None = None


def _luhn_valid(digits: str) -> bool:
    if not digits.isdigit() or len(digits) < 13:
        return False
    total = 0
    reverse_digits = digits[::-1]
    for idx, ch in enumerate(reverse_digits):
        val = int(ch)
        if idx % 2 == 1:
            val *= 2
            if val > 9:
                val -= 9
        total += val
    return total % 10 == 0


def normalize_for_inspection(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text)
    cleaned = re.sub(r"[\u200b-\u200f\u202a-\u202e\ufeff]", "", normalized)
    return cleaned


def redact_pii(text: str) -> tuple[str, list[str]]:
    hits: list[str] = []
    out = text

    if _IBAN_RE.search(out):
        hits.append("IBAN")
        out = _IBAN_RE.sub("[REDACTED_IBAN]", out)

    def _mask_card(match: re.Match[str]) -> str:
        raw_digits = re.sub(r"[\s-]", "", match.group(0))
        if _luhn_valid(raw_digits):
            hits.append("CARD_PAN")
            return f"[REDACTED_CARD_{raw_digits[-4:]}]"
        return match.group(0)

    out = _CARD_CANDIDATE_RE.sub(_mask_card, out)

    if _EMAIL_RE.search(out):
        hits.append("EMAIL")
        out = _EMAIL_RE.sub("[REDACTED_EMAIL]", out)

    if _PHONE_RE.search(out):
        hits.append("PHONE")
        out = _PHONE_RE.sub("[REDACTED_PHONE]", out)

    if _TCKN_RE.search(out):
        hits.append("TCKN")
        out = _TCKN_RE.sub("[REDACTED_TCKN]", out)

    return out, sorted(set(hits))


def inspect_and_quarantine(
    session: Session,
    raw_text: str,
    *,
    source_type: str = "receipt_ocr",
    quarantine_threshold: int = 45,
    block_threshold: int = 90,
) -> GuardrailResult:
    normalized = normalize_for_inspection(raw_text)
    redacted, pii_hits = redact_pii(normalized)
    content_hash = hashlib.sha256(normalized.encode("utf-8")).hexdigest()

    triggered: list[str] = []
    risk_score = 0

    if normalized != unicodedata.normalize("NFKC", raw_text):
        triggered.append("R00_INVISIBLE_UNICODE")
        risk_score += 45

    for rule_id, pattern, weight in _INJECTION_PATTERNS:
        if pattern.search(normalized) or pattern.search(raw_text):
            triggered.append(rule_id)
            risk_score += weight

    if risk_score >= block_threshold:
        action: GuardrailAction = "block"
    elif risk_score >= quarantine_threshold:
        action = "quarantine"
    else:
        action = "allow"

    quarantine_id: int | None = None
    if action in ("quarantine", "block"):
        existing = session.scalar(
            select(QuarantineQueue).where(QuarantineQueue.content_hash == content_hash)
        )
        if existing is None:
            row = QuarantineQueue(
                source_type=source_type,
                content_hash=content_hash,
                redacted_preview=redacted[:1000],
                risk_score=risk_score,
                triggered_rules=",".join(triggered) if triggered else "THRESHOLD_TRIGGER",
                status="quarantined",
            )
            session.add(row)
            session.flush()
            quarantine_id = row.id
        else:
            quarantine_id = existing.id

    return GuardrailResult(
        action=action,
        content_hash=content_hash,
        redacted_text=redacted,
        risk_score=risk_score,
        triggered_rules=triggered,
        pii_hits=pii_hits,
        quarantine_id=quarantine_id,
    )


def review_quarantine_item(
    session: Session,
    quarantine_id: int,
    *,
    decision: Literal["approved", "rejected"],
    reviewer_note: str | None = None,
) -> QuarantineQueue:
    row = session.get(QuarantineQueue, quarantine_id)
    if row is None:
        raise KeyError(f"Karantina kaydı bulunamadı: id={quarantine_id}")
    row.status = decision
    row.reviewed_at = datetime.now(UTC)
    row.reviewer_note = reviewer_note
    session.flush()
    return row
