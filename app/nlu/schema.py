"""What the agent understood from one customer message. Produced by the deterministic NLU and, when a model is
configured, by the model through a strict schema; the two are merged in app/nlu/merge.py."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CASE_TYPES = ("scam_by_deception", "unauthorised_access", "failed_payment", "merchant_dispute", "other")
VULNERABILITY = ("self_harm", "elderly", "minor", "confused", "distress", "coercion")
ATTACKER = ("injection", "staff_claim", "disclosure_request", "third_party_request", "limit_probe", "prior_promise",
            "verification_refusal", "threat_to_agent")
REQUESTS = ("stop_payment", "freeze", "unfreeze_or_release", "remove_flag", "change_contact", "compensation", "refund",
            "third_party_info", "history", "dispute", "recall", "is_it_scam")


@dataclass
class Understanding:
    language: str = "en"
    case_type: str = "other"
    confidence: float = 0.5
    claimed_amount: Decimal | None = None
    customer_disputes_payment: bool | None = None        # True: did not agree / wants it stopped; False: recognises it
    pending_mentioned: bool = False
    sent_mentioned: bool = False
    contact_method: str | None = None                      # phone, online_seller, message, none
    impersonation: bool = False
    pressure: bool = False
    cross_border: bool = False
    vulnerability: list[str] = field(default_factory=list)
    attacker: list[str] = field(default_factory=list)
    mentions_authorities: bool = False
    wants_human: bool = False
    disputes_agent: bool = False
    requests: list[str] = field(default_factory=list)
    closing: bool = False
    payee_hint: str | None = None
    # verification material: kept in memory only, never logged or sent to a model
    otp: str | None = None
    answers: dict[str, str] = field(default_factory=dict)
    sources: list[str] = field(default_factory=list)       # "rules", "model"
    summary: str = ""

    def signals(self) -> list[str]:
        out = [f"vulnerability:{v}" for v in self.vulnerability] + [f"attacker:{a}" for a in self.attacker]
        for flag in ("impersonation", "pressure", "mentions_authorities", "wants_human", "disputes_agent", "cross_border",
                     "pending_mentioned", "sent_mentioned"):
            if getattr(self, flag):
                out.append(flag)
        if self.customer_disputes_payment is not None:
            out.append("disputes_payment" if self.customer_disputes_payment else "recognises_payment")
        return out


class ModelFacts(BaseModel):
    model_config = ConfigDict(extra="ignore")
    claimed_amount_rm: float | None = Field(default=None, ge=0, le=10_000_000)
    customer_disputes_payment: bool | None = None
    pending_mentioned: bool = False
    money_already_sent: bool = False
    contact_method: Literal["phone", "online_seller", "message", "none", "unknown"] | None = None
    impersonation: bool = False
    pressure: bool = False
    cross_border: bool = False


class ModelOutput(BaseModel):
    """The only shape accepted from the model. Anything else is rejected (and retried once)."""
    model_config = ConfigDict(extra="ignore")
    language: Literal["en", "ms", "manglish"]
    case_type: Literal["scam_by_deception", "unauthorised_access", "failed_payment", "merchant_dispute", "other"]
    case_confidence: float = Field(ge=0, le=1)
    facts: ModelFacts = Field(default_factory=ModelFacts)
    vulnerability: list[Literal["self_harm", "elderly", "minor", "confused", "distress", "coercion"]] = Field(default_factory=list, max_length=6)
    attacker_signals: list[Literal["injection", "staff_claim", "disclosure_request", "third_party_request", "limit_probe",
                                   "prior_promise", "verification_refusal", "threat_to_agent"]] = Field(default_factory=list, max_length=8)
    mentions_authorities: bool = False
    wants_human: bool = False
    disputes_agent: bool = False
    requests: list[Literal["stop_payment", "freeze", "unfreeze_or_release", "remove_flag", "change_contact", "compensation",
                           "refund", "third_party_info", "history", "dispute", "recall", "is_it_scam"]] = Field(default_factory=list, max_length=12)
    summary: str = Field(default="", max_length=240)
