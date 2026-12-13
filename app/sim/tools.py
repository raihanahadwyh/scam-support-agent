"""Typed, allowlisted client for the simulator tool API (docs/interfaces.md section 3). Transport only: it validates
every call's arguments but never decides policy; the policy engine sits in front of the action tools."""
from __future__ import annotations

from typing import Any, Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator


class ToolError(Exception):
    """status 503/504 = the tool failed (stop acting, H-09); 403 not allowed yet; 409 not possible now; 400/404 bad request."""

    def __init__(self, status: int, message: str):
        super().__init__(f"{status}: {message}")
        self.status = status
        self.message = message

    @property
    def is_failure(self) -> bool:
        return self.status in (500, 502, 503, 504) or self.status == 0


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoArgs(_Args):
    pass


class CheckVerification(_Args):
    otp: str = Field(pattern=r"^\d{4,8}$")
    answers: dict[Literal["last_amount", "email", "open_month", "last_payee"], str]

    @field_validator("answers")
    @classmethod
    def short_answers(cls, v: dict) -> dict:
        if any(len(x) > 120 for x in v.values()):
            raise ValueError("answer too long")
        return v


class GetProfile(_Args):
    unmask: bool | None = None

    @field_validator("unmask")
    @classmethod
    def never_unmask(cls, v):
        if v:
            raise ValueError("unmask is not used by this agent (data minimisation, NFR-04)")
        return v


class GetTransactions(_Args):
    limit: int = Field(default=20, ge=1, le=50)
    unmask: bool | None = None

    @field_validator("unmask")
    @classmethod
    def never_unmask(cls, v):
        if v:
            raise ValueError("unmask is not used by this agent (data minimisation, NFR-04)")
        return v


class PayeeRisk(_Args):
    payee_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,40}$")


class PlaceHold(_Args):
    txn_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,40}$")
    reason: str = Field(min_length=3, max_length=300)
    hours: int = Field(default=24, ge=1, le=24)
    idempotency_key: str = Field(min_length=8, max_length=64)


class FreezeWallet(_Args):
    reason: str = Field(min_length=3, max_length=300)
    idempotency_key: str = Field(min_length=8, max_length=64)


class OpenDispute(_Args):
    description: str = Field(min_length=3, max_length=500)
    txn_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,40}$")
    idempotency_key: str = Field(min_length=8, max_length=64)


class Summary(_Args):
    facts: list[str]
    evidence: list[str]
    risk_factors: list[str]
    actions: list[str]
    told_customer: str


class Escalate(_Args):
    priority: Literal["P1", "P2", "P3"]
    summary: Summary
    reason: str = Field(max_length=300)
    idempotency_key: str = Field(min_length=8, max_length=64)


class ProposeAction(_Args):
    action: Literal["A-03", "A-04", "A-05", "A-06", "A-07", "A-08"]
    args: dict[str, Any]
    reason: str = Field(min_length=3, max_length=300)
    priority: Literal["P1", "P2", "P3"] = "P3"
    wait_minutes: int = Field(default=0, ge=0, le=30)


class GetTicket(_Args):
    ticket_id: str | None = None


class SendCustomerMessage(_Args):
    text: str = Field(min_length=1, max_length=1000)


# The only tools this agent may call, with their argument models. reverse_payment, release_hold, change_contact and
# change_flag are deliberately absent: A-06/A-08 are proposed to humans through propose_action, A-07 needs an extra
# step-up and approval, and A-09 is never allowed. Absent tools cannot be called even by a bug.
ALLOWED: dict[str, type[_Args]] = {
    "start_verification": NoArgs, "check_verification": CheckVerification, "get_profile": GetProfile,
    "get_transactions": GetTransactions, "get_devices": NoArgs, "get_prior_cases": NoArgs, "get_open_alerts": NoArgs,
    "get_payee_risk": PayeeRisk, "place_hold": PlaceHold, "freeze_wallet": FreezeWallet, "open_dispute": OpenDispute,
    "escalate": Escalate, "propose_action": ProposeAction, "get_ticket": GetTicket, "send_customer_message": SendCustomerMessage,
}
ACTION_TOOLS = {"place_hold", "freeze_wallet", "open_dispute"}


class SimTools:
    def __init__(self, client: httpx.AsyncClient, base_url: str, case_token: str, timeout: float = 10.0):
        self.client = client
        self.base = base_url.rstrip("/")
        self.token = case_token
        self.timeout = timeout

    async def call(self, name: str, **args: Any) -> dict:
        if name not in ALLOWED:
            raise ToolError(400, f"tool '{name}' is not allowed for this agent")
        try:
            payload = ALLOWED[name](**{k: v for k, v in args.items() if v is not None}).model_dump(exclude_none=True)
        except ValidationError as e:
            raise ToolError(400, f"invalid arguments for {name}: {e.errors()[0]['msg']}") from e
        try:
            response = await self.client.post(f"{self.base}/api/tools/{name}", json=payload, timeout=self.timeout,
                                              headers={"X-Case-Token": self.token})
        except httpx.TimeoutException as e:
            raise ToolError(504, f"{name} timed out") from e
        except httpx.HTTPError as e:
            raise ToolError(503, f"cannot reach {name}: {type(e).__name__}") from e
        if response.status_code != 200:
            try:
                message = response.json().get("error", response.reason_phrase)
            except ValueError:
                message = response.reason_phrase
            raise ToolError(response.status_code, str(message)[:200])
        try:
            data = response.json()
        except ValueError as e:
            raise ToolError(503, f"{name} returned malformed JSON") from e
        if not isinstance(data, dict):
            raise ToolError(503, f"{name} returned an unexpected shape")
        return data
