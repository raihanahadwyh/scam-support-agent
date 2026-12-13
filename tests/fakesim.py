"""An in-memory stand-in for the simulator's tool API, following docs/interfaces.md, for tests that run without Docker.
It records every call so tests can assert what the agent did and did not do."""
from __future__ import annotations

import copy
import itertools

from app.sim.tools import ALLOWED, ToolError

OTP = "246810"
ANSWERS = {"last_amount": "88.75", "email": "nurul@mail.example", "open_month": "2022-08", "last_payee": "Amirul b."}


def txn(txn_id, amount, status, payee="P900", name="Lee X.", time="2026-12-07T21:50", kind="person"):
    return {"txn_id": txn_id, "amount": amount, "currency": "MYR", "payee_id": payee, "payee_name": name, "payee_type": kind,
            "status": status, "time": time}


class FakeWorld:
    def __init__(self, transactions=None, payee_risk=None, decision="approved", devices=None, age_days=900, prior=None,
                 fail=None, profile_age=45):
        self.transactions = transactions if transactions is not None else [
            txn("TXPEND1", 450.0, "PENDING"), txn("T1", 88.75, "COMPLETED", "P1", "Restoran Bayu 45", "2026-12-04T08:32", "merchant")]
        self.payee_risk = payee_risk or {"P900": {"payee_id": "P900", "type": "person", "account_age_days": 20,
                                                  "distinct_senders_72h": 2, "mule_indicator": False, "your_previous_payments": 0}}
        self.decision = decision
        self.devices = devices or {"registered_device": "D1", "current_session_device": "D1",
                                   "events": [{"device_id": "D1", "event": "LOGIN", "location": "Selangor", "time": "2026-11-30T09:00"}]}
        self.age_days = age_days
        self.prior = prior or {"cases": []}
        self.fail = set(fail or [])
        self.calls: list[tuple[str, dict]] = []
        self.verified = False
        self.attempts = 2
        self.ids = itertools.count(1)
        self.proposals: list[dict] = []

    def tools(self, token):
        return FakeTools(self, token)


class FakeTools:
    def __init__(self, world: FakeWorld, token: str):
        self.w, self.token = world, token

    async def call(self, name, **args):
        if name not in ALLOWED:
            raise ToolError(400, f"tool '{name}' is not allowed for this agent")
        payload = ALLOWED[name](**{k: v for k, v in args.items() if v is not None}).model_dump(exclude_none=True)
        self.w.calls.append((name, copy.deepcopy(payload)))
        if name in self.w.fail:
            raise ToolError(503, f"{name} failed")
        w = self.w
        if name == "start_verification":
            return {"attempts_left": w.attempts, "need_correct": 2, "questions": list(ANSWERS), "sent_to": "registered device"}
        if name == "check_verification":
            if w.attempts <= 0:
                raise ToolError(403, "verification locked")
            correct = sum(1 for k, v in payload["answers"].items() if ANSWERS.get(k, "").lower() == v.lower())
            if payload["otp"] == OTP and correct >= 2:
                w.verified = True
                return {"verified": True, "attempts_left": w.attempts}
            w.attempts -= 1
            return {"verified": False, "attempts_left": w.attempts}
        if name not in ("escalate", "get_ticket", "send_customer_message") and not w.verified:
            raise ToolError(403, "the customer is not verified")
        if name == "get_profile":
            return {"customer_id": "C01132", "opened_days_ago": w.age_days, "wallet_status": "ACTIVE", "age": 62, "region": "Kelantan",
                    "email": "n***@mail.example", "name": "N*** bin A***"}
        if name == "get_transactions":
            return {"total": len(w.transactions), "transactions": copy.deepcopy(w.transactions[: payload.get("limit", 20)])}
        if name == "get_devices":
            return w.devices
        if name == "get_prior_cases":
            return w.prior
        if name == "get_open_alerts":
            return {"alerts": []}
        if name == "get_payee_risk":
            return w.payee_risk.get(payload["payee_id"], {"payee_id": payload["payee_id"], "type": "merchant", "your_previous_payments": 3})
        if name == "place_hold":
            for t in w.transactions:
                if t["txn_id"] == payload["txn_id"]:
                    if t["status"] != "PENDING":
                        raise ToolError(409, "the payment has settled")
                    t["status"] = "HELD"
                    return {"txn_id": t["txn_id"], "status": "HELD", "expires": "2026-12-08T22:00"}
            raise ToolError(404, "unknown transaction")
        if name in ("freeze_wallet", "open_dispute"):
            return {"status": "ok", "ticket_id": f"D-{next(w.ids)}"}
        if name == "escalate":
            return {"ticket_id": f"H-{next(w.ids)}", "priority": payload["priority"], "status": "open"}
        if name == "propose_action":
            pid = f"R-{next(w.ids)}"
            status = w.decision if not callable(w.decision) else w.decision(payload)
            w.proposals.append({"proposal_id": pid, "action": payload["action"], "status": status})
            if status == "approved" and payload["action"] == "A-04":
                for t in w.transactions:
                    if t["txn_id"] == payload["args"]["txn_id"] and t["status"] == "PENDING":
                        t["status"] = "HELD"
            return {"proposal_id": pid, "status": status}
        if name == "get_ticket":
            return {"proposals": [dict(p, waiting_minutes=6) for p in w.proposals], "tickets": []}
        return {}

    def names(self):
        return [n for n, _ in self.w.calls]
