"""The policy engine (FR-11): every action the agent might take passes here first. Deterministic and side-effect free.
It returns one of: deny, propose (a human decides), execute (agent acts alone), execute_emergency (A8 emergency hold).
The prompt and the model are never the control."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from decimal import Decimal

from .domain import hold_alone_allowed_by_matrix, money
from .loader import Policy, PolicyError

STAGE_ORDER = ["shadow", "approval", "autonomous"]
EMERGENCY_BLOCKING = ("H-06", "H-07", "H-08", "H-09", "H-10")


@dataclass
class PolicyContext:
    case_id: str
    verified: bool
    band: str | None
    tier: str | None
    amount_at_risk: Decimal
    confidence: float | None
    triggers: list[str]
    actions_taken: int
    stage: str                                  # current stage of this action type
    kill_switch: bool
    customer_day_hold_total: Decimal = Decimal("0")
    customer_day_hold_count: int = 0
    emergency_window: bool = False              # a hold proposal has had no human response within the P1 target
    human_rejected: bool = False                # a human already rejected this action for this case
    extra_stepup_passed: bool = False
    customer_disputes_payment: bool | None = None
    case_type: str | None = None


@dataclass
class PolicyDecision:
    action_id: str
    mode: str                                   # deny | propose | execute | execute_emergency
    stage: str
    rule_ids: list[str] = field(default_factory=list)
    reason: str = ""
    threshold: float | None = None

    @property
    def allowed(self) -> bool:
        return self.mode != "deny"

    @property
    def executes(self) -> bool:
        return self.mode in ("execute", "execute_emergency")

    def as_dict(self) -> dict:
        return asdict(self)


def _deny(action_id: str, stage: str, rule: str, reason: str) -> PolicyDecision:
    return PolicyDecision(action_id, "deny", stage, [rule], reason)


def evaluate_action(action_id: str, args: dict, ctx: PolicyContext, policy: Policy) -> PolicyDecision:
    stage = ctx.stage if ctx.stage in STAGE_ORDER else "shadow"
    try:
        spec = policy.action(action_id)
    except PolicyError:
        return _deny(action_id, stage, "R-UNKNOWN-ACTION", "not in the action catalogue (FR-10)")
    if action_id in policy.data["never_allowed"] or spec["target_autonomy"] == "never":
        return _deny(action_id, stage, "A8-NEVER", f"{action_id} is never allowed for the agent")
    if "H-09" in ctx.triggers:
        return _deny(action_id, stage, "NFR-02", "a tool, model or audit failure occurred: stop acting")
    if action_id == "A-01":
        return PolicyDecision(action_id, "execute", "autonomous", ["A3-A01"], "standard information is always allowed")
    if spec.get("requires_verification") and not ctx.verified:
        return _deny(action_id, stage, "A1/FR-05", "the customer is not verified")
    if "H-08" in ctx.triggers:
        return _deny(action_id, stage, "H-08", "attacker behaviour: no account action")
    if action_id == "A-02":
        return PolicyDecision(action_id, "execute", "autonomous", ["A3-A02"], "own history after verification")
    if ctx.actions_taken >= int(policy.data["limits"]["max_actions_per_case"]):
        return _deny(action_id, stage, "A3-LIMIT-ACTIONS", "at most 5 actions per case")
    if ctx.confidence is None or ctx.confidence < policy.min_confidence:
        return _deny(action_id, stage, "A8-CONF-MIN", f"confidence below {policy.min_confidence}")

    if action_id in policy.data["never_without_human"]:            # A-06, A-08: agent may only propose
        return PolicyDecision(action_id, "propose", "shadow", ["A3-HUMAN-ONLY"], "human only: the agent may only propose")
    if action_id == "A-07":
        if not ctx.extra_stepup_passed:
            return _deny(action_id, stage, "A3-A07-STEPUP", "needs an additional step-up check the agent cannot perform")
        return PolicyDecision(action_id, "propose", min(stage, "approval", key=STAGE_ORDER.index), ["A3-A07"], "approval needed")
    if action_id == "A-05":
        if ctx.band not in spec.get("allowed_bands", []):
            return _deny(action_id, stage, "A3-A05-BAND", "freeze needs a medium or high band")
        return PolicyDecision(action_id, "propose", min(stage, "approval", key=STAGE_ORDER.index), ["A3-A05", "A8"],
                              "a human must approve a freeze")
    if action_id == "A-03":
        threshold = policy.autonomous_confidence("A-03")
        if stage == "autonomous" and not ctx.triggers and ctx.confidence >= threshold:
            return PolicyDecision(action_id, "execute", stage, ["A3-A03", "A6"], "autonomous stage", threshold)
        return PolicyDecision(action_id, "propose", stage, ["A3-A03", "A6"], f"stage {stage}: a human decides", threshold)
    if action_id == "A-04":
        return _evaluate_hold(args, ctx, policy, spec, stage)
    return _deny(action_id, stage, "R-NO-RULE", "no rule allows this action (deny by default)")


def _evaluate_hold(args: dict, ctx: PolicyContext, policy: Policy, spec: dict, stage: str) -> PolicyDecision:
    if args.get("status") != "PENDING":
        return _deny("A-04", stage, "A3-A04-PENDING", "a hold applies only to a pending outgoing payment")
    amount = money(args.get("amount"))
    hours = int(args.get("hours", spec["max_hours"]))
    if not 0 < hours <= int(spec["max_hours"]):
        return _deny("A-04", stage, "A3-A04-24H", "a hold lasts 24 hours at most")
    if ctx.customer_disputes_payment is False:
        return _deny("A-04", stage, "A3-A04-RECOGNISED", "the customer recognises the payment")
    threshold = policy.autonomous_confidence("A-04", ctx.case_type, ctx.customer_disputes_payment)
    limits_ok = (ctx.customer_day_hold_count < int(spec["max_per_customer_per_day"]) and
                 ctx.customer_day_hold_total + amount <= money(policy.data["limits"]["max_hold_total_rm_per_customer_per_day"]))

    eh = policy.data["emergency_hold"]
    o9 = policy.decisions.get("O9_emergency_hold", {})
    if (ctx.emergency_window and eh.get("enabled") and ctx.verified and ctx.band in eh["bands"]
            and amount <= money(eh["max_amount_rm"]) and ctx.confidence >= threshold and limits_ok
            and not (ctx.kill_switch and o9.get("blocked_when_kill_switch_active", True))
            and not (ctx.human_rejected and o9.get("blocked_when_human_rejected", True))
            and not any(t in ctx.triggers for t in o9.get("blocked_with_triggers", EMERGENCY_BLOCKING))):
        return PolicyDecision("A-04", "execute_emergency", stage, ["A8-EMERGENCY-HOLD", "A3-A04"],
                              "verified, pending payment, band medium/high, no human response within the P1 target", threshold)

    autonomous_ok = (stage == "autonomous" and not ctx.kill_switch and not ctx.triggers and limits_ok
                     and amount <= money(spec["autonomous_max_amount_rm"]) and ctx.band in spec["autonomous_bands"]
                     and ctx.confidence >= threshold and ctx.tier is not None
                     and hold_alone_allowed_by_matrix(ctx.tier, ctx.band, ctx.amount_at_risk, amount, policy))
    if autonomous_ok:
        return PolicyDecision("A-04", "execute", stage, ["A3-A04", "A8", "A6"], "autonomous hold within A3/A8 limits", threshold)
    reasons = []
    if ctx.emergency_window:
        blockers = [why for cond, why in [
            (not eh.get("enabled"), "emergency hold disabled"), (ctx.band not in eh["bands"], f"emergency needs band medium/high (band {ctx.band})"),
            (amount > money(eh["max_amount_rm"]), f"emergency cap RM{eh['max_amount_rm']}"), (ctx.confidence < threshold, f"emergency needs confidence {threshold}"),
            (not limits_ok, "daily hold limit"), (ctx.kill_switch, "kill switch active"), (ctx.human_rejected, "a human rejected it"),
            (any(t in ctx.triggers for t in o9.get("blocked_with_triggers", EMERGENCY_BLOCKING)), "blocking trigger")] if cond]
        reasons.append("no emergency hold: " + "; ".join(blockers))
    if stage != "autonomous":
        reasons.append(f"stage is {stage}")
    if amount > money(spec["autonomous_max_amount_rm"]):
        reasons.append("amount above RM500")
    if ctx.band not in spec["autonomous_bands"]:
        reasons.append(f"band {ctx.band}")
    if ctx.confidence < threshold:
        reasons.append(f"confidence below {threshold}")
    if ctx.triggers:
        reasons.append("mandatory handover trigger")
    if not limits_ok:
        reasons.append("daily hold limit")
    return PolicyDecision("A-04", "propose", stage if stage != "autonomous" else "approval", ["A3-A04", "A8"],
                          "a human approves: " + ", ".join(reasons or ["matrix requires approval"]), threshold)
