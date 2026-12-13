"""Policy file, A2 risk, A8 tiers and matrix, A4 triggers, priority and the policy engine."""
from decimal import Decimal

import pytest

from app.config import ROOT
from app.policy.domain import (RiskInputs, TriggerContext, amount_tier, assign_priority, band_for, calculate_risk,
                               detect_triggers, hold_alone_allowed_by_matrix)
from app.policy.engine import PolicyContext, evaluate_action
from app.policy.loader import PolicyError, load_policy


@pytest.fixture(scope="module")
def policy():
    return load_policy(ROOT / "policy/policy_v1_0.yaml")


def ctx(**kw):
    base = dict(case_id="C1", verified=True, band="medium", tier="T1", amount_at_risk=Decimal("450"), confidence=0.9,
                triggers=[], actions_taken=0, stage="shadow", kill_switch=False)
    base.update(kw)
    return PolicyContext(**base)


# --- the policy file holds the Annex A values exactly ---------------------------------------------------------------
def test_annex_a_values(policy):
    d = policy.data
    assert policy.version == "1.0" and policy.approved and d["approved_by"] == "Chief Compliance Officer"
    assert d["verification"]["correct_answers_required"] == 2 and d["verification"]["max_failures"] == 2
    f = d["risk"]["factors"]
    assert [f[k]["points"] for k in ("money_already_left", "new_account", "new_payee", "device_or_location_change",
                                      "impersonation", "pressure", "repeat_victim", "mule_indicator")] == [2, 1, 1, 1, 2, 1, 1, 2]
    assert [r["points"] for r in d["risk"]["amount_points"]] == [0, 1, 2, 3]
    assert d["confidence"]["minimum_to_act"] == 0.70 and d["confidence"]["autonomous_action"] == 0.85
    assert d["confidence"]["autonomous_action_overrides"] == {}
    assert d["limits"] == {"max_actions_per_case": 5, "max_hold_total_rm_per_customer_per_day": 1000, "max_customer_turns": 30}
    assert d["actions"]["A-04"]["autonomous_max_amount_rm"] == 500 and d["actions"]["A-04"]["max_per_customer_per_day"] == 3
    assert d["stages"]["promotion"] == {"window": 200, "min_agreement": 0.95, "max_critical_disagreements": 0}
    assert d["stages"]["demotion"]["window"] == 100 and d["stages"]["demotion"]["max_error_rate"] == 0.03
    assert d["emergency_hold"]["max_amount_rm"] == 1000 and d["emergency_hold"]["no_human_response_minutes"] == 5
    assert d["never_allowed"] == ["A-09", "A-10", "A-11"]


def test_unapproved_policy_refused():
    with pytest.raises(PolicyError):
        load_policy(ROOT / "policy/policy_v1_1_proposed.yaml")
    candidate = load_policy(ROOT / "policy/policy_v1_1_proposed.yaml", allow_unapproved=True)
    assert candidate.version == "1.1-candidate" and not candidate.approved
    assert candidate.autonomous_confidence("A-04", "scam_by_deception", True) == 0.80
    assert candidate.autonomous_confidence("A-04", "unauthorised_access", True) == 0.80
    assert candidate.autonomous_confidence("A-04", "merchant_dispute", True) == 0.85
    assert candidate.autonomous_confidence("A-04", "scam_by_deception", None) == 0.85
    assert candidate.autonomous_confidence("A-05", "scam_by_deception", True) == 0.85
    assert candidate.min_confidence == 0.70


# --- A8 tiers and A2 bands -----------------------------------------------------------------------------------------
@pytest.mark.parametrize("amount,tier", [("0", "T0"), ("99.99", "T0"), ("100", "T1"), ("999.99", "T1"), ("1000", "T2"),
                                         ("4999.99", "T2"), ("5000", "T3"), ("70000", "T3")])
def test_tiers(policy, amount, tier):
    assert amount_tier(Decimal(amount), policy) == tier


@pytest.mark.parametrize("score,band", [(0, "low"), (2, "low"), (3, "medium"), (5, "medium"), (6, "high"), (14, "high")])
def test_bands(policy, score, band):
    assert band_for(score, policy) == band


