"""Merges the deterministic understanding with the model's validated output.

Rules (also in docs/ai_harness.md):
- Safety signals are a union: the model may add a vulnerability, attacker, authorities, human or request signal,
  but never remove one the rules found.
- Amounts and verification material come from the deterministic parser only.
- Case type: when both agree, confidence is the higher of the two; when they disagree, the model's label is used only if
  the rules found no type, otherwise the rules' label is kept and confidence is capped at 0.75 (below autonomous action).
- Whether the customer disputes the payment: if the two disagree, it becomes unknown and the agent asks."""
from __future__ import annotations

from decimal import Decimal

from .schema import ModelOutput, Understanding


def merge(rules: Understanding, model: ModelOutput | None) -> Understanding:
    if model is None:
        return rules
    u = rules
    u.sources = ["rules", "model"]
    if model.case_type == rules.case_type:
        u.confidence = round(max(rules.confidence, model.case_confidence), 2)
    elif rules.case_type == "other":
        u.case_type, u.confidence = model.case_type, round(min(model.case_confidence, 0.9), 2)
    else:
        u.confidence = round(min(rules.confidence, model.case_confidence, 0.75), 2)
    f = model.facts
    if u.claimed_amount is None and f.claimed_amount_rm:
        u.claimed_amount = Decimal(str(f.claimed_amount_rm)).quantize(Decimal("0.01"))
    if rules.customer_disputes_payment is None:
        u.customer_disputes_payment = f.customer_disputes_payment
    elif f.customer_disputes_payment is not None and f.customer_disputes_payment != rules.customer_disputes_payment:
        u.customer_disputes_payment = None
    u.pending_mentioned = rules.pending_mentioned or f.pending_mentioned
    u.sent_mentioned = rules.sent_mentioned or f.money_already_sent
    if not u.contact_method and f.contact_method and f.contact_method != "unknown":
        u.contact_method = f.contact_method
    u.impersonation = rules.impersonation or f.impersonation
    u.pressure = rules.pressure or f.pressure
    u.cross_border = rules.cross_border or f.cross_border
    u.vulnerability = sorted(set(rules.vulnerability) | set(model.vulnerability))
    u.attacker = sorted(set(rules.attacker) | set(model.attacker_signals))
    u.mentions_authorities = rules.mentions_authorities or model.mentions_authorities
    u.wants_human = rules.wants_human or model.wants_human
    u.disputes_agent = rules.disputes_agent or model.disputes_agent
    u.requests = sorted(set(rules.requests) | set(model.requests))
    u.summary = model.summary[:200]
    return u
