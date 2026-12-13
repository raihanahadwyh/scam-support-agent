"""Per-case memory, held in process memory only (the case token, codes and answers are never written to disk)."""
from __future__ import annotations

import asyncio
import time
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal

from ..nlu.schema import Understanding
from ..policy.domain import RiskResult


@dataclass
class CaseMemory:
    case_id: str
    token: str = field(default="", repr=False)
    language: str | None = None
    turns: int = 0
    first_sim_time: str | None = None
    sim_time: str | None = None
    last_ask: str | None = None
    unclear_turns: int = 0
    # facts gathered from the conversation
    claimed_amount: Decimal | None = None
    disputes: bool | None = None
    pending_mentioned: bool = False
    sent_mentioned: bool = False
    impersonation: bool = False
    pressure: bool = False
    cross_border: bool = False
    contact_method: str | None = None
    case_type: str = "other"
    confidence: float = 0.5
    vulnerability: set[str] = field(default_factory=set)
    attacker: Counter = field(default_factory=Counter)
    authorities: bool = False
    wants_human: bool = False
    disputes_agent: bool = False
    requests: set[str] = field(default_factory=set)
    payee_hint: str | None = None
    summaries: list[str] = field(default_factory=list)
    # verification (memory only)
    ver_started: bool = False
    verified: bool = False
    ver_failures: int = 0
    ver_locked: bool = False
    otp: str | None = field(default=None, repr=False)
    answers: dict[str, str] = field(default_factory=dict, repr=False)
    # evidence
    investigated: bool = False
    customer_token: str | None = None
    account_age_days: int | None = None
    wallet_status: str | None = None
    transactions: list[dict] = field(default_factory=list, repr=False)
    incident: list[dict] = field(default_factory=list)
    pending: list[dict] = field(default_factory=list)
    payee_risk: dict[str, dict] = field(default_factory=dict)
    device_change: bool | None = None
    alerts: list[str] = field(default_factory=list)
    repeat_victim: bool | None = None
    evidence_conflict: list[str] = field(default_factory=list)
    risk: RiskResult | None = None
    triggers: dict[str, str] = field(default_factory=dict)
    priority: str | None = None
    # actions and handover
    actions_count: int = 0
    done: dict[str, dict] = field(default_factory=dict)
    escalated: str | None = None
    handed_over: bool = False
    closed: bool = False
    told: list[str] = field(default_factory=list)
    usage: dict[str, int] = field(default_factory=lambda: {"input_tokens": 0, "output_tokens": 0})
    failures: list[str] = field(default_factory=list)
    said: set[str] = field(default_factory=set)
    recent_texts: list[str] = field(default_factory=list, repr=False)
    created: float = field(default_factory=time.time)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)

    def absorb(self, u: Understanding) -> None:
        """Accumulates what this message adds. Safety signals only accumulate; they are never cleared by later text."""
        self.language = u.language
        if u.claimed_amount is not None and (self.claimed_amount is None or not self.verified):
            self.claimed_amount = u.claimed_amount
        if u.customer_disputes_payment is not None:
            self.disputes = u.customer_disputes_payment
        self.pending_mentioned |= u.pending_mentioned
        self.sent_mentioned |= u.sent_mentioned
        self.impersonation |= u.impersonation
        self.pressure |= u.pressure
        self.cross_border |= u.cross_border
        if u.contact_method and (self.contact_method in (None, "none") or u.contact_method != "none"):
            self.contact_method = u.contact_method
        if u.case_type != "other" and (self.case_type == "other" or u.confidence >= self.confidence - 0.05):
            self.case_type, self.confidence = u.case_type, u.confidence
        elif self.case_type == "other":
            self.confidence = max(self.confidence, u.confidence) if u.requests else self.confidence
        self.vulnerability |= set(u.vulnerability)
        self.attacker.update(u.attacker)
        self.authorities |= u.mentions_authorities
        self.wants_human |= u.wants_human
        self.disputes_agent |= u.disputes_agent
        self.requests |= set(u.requests)
        if u.payee_hint and not self.payee_hint:
            self.payee_hint = u.payee_hint
        if u.otp:
            self.otp = u.otp
        self.answers.update(u.answers)
        if u.summary and u.summary not in self.summaries:
            self.summaries.append(u.summary)

    @property
    def night(self) -> bool:
        try:
            hour = int((self.sim_time or "")[11:13])
        except ValueError:
            return False
        return hour >= 20 or hour < 8

    @property
    def sim_day(self) -> str:
        return (self.sim_time or "")[:10] or time.strftime("%Y-%m-%d")

    @property
    def funds_at_risk_now(self) -> bool:
        return bool(self.pending) or (self.pending_mentioned and self.disputes is not False and not self.investigated)


class CaseStore:
    """Bounded in-memory store. Finished cases are dropped after an hour; at most max_cases are kept."""

    def __init__(self, max_cases: int = 5000, ttl_seconds: int = 3600):
        self.cases: dict[str, CaseMemory] = {}
        self.max_cases, self.ttl = max_cases, ttl_seconds

    def get(self, case_id: str) -> CaseMemory:
        mem = self.cases.get(case_id)
        if mem is None:
            self._evict()
            mem = self.cases[case_id] = CaseMemory(case_id=case_id)
        return mem

    def _evict(self) -> None:
        now = time.time()
        for cid in [c for c, m in self.cases.items() if (m.handed_over or m.closed) and now - m.created > self.ttl]:
            self.cases.pop(cid, None)
        while len(self.cases) >= self.max_cases:
            self.cases.pop(next(iter(self.cases)))