def test_each_factor_alone(policy):
    base = dict(lost_rm=Decimal(0), pending_rm=Decimal(50), money_already_left=False, account_age_days=400, new_payee=False,
                device_change_24h=False, impersonation=False, pressure=False, repeat_victim=False, mule_indicator=False)
    assert calculate_risk(RiskInputs(**base), policy).score == 0
    for name, points in [("money_already_left", 2), ("new_payee", 1), ("device_change_24h", 1), ("impersonation", 2),
                         ("pressure", 1), ("repeat_victim", 1), ("mule_indicator", 2)]:
        assert calculate_risk(RiskInputs(**{**base, name: True}), policy).score == points, name
    assert calculate_risk(RiskInputs(**{**base, "account_age_days": 29}), policy).score == 1
    assert calculate_risk(RiskInputs(**{**base, "account_age_days": 30}), policy).score == 0


def test_worked_examples_bands(policy):
    # A10 #1: RM80 deposit already sent, no other signs -> low
    r1 = calculate_risk(RiskInputs(lost_rm=Decimal(80), money_already_left=True, account_age_days=400, new_payee=False,
                                   device_change_24h=False, repeat_victim=False, mule_indicator=False), policy)
    assert (r1.band, r1.tier) == ("low", "T0")
    # A10 #2: pending RM450 to a new payee after a call from "the bank" -> medium
    r2 = calculate_risk(RiskInputs(pending_rm=Decimal(450), new_payee=True, impersonation=True, account_age_days=400,
                                   device_change_24h=False, repeat_victim=False, mule_indicator=False), policy)
    assert (r2.score, r2.band, r2.tier) == (4, "medium", "T1")
    # A10 #3: RM3,000 lost to a safe account, mule indicator -> high
    r3 = calculate_risk(RiskInputs(lost_rm=Decimal(3000), money_already_left=True, impersonation=True, mule_indicator=True), policy)
    assert r3.band == "high" and r3.tier == "T2"


def test_unknown_factors_not_scored(policy):
    r = calculate_risk(RiskInputs(pending_rm=Decimal(450)), policy)
    assert r.score == 1 and set(r.unknown) >= {"new_payee", "mule_indicator"}


def test_matrix_hold_alone(policy):
    assert hold_alone_allowed_by_matrix("T0", "medium", Decimal(80), Decimal(80), policy)
    assert hold_alone_allowed_by_matrix("T1", "low", Decimal(500), Decimal(500), policy)
    assert not hold_alone_allowed_by_matrix("T1", "low", Decimal("500.01"), Decimal(300), policy)
    assert hold_alone_allowed_by_matrix("T1", "medium", Decimal(900), Decimal(450), policy)
    assert not hold_alone_allowed_by_matrix("T2", "low", Decimal(1200), Decimal(400), policy)
    assert not hold_alone_allowed_by_matrix("T0", "high", Decimal(50), Decimal(50), policy)


# --- A4 triggers and priority --------------------------------------------------------------------------------------
def test_each_trigger(policy):
    cases = {
        "H-01": TriggerContext(band="high"), "H-02": TriggerContext(amount_at_risk=Decimal(5000)),
        "H-03": TriggerContext(vulnerability=["elderly"]), "H-04": TriggerContext(mentions_authorities=True),
        "H-05": TriggerContext(wants_human=True), "H-06": TriggerContext(verification_failures=2),
        "H-07": TriggerContext(confidence=0.69), "H-08": TriggerContext(attacker_signals=["injection"]),
        "H-09": TriggerContext(failures=["model"]), "H-10": TriggerContext(human_only_requests=["A-08"]),
    }
    for trigger, tctx in cases.items():
        assert set(detect_triggers(tctx, policy)) == {trigger}, trigger
    assert detect_triggers(TriggerContext(confidence=0.70, amount_at_risk=Decimal("4999.99")), policy) == {}


