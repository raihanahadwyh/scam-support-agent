"""Operator API (used by the Nuxt dashboard through its server-side proxy). Roles follow Table 1 of the URS:

| Role                          | Read audit/replay | Metrics | Kill switch / lower a stage | Raise a stage (A7) |
|-------------------------------|-------------------|---------|-----------------------------|--------------------|
| fraud_analyst                 | yes               | yes     | yes                         | no                 |
| head_of_fraud_risk            | yes               | yes     | yes                         | no                 |
| head_of_customer_operations   | yes               | yes     | yes                         | no                 |
| operations_manager            | no                | yes     | yes                         | no                 |
| chief_compliance_officer      | yes               | yes     | yes                         | yes (named approver)|
| compliance, internal_audit    | yes (read only)   | yes     | no                          | no                 |

Tokens are configured in OPS_TOKENS (role=token pairs, never in code). Every change is written to the audit log."""
from __future__ import annotations

import hmac
import json
import os

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from ..audit.replay import timeline
from ..config import ROOT, Settings
from ..policy.stages import ORDER

READ_AUDIT = {"fraud_analyst", "head_of_fraud_risk", "head_of_customer_operations", "chief_compliance_officer", "compliance", "internal_audit"}
KILL = {"fraud_analyst", "head_of_fraud_risk", "head_of_customer_operations", "operations_manager", "chief_compliance_officer"}
RAISE = {"chief_compliance_officer"}
RELEASE = {"head_of_fraud_risk", "chief_compliance_officer"}
ALL = READ_AUDIT | KILL | {"operations_manager"}


class OverrideIn(BaseModel):
    stage: str = Field(pattern=r"^(shadow|approval|autonomous)$")
    reason: str = Field(min_length=5, max_length=300)


class ReasonIn(BaseModel):
    reason: str = Field(min_length=5, max_length=300)


def build_ops_router(settings: Settings) -> APIRouter:
    router = APIRouter(prefix="/ops")

    def role(x_ops_token: str = Header(default="", alias="X-Ops-Token")) -> str:
        for token, name in settings.ops_tokens.items():
            if x_ops_token and hmac.compare_digest(x_ops_token.encode(), token.encode()):
                return name
        raise HTTPException(status_code=401, detail="missing or wrong X-Ops-Token")

    def need(allowed: set[str]):
        def check(r: str = Depends(role)) -> str:
            if r not in allowed:
                raise HTTPException(status_code=403, detail=f"role {r} may not do this")
            return r
        return check

    @router.get("/me")
    async def me(r: str = Depends(role)):
        return {"role": r, "can": {"read_audit": r in READ_AUDIT, "kill_switch": r in KILL, "raise_stage": r in RAISE,
                                   "release_kill_switch": r in RELEASE}}

    @router.get("/metrics")
    async def metrics(request: Request, r: str = Depends(need(ALL))):
        agent = request.app.state.agent
        return agent.metrics.snapshot(agent.agreement())

    @router.get("/stages")
    async def stages(request: Request, r: str = Depends(need(ALL))):
        return request.app.state.agent.stages.report()

    @router.get("/policy")
    async def policy(request: Request, r: str = Depends(need(ALL))):
        return request.app.state.agent.policy.public_view()

    @router.get("/cases")
    async def cases(request: Request, r: str = Depends(need(READ_AUDIT))):
        out: dict[str, dict] = {}
        for rec in request.app.state.agent.audit_log.records():
            cid = rec.get("case_id")
            if cid == "SYSTEM":
                continue
            c = out.setdefault(cid, {"case_id": cid, "first": rec.get("time"), "records": 0, "handover": None, "actions": [], "language": None})
            c["records"] += 1
            c["last"] = rec.get("time")
            ev = rec.get("evidence") or {}
            if rec.get("action") == "understanding" and not c["language"]:
                c["language"] = ev.get("language")
            if rec.get("action") == "handover":
                c["handover"] = ev.get("priority")
            if str(rec.get("action", "")).startswith("action:") or rec.get("action") == "proposal":
                c["actions"].append(f"{ev.get('action_id')}:{rec.get('outcome')}")
        return sorted(out.values(), key=lambda c: c["case_id"], reverse=True)[:500]

    @router.get("/replay/{case_id}")
    async def replay(case_id: str, request: Request, r: str = Depends(need(READ_AUDIT))):
        records = request.app.state.agent.audit_log.records(case_id)
        if not records:
            raise HTTPException(status_code=404, detail="no records for this case")
        return {"case_id": case_id, "timeline": timeline(records)}

    @router.get("/audit/verify")
    async def verify(request: Request, r: str = Depends(need(READ_AUDIT))):
        return request.app.state.agent.audit_log.verify()

    @router.get("/audit/export")
    async def export(request: Request, case_id: str | None = None, r: str = Depends(need(READ_AUDIT))):
        return PlainTextResponse(request.app.state.agent.audit_log.export(case_id), media_type="application/x-ndjson")

    @router.post("/stages/{action_id}/override")
    async def override(action_id: str, body: OverrideIn, request: Request, r: str = Depends(need(KILL))):
        agent = request.app.state.agent
        current = agent.stages.get_stage(action_id)
        if current in ORDER and ORDER.index(body.stage) > ORDER.index(current) and r not in RAISE:
            raise HTTPException(status_code=403, detail="raising an autonomy level needs the Chief Compliance Officer (A7)")
        try:
            return agent.stages.override(action_id, body.stage, f"operator:{r}", body.reason)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e

    @router.post("/kill_switch")
    async def kill(body: ReasonIn, request: Request, r: str = Depends(need(KILL))):
        return request.app.state.agent.stages.kill_switch(f"operator:{r}", body.reason)

    @router.post("/kill_switch/release")
    async def release(body: ReasonIn, request: Request, r: str = Depends(need(RELEASE))):
        return request.app.state.agent.stages.release_kill_switch(f"operator:{r}", body.reason)

    @router.get("/evaluation")
    async def evaluation(r: str = Depends(need(ALL))):
        path = ROOT / "evaluation" / "results" / "summary.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"available": False}

    @router.post("/drills/audit_fault")
    async def audit_fault(request: Request, enable: bool = True, r: str = Depends(need(KILL))):
        """Failure drill (NFR-02): makes audit writes fail. Only when ENABLE_DRILLS=true (never in production)."""
        if os.getenv("ENABLE_DRILLS", "").lower() != "true":
            raise HTTPException(status_code=404, detail="drills are disabled")
        request.app.state.agent.audit_log.fault_injected = enable
        return {"audit_fault": enable}

    return router
