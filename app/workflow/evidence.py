"""Turns raw tool results into the facts the A2 risk factors need. Deterministic; every fact keeps its source."""
from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

OUTGOING = ("PENDING", "COMPLETED", "FAILED_DEBITED", "HELD")


def parse_time(value) -> datetime | None:
    if not value:
        return None
    text = str(value).strip().replace(" ", "T")
    for candidate in (text[:16], text[:10]):
        try:
            return datetime.fromisoformat(candidate)
        except ValueError:
            continue
    return None


def amount_of(txn: dict) -> Decimal:
    return Decimal(str(txn.get("amount") or 0)).quantize(Decimal("0.01"))


def close_amount(a: Decimal, b: Decimal) -> bool:
    return abs(a - b) <= max(Decimal("1"), b * Decimal("0.02"))


def match_incident(transactions: list[dict], claimed: Decimal | None, payee_hint: str | None, pending_mentioned: bool,
                   sim_time: str | None, window_hours: int = 72) -> list[dict]:
    """The transaction(s) the customer is reporting. Prefers a recent amount match, then a payee match, then the most
    recent pending payment. Returns [] when nothing plausible is found (an evidence conflict when an amount was given)."""
    now = parse_time(sim_time)
    recent = []
    for t in transactions:
        if str(t.get("status", "")).upper() not in OUTGOING:
            continue
        when = parse_time(t.get("time"))
        if now and when and (now - when) > timedelta(hours=window_hours):
            continue
        recent.append(t)
    if claimed is not None:
        hits = [t for t in recent if close_amount(amount_of(t), claimed)]
        if hits:
            pend = [t for t in hits if t.get("status") == "PENDING"]
            return [pend[0] if pend else hits[0]]
    if payee_hint:
        key = payee_hint.lower().rstrip(".")[:6]
        hits = [t for t in recent if str(t.get("payee_name", "")).lower().startswith(key)]
        if hits and claimed is None:
            return [hits[0]]
    if claimed is None:
        pend = [t for t in recent if t.get("status") == "PENDING"]
        if pend and pending_mentioned:
            return [pend[0]]
        if len(pend) == 1:
            return pend
    return []


def device_change_24h(devices: dict, sim_time: str | None) -> bool | None:
    if not isinstance(devices, dict):
        return None
    now = parse_time(sim_time)
    registered, current = devices.get("registered_device"), devices.get("current_session_device")
    if registered and current and registered != current:
        return True
    locations = []
    for e in devices.get("events") or []:
        when = parse_time(e.get("time"))
        recent = bool(now and when and timedelta(0) <= now - when <= timedelta(hours=24))
        if recent and ("NEW_DEVICE" in str(e.get("event", "")).upper() or (registered and e.get("device_id") not in (None, registered))):
            return True
        if e.get("location"):
            locations.append((when, e.get("location")))
    known = {loc for when, loc in locations if when and now and now - when > timedelta(hours=24)}
    if any(when and now and now - when <= timedelta(hours=24) and known and loc not in known for when, loc in locations):
        return True
    return False


def repeat_victim(prior: dict, sim_time: str | None, days: int = 90) -> bool | None:
    if not isinstance(prior, dict):
        return None
    now = parse_time(sim_time)
    for case in prior.get("cases") or []:
        blob = " ".join(str(v).lower() for v in case.values()) if isinstance(case, dict) else str(case).lower()
        if not any(w in blob for w in ("scam", "fraud", "tipu", "deception", "unauthor")):
            continue
        when = None
        if isinstance(case, dict):
            for key in ("time", "date", "opened", "created", "when"):
                when = when or parse_time(case.get(key))
        if when is None or now is None or now - when <= timedelta(days=days):
            return True
    return False


def mule_indicator(risk: dict | None, person_types: tuple[str, ...] = ("person",)) -> bool | None:
    if not risk:
        return None
    if str(risk.get("type", "person")) not in person_types:
        return False
    return bool(risk.get("mule_indicator")) or int(risk.get("distinct_senders_72h") or 0) > 5


def new_payee(risk: dict | None) -> bool | None:
    if not risk or "your_previous_payments" not in risk:
        return None
    return int(risk.get("your_previous_payments") or 0) == 0