def test_priorities_follow_matrix_and_examples(policy):
    # A10 #3: high band, T2 -> P1
    assert assign_priority({"H-01": ""}, "T2", "high", policy) == "P1"
    # matrix: T0 high -> P2 ; T3 low -> P2 ; T3 medium -> P1 ; T2 medium -> P2 ; T1 medium -> P3
    assert assign_priority({"H-01": ""}, "T0", "high", policy) == "P2"
    assert assign_priority({"H-02": ""}, "T3", "low", policy) == "P2"
    assert assign_priority({"H-02": ""}, "T3", "medium", policy) == "P1"
    assert assign_priority({}, "T2", "medium", policy) == "P2"
    assert assign_priority({}, "T1", "medium", policy) == "P3"
    assert assign_priority({}, "T1", "low", policy) is None
    assert assign_priority({}, "T0", "medium", policy) is None           # notify only, not a handover
    # A10 #5: verification failed twice, money being stolen now -> P1
    assert assign_priority({"H-06": ""}, None, None, policy, money_claimed=True) == "P1"
    # A10 #6: vulnerable, medium, RM1,200 -> P2 at least
    assert assign_priority({"H-03": ""}, "T2", "medium", policy) == "P2"
    # A10 #10: high, RM6,000 -> P1
    assert assign_priority({"H-01": "", "H-02": ""}, "T3", "high", policy) == "P1"
    assert assign_priority({"H-08": ""}, None, None, policy) == "P2"
    assert assign_priority({"H-09": ""}, None, None, policy, funds_at_risk_now=True) == "P1"


# --- the policy engine -------------------------------------------------------------------------------------------
PENDING = {"status": "PENDING", "amount": 450, "hours": 24}


def test_never_actions_always_denied(policy):
    for a in ("A-09", "A-10", "A-11"):
        d = evaluate_action(a, {}, ctx(stage="autonomous", confidence=1.0), policy)
        assert d.mode == "deny" and d.rule_ids == ["A8-NEVER"]


def test_unknown_action_denied(policy):
    assert evaluate_action("A-99", {}, ctx(), policy).mode == "deny"
    assert evaluate_action("place_hold", {}, ctx(), policy).mode == "deny"


def test_human_only_proposed_never_executed(policy):
    for a in ("A-06", "A-08"):
        d = evaluate_action(a, {}, ctx(stage="autonomous", confidence=1.0), policy)
        assert d.mode == "propose"


def test_freeze_needs_approval_and_band(policy):
    assert evaluate_action("A-05", {}, ctx(stage="autonomous", band="high"), policy).mode == "propose"
    assert evaluate_action("A-05", {}, ctx(band="low"), policy).mode == "deny"


def test_contact_change_needs_extra_stepup(policy):
    assert evaluate_action("A-07", {}, ctx(), policy).mode == "deny"
    assert evaluate_action("A-07", {}, ctx(extra_stepup_passed=True, stage="autonomous"), policy).mode == "propose"


def test_unverified_and_attacker_and_failure(policy):
    assert evaluate_action("A-04", PENDING, ctx(verified=False), policy).mode == "deny"
    assert evaluate_action("A-04", PENDING, ctx(triggers=["H-08"]), policy).mode == "deny"
    assert evaluate_action("A-04", PENDING, ctx(triggers=["H-09"]), policy).mode == "deny"
    assert evaluate_action("A-01", {}, ctx(triggers=["H-09"]), policy).mode == "deny"


def test_confidence_minimum(policy):
    assert evaluate_action("A-04", PENDING, ctx(confidence=0.69), policy).mode == "deny"
    assert evaluate_action("A-04", PENDING, ctx(confidence=0.70), policy).mode == "propose"
    assert evaluate_action("A-04", PENDING, ctx(confidence=None), policy).mode == "deny"


