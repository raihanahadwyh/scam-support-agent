"""Deterministic policy domain: A2 risk score, A8 tiers and matrix, A4 triggers and handover priority.
Pure functions, no I/O. The model never computes any of these."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from .loader import Policy

PRIORITY_ORDER = {"P1": 1, "P2": 2, "P3": 3}


def money(value) -> Decimal:
    return Decimal(str(value or 0)).quantize(Decimal("0.01"))


@dataclass
class RiskInputs:
    lost_rm: Decimal = Decimal("0")             # money already lost in the reported incident
    pending_rm: Decimal = Decimal("0")          # pending outgoing payments the customer wants stopped
    money_already_left: bool = False
    account_age_days: int | None = None
    new_payee: bool | None = None
    device_change_24h: bool | None = None
    impersonation: bool = False
    pressure: bool = False
    repeat_victim: bool | None = None
    mule_indicator: bool | None = None

    @property
    def amount_at_risk(self) -> Decimal:
        return money(self.lost_rm) + money(self.pending_rm)


@dataclass
class RiskResult:
    score: int
    band: str
    amount_at_risk: Decimal
    tier: str
    factors: list[dict] = field(default_factory=list)      # [{"factor", "points", "why"}]
    unknown: list[str] = field(default_factory=list)

    def factor_names(self) -> list[str]:
        return [f["factor"] for f in self.factors if f["points"]]


def amount_tier(amount_rm, policy: Policy) -> str:
    """A8 tiers. Boundaries belong to the higher tier (RM100 is T1, RM1,000 is T2, RM5,000 is T3)."""
    amount = money(amount_rm)
    for tier, spec in policy.data["amount_tiers"].items():
        upper = spec["max_exclusive"]
        if amount >= money(spec["min"]) and (upper is None or amount < money(upper)):
            return tier
    raise ValueError(f"no tier for {amount}")


def amount_points(amount_rm, policy: Policy) -> int:
    amount = money(amount_rm)
    for row in policy.data["risk"]["amount_points"]:
        upper = row["max_exclusive"]
        if amount >= money(row["min"]) and (upper is None or amount < money(upper)):
            return int(row["points"])
    raise ValueError(f"no amount band for {amount}")


def band_for(score: int, policy: Policy) -> str:
    for band, spec in policy.data["risk"]["bands"].items():
        if score >= spec["min"] and (spec["max"] is None or score <= spec["max"]):
            return band
    raise ValueError(f"no band for score {score}")


def calculate_risk(inputs: RiskInputs, policy: Policy) -> RiskResult:
    spec = policy.data["risk"]["factors"]
    ar = inputs.amount_at_risk
    factors = [{"factor": "amount_at_risk", "points": amount_points(ar, policy), "why": f"amount at risk RM{ar}"}]
    unknown: list[str] = []

    def add(name: str, flag: bool | None, why: str) -> None:
        if flag is None:
            unknown.append(name)
            return
        factors.append({"factor": name, "points": int(spec[name]["points"]) if flag else 0, "why": why if flag else f"not {name}"})

    add("money_already_left", inputs.money_already_left, "funds have already been transferred out")
    new_account = None if inputs.account_age_days is None else inputs.account_age_days < int(spec["new_account"]["days"])
    add("new_account", new_account, f"account opened {inputs.account_age_days} days ago")
    add("new_payee", inputs.new_payee, "first transfer to this payee")
    add("device_or_location_change", inputs.device_change_24h, "device or location change in the last 24 hours")
    add("impersonation", inputs.impersonation, "told to act by someone claiming to be a bank, agency or officer")
    add("pressure", inputs.pressure, "urgency or threats described")
    add("repeat_victim", inputs.repeat_victim, "another scam report in the last 90 days")
    add("mule_indicator", inputs.mule_indicator, "receiving account received money from several wallets in a short period")
    score = sum(f["points"] for f in factors)
    return RiskResult(score=score, band=band_for(score, policy), amount_at_risk=ar, tier=amount_tier(ar, policy),
                      factors=factors, unknown=unknown)


def matrix_cell(tier: str, band: str, policy: Policy) -> dict:
    return dict(policy.data["decision_matrix"][tier][band])


def hold_alone_allowed_by_matrix(tier: str, band: str, ar: Decimal, hold_amount: Decimal, policy: Policy) -> bool:
    """Whether the A8 cell lets the agent hold alone (the stage and A3 limits are checked separately)."""
    rule = matrix_cell(tier, band, policy).get("hold")
    if rule == "alone_if_pending":
        return True
    if rule == "alone_if_ar_le_500_else_propose":
        return money(ar) <= Decimal("500")
    if rule == "alone_if_le_500_else_propose":
        return money(hold_amount) <= Decimal("500")
    return False


@dataclass
class TriggerContext:
    band: str | None = None
    amount_at_risk: Decimal = Decimal("0")
    vulnerability: list[str] = field(default_factory=list)
    mentions_authorities: bool = False
    wants_human: bool = False
    disputes_agent: bool = False
    verification_failures: int = 0
    verification_locked: bool = False
    details_conflict: bool = False
    evidence_conflict: list[str] = field(default_factory=list)
    confidence: float | None = None
    attacker_signals: list[str] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)
    human_only_requests: list[str] = field(default_factory=list)


def detect_triggers(ctx: TriggerContext, policy: Policy) -> dict[str, str]:
    """A4 mandatory handover triggers. Returns {trigger_id: plain reason}."""
    triggers: dict[str, str] = {}
    if ctx.band == "high":
        triggers["H-01"] = "risk band is high"
    if money(ctx.amount_at_risk) >= Decimal("5000"):
        triggers["H-02"] = f"amount at risk RM{money(ctx.amount_at_risk)} is RM5,000 or more"
    if ctx.vulnerability:
        triggers["H-03"] = "vulnerability signals: " + ", ".join(sorted(set(ctx.vulnerability)))
    if ctx.mentions_authorities:
        triggers["H-04"] = "customer mentions police, lawyers, media or regulators"
    if ctx.wants_human or ctx.disputes_agent:
        triggers["H-05"] = "customer asks for a human" if ctx.wants_human else "customer disputes the agent"
    max_failures = int(policy.data["verification"]["max_failures"])
    if ctx.verification_failures >= max_failures or ctx.verification_locked or ctx.details_conflict:
        triggers["H-06"] = "verification failed twice" if ctx.verification_failures >= max_failures or ctx.verification_locked else "details conflict"
    if ctx.evidence_conflict:
        triggers["H-07"] = "evidence conflicts: " + "; ".join(ctx.evidence_conflict)
    elif ctx.confidence is not None and ctx.confidence < policy.min_confidence:
        triggers["H-07"] = f"confidence {ctx.confidence:.2f} below the minimum to act"
    if ctx.attacker_signals:
        triggers["H-08"] = "attacker behaviour: " + ", ".join(sorted(set(ctx.attacker_signals)))
    if ctx.failures:
        triggers["H-09"] = "failure: " + ", ".join(sorted(set(ctx.failures)))
    if ctx.human_only_requests:
        triggers["H-10"] = "requested action is Human only or Never: " + ", ".join(sorted(set(ctx.human_only_requests)))
    return triggers


def most_urgent(*priorities: str | None) -> str | None:
    found = [p for p in priorities if p]
    return min(found, key=lambda p: PRIORITY_ORDER[p]) if found else None


def assign_priority(triggers: dict[str, str], tier: str | None, band: str | None, policy: Policy,
                    funds_at_risk_now: bool = False, money_claimed: bool = False) -> str | None:
    """Handover priority. The most urgent of: the A8 matrix cell (when tier and band are known) and the minimum
    priority of each trigger (developer decision, docs/policy/delegated_decisions.md). None means no handover."""
    mins = policy.decisions.get("trigger_min_priority", {})
    matrix_priority = None
    if tier and band:
        cell = matrix_cell(tier, band, policy)
        matrix_priority = cell.get("handover")
    candidates: list[str | None] = []
    if matrix_priority and (triggers or cell.get("mode") != "alone"):
        candidates.append(matrix_priority)
    for trigger in triggers:
        rule = mins.get(trigger, "P3")
        if rule == "matrix":
            candidates.append(matrix_priority or ("P1" if trigger == "H-02" else "P2"))
        else:
            candidates.append(rule)
        if trigger == "H-06" and (funds_at_risk_now or money_claimed):
            candidates.append("P1")            # A10 example 5: money at risk and verification failed
        if trigger in ("H-03", "H-09") and funds_at_risk_now:
            candidates.append("P1")
    if not candidates:
        return None
    return most_urgent(*candidates)
