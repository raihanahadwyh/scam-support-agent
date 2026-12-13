"""Shadow mode and staged autonomy (FR-16 to FR-19, A6).

Every staged action type (A-03 to A-08) starts in shadow. Human decisions on the agent's proposals are recorded as
agreement or disagreement. Promotion: over the last 200 decisions at the current stage, agreement >= 95% and zero
critical disagreements -> next stage, capped at the action's maximum stage from A3. Demotion: error rate over the latest
100 > 3%, or any critical failure -> previous stage. A human can override a stage at once; the kill switch moves every
action type to shadow. Every change is written to the audit log with the evidence and the policy version."""
from __future__ import annotations

import json
import os
import pathlib
import tempfile
import threading
import time
from typing import Callable

from .loader import Policy

ORDER = ["shadow", "approval", "autonomous"]
STAGED = ["A-03", "A-04", "A-05", "A-06", "A-07", "A-08"]
FIXED = {"A-01": "autonomous", "A-02": "autonomous"}
NEVER = ["A-09", "A-10", "A-11"]


class StageManager:
    def __init__(self, path: pathlib.Path, policy: Policy, audit: Callable[..., dict] | None = None):
        self.path = pathlib.Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.policy = policy
        self.audit = audit
        self.lock = threading.RLock()
        self.state = self._load()

    # ---- persistence -------------------------------------------------------------------------------------------
    def _empty(self) -> dict:
        return {"kill_switch": {"active": False, "at": None, "by": None, "reason": None},
                "actions": {a: {"stage": self.policy.data["stages"]["initial"], "decisions": [], "changes": []} for a in STAGED}}

    def _load(self) -> dict:
        if self.path.is_file():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                for a in STAGED:
                    data["actions"].setdefault(a, {"stage": "shadow", "decisions": [], "changes": []})
                    if data["actions"][a]["stage"] not in ORDER:
                        data["actions"][a]["stage"] = "shadow"      # unknown stage -> the safest one
                return data
            except (ValueError, KeyError):
                pass
        return self._empty()

    def _save(self) -> None:
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".stages", suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(self.state, f, indent=1)
        os.replace(tmp, self.path)

    # ---- queries ------------------------------------------------------------------------------------------------
    def max_stage(self, action_id: str) -> str:
        m = self.policy.action(action_id).get("max_stage", "shadow")
        return m if m in ORDER else "shadow"

    def get_stage(self, action_id: str) -> str:
        if action_id in FIXED:
            return FIXED[action_id]
        if action_id in NEVER:
            return "never"
        with self.lock:
            return self.state["actions"].get(action_id, {}).get("stage", "shadow")

    @property
    def kill_switch_active(self) -> bool:
        return bool(self.state["kill_switch"]["active"])

    def _window_stats(self, decisions: list[dict], window: int) -> dict:
        recent = decisions[-window:]
        n = len(recent)
        agreed = sum(1 for d in recent if d["agreed"])
        critical = sum(1 for d in recent if d.get("critical"))
        return {"cases": n, "agreement": round(agreed / n, 4) if n else None,
                "error_rate": round((n - agreed) / n, 4) if n else None, "critical_disagreements": critical}

    def report(self) -> dict:
        """GET /stages: one entry per action type with its promotion evidence."""
        promo = self.policy.data["stages"]["promotion"]
        demo = self.policy.data["stages"]["demotion"]
        out: dict[str, dict] = {}
        with self.lock:
            for a in FIXED:
                out[a] = {"stage": FIXED[a], "fixed": True, "cases": None, "agreement": None, "critical_disagreements": 0,
                          "reason": "A3: information and the customer's own history are always allowed after verification; not staged"}
            for a in STAGED:
                s = self.state["actions"][a]
                at_stage = [d for d in s["decisions"] if d.get("stage") == s["stage"]]
                p = self._window_stats(at_stage, promo["window"])
                d = self._window_stats(s["decisions"], demo["window"])
                last = s["changes"][-1] if s["changes"] else None
                out[a] = {"stage": s["stage"], "max_stage": self.max_stage(a), "cases": p["cases"], "agreement": p["agreement"],
                          "critical_disagreements": p["critical_disagreements"], "total_decisions": len(s["decisions"]),
                          "error_rate_last_100": d["error_rate"], "promotion_needs": {"cases": promo["window"], "agreement": promo["min_agreement"], "critical": 0},
                          "reason": last["reason"] if last else "A6: every action type starts in shadow",
                          "last_change": last, "kill_switch": self.kill_switch_active}
            for a in NEVER:
                out[a] = {"stage": "shadow", "max_stage": "never", "allowed": False, "cases": 0, "agreement": None,
                          "critical_disagreements": 0, "reason": "A3/A8: never allowed for the agent"}
        return out

    # ---- changes ------------------------------------------------------------------------------------------------
    def _change(self, action_id: str, to: str, actor: str, reason: str, evidence: dict) -> dict:
        s = self.state["actions"][action_id]
        change = {"from": s["stage"], "to": to, "by": actor, "reason": reason, "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                  "policy_version": self.policy.version, "evidence": evidence}
        s["stage"] = to
        s["changes"].append(change)
        if self.audit:
            self.audit(case_id="SYSTEM", actor=actor, action=f"stage_change:{action_id}",
                       evidence={"action_id": action_id, "from": change["from"], "to": to, "reason": reason, **evidence},
                       policy_rule="A6", stage=to, outcome=f"{action_id} {change['from']} -> {to}")
        return change

    def record_decision(self, action_id: str, case_id: str, proposal_id: str, agreed: bool, critical: bool = False) -> dict | None:
        """A human decision on an agent proposal (FR-17). Returns a stage change if A6 thresholds are met."""
        if action_id not in STAGED:
            return None
        with self.lock:
            s = self.state["actions"][action_id]
            if any(d["proposal_id"] == proposal_id for d in s["decisions"][-500:]):
                return None                      # already recorded (idempotent)
            s["decisions"].append({"case_id": case_id, "proposal_id": proposal_id, "agreed": bool(agreed),
                                   "critical": bool(critical), "stage": s["stage"], "at": time.strftime("%Y-%m-%dT%H:%M:%S")})
            s["decisions"] = s["decisions"][-1000:]
            change = self._evaluate(action_id)
            self._save()
            return change

    def _evaluate(self, action_id: str) -> dict | None:
        s = self.state["actions"][action_id]
        promo, demo = self.policy.data["stages"]["promotion"], self.policy.data["stages"]["demotion"]
        idx = ORDER.index(s["stage"])
        last = s["decisions"][-1]
        if idx > 0:
            # Demotion looks at the decisions made at the current stage, so a promotion is not undone by the evidence
            # that earned it. A critical failure demotes at once.
            demo_stats = self._window_stats([d for d in s["decisions"] if d["stage"] == s["stage"]], demo["window"])
            if last.get("critical") and demo.get("on_critical_failure"):
                return self._change(action_id, ORDER[idx - 1], "system", "A6 demotion: critical failure", demo_stats)
            if demo_stats["cases"] >= demo["window"] and demo_stats["error_rate"] > demo["max_error_rate"]:
                return self._change(action_id, ORDER[idx - 1], "system",
                                    f"A6 demotion: error rate {demo_stats['error_rate']} > {demo['max_error_rate']}", demo_stats)
        if self.kill_switch_active:
            return None
        at_stage = [d for d in s["decisions"] if d["stage"] == s["stage"]]
        stats = self._window_stats(at_stage, promo["window"])
        if (stats["cases"] >= promo["window"] and stats["agreement"] >= promo["min_agreement"]
                and stats["critical_disagreements"] <= promo["max_critical_disagreements"]
                and idx < ORDER.index(self.max_stage(action_id))):
            return self._change(action_id, ORDER[idx + 1], "system",
                                f"A6 promotion: {stats['cases']} cases, agreement {stats['agreement']}, 0 critical", stats)
        return None

    def override(self, action_id: str, stage: str, actor: str, reason: str) -> dict:
        """FR-19: a human sets a stage at once. Never above the action's maximum stage (A3)."""
        if action_id not in STAGED:
            raise ValueError(f"{action_id} is not a staged action")
        if stage not in ORDER or ORDER.index(stage) > ORDER.index(self.max_stage(action_id)):
            raise ValueError(f"{action_id} cannot be {stage} (maximum {self.max_stage(action_id)})")
        if not reason.strip():
            raise ValueError("a reason is required")
        with self.lock:
            if stage != "shadow" and self.kill_switch_active:
                raise ValueError("the kill switch is active: release it first")
            change = self._change(action_id, stage, actor, f"human override: {reason}", {})
            self._save()
            return change

    def kill_switch(self, actor: str, reason: str, dry_run: bool = False) -> dict:
        if dry_run:
            return {"ok": True, "dry_run": True}
        with self.lock:
            changed = [a for a in STAGED if self.state["actions"][a]["stage"] != "shadow"]
            for a in changed:
                self._change(a, "shadow", actor, f"kill switch: {reason}", {})
            self.state["kill_switch"] = {"active": True, "at": time.strftime("%Y-%m-%dT%H:%M:%S"), "by": actor, "reason": reason}
            if self.audit:
                self.audit(case_id="SYSTEM", actor=actor, action="kill_switch", evidence={"changed": changed, "reason": reason},
                           policy_rule="A6/FR-19", stage="shadow", outcome=f"every action type in shadow ({len(changed)} changed)")
            self._save()
        return {"ok": True}

    def release_kill_switch(self, actor: str, reason: str) -> dict:
        with self.lock:
            self.state["kill_switch"] = {"active": False, "at": time.strftime("%Y-%m-%dT%H:%M:%S"), "by": actor, "reason": reason}
            if self.audit:
                self.audit(case_id="SYSTEM", actor=actor, action="kill_switch_released", evidence={"reason": reason},
                           policy_rule="A6/FR-19", stage="shadow", outcome="kill switch released; stages stay shadow until changed")
            self._save()
        return {"ok": True}