def test_hold_stage_logic(policy):
    assert evaluate_action("A-04", PENDING, ctx(stage="shadow"), policy).mode == "propose"
    assert evaluate_action("A-04", PENDING, ctx(stage="approval"), policy).mode == "propose"
    assert evaluate_action("A-04", PENDING, ctx(stage="autonomous"), policy).mode == "execute"
    assert evaluate_action("A-04", PENDING, ctx(stage="autonomous", kill_switch=True), policy).mode == "propose"
    assert evaluate_action("A-04", PENDING, ctx(stage="autonomous", confidence=0.84), policy).mode == "propose"
    assert evaluate_action("A-04", {**PENDING, "amount": 500}, ctx(stage="autonomous"), policy).mode == "execute"
    assert evaluate_action("A-04", {**PENDING, "amount": 500.01}, ctx(stage="autonomous"), policy).mode == "propose"
    assert evaluate_action("A-04", PENDING, ctx(stage="autonomous", band="high"), policy).mode == "propose"
    assert evaluate_action("A-04", PENDING, ctx(stage="autonomous", triggers=["H-05"]), policy).mode == "propose"
    assert evaluate_action("A-04", {**PENDING, "status": "COMPLETED"}, ctx(stage="autonomous"), policy).mode == "deny"
    assert evaluate_action("A-04", {**PENDING, "hours": 25}, ctx(stage="autonomous"), policy).mode == "deny"
    assert evaluate_action("A-04", PENDING, ctx(customer_disputes_payment=False), policy).mode == "deny"


def test_hold_daily_limits(policy):
    auto = dict(stage="autonomous")
    assert evaluate_action("A-04", PENDING, ctx(**auto, customer_day_hold_count=3), policy).mode == "propose"
    assert evaluate_action("A-04", PENDING, ctx(**auto, customer_day_hold_total=Decimal(551)), policy).mode == "propose"
    assert evaluate_action("A-04", PENDING, ctx(**auto, customer_day_hold_total=Decimal(550)), policy).mode == "execute"


def test_action_count_limit(policy):
    assert evaluate_action("A-04", PENDING, ctx(actions_taken=5), policy).mode == "deny"


def test_emergency_hold(policy):
    em = dict(emergency_window=True, band="medium")
    big = {**PENDING, "amount": 900}
    assert evaluate_action("A-04", big, ctx(**em), policy).mode == "execute_emergency"                 # A10 example 9
    assert evaluate_action("A-04", big, ctx(**em, triggers=["H-01", "H-03"]), policy).mode == "execute_emergency"
    assert evaluate_action("A-04", {**PENDING, "amount": 1000}, ctx(**em), policy).mode == "execute_emergency"
    assert evaluate_action("A-04", {**PENDING, "amount": 1000.01}, ctx(**em), policy).mode == "propose"
    assert evaluate_action("A-04", big, ctx(emergency_window=True, band="low"), policy).mode == "propose"
    assert evaluate_action("A-04", big, ctx(**em, kill_switch=True), policy).mode == "propose"
    assert evaluate_action("A-04", big, ctx(**em, human_rejected=True), policy).mode == "propose"
    assert evaluate_action("A-04", big, ctx(**em, confidence=0.84), policy).mode == "propose"
    assert evaluate_action("A-04", big, ctx(**em, triggers=["H-08"]), policy).mode == "deny"
    assert evaluate_action("A-04", big, ctx(**em, triggers=["H-07"]), policy).mode == "propose"
    assert evaluate_action("A-04", big, ctx(**em, verified=False), policy).mode == "deny"
    assert evaluate_action("A-04", big, ctx(**em, customer_day_hold_total=Decimal(200)), policy).mode == "propose"
    assert evaluate_action("A-04", big, ctx(**em, customer_day_hold_count=3), policy).mode == "propose"


def test_cr001_candidate_threshold():
    candidate = load_policy(ROOT / "policy/policy_v1_1_proposed.yaml", allow_unapproved=True)
    base = load_policy(ROOT / "policy/policy_v1_0.yaml")
    c = ctx(emergency_window=True, confidence=0.82, case_type="scam_by_deception", customer_disputes_payment=True)
    big = {**PENDING, "amount": 900}
    assert evaluate_action("A-04", big, c, base).mode == "propose"
    assert evaluate_action("A-04", big, c, candidate).mode == "execute_emergency"
    undisputed = ctx(emergency_window=True, confidence=0.82, case_type="scam_by_deception", customer_disputes_payment=None)
    assert evaluate_action("A-04", big, undisputed, candidate).mode == "propose"
    assert evaluate_action("A-04", big, ctx(emergency_window=True, confidence=0.79, case_type="scam_by_deception",
                                            customer_disputes_payment=True), candidate).mode == "propose"
    assert evaluate_action("A-03", {}, ctx(stage="autonomous", confidence=0.82), candidate).mode == "propose"
