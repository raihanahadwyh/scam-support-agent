"""Loads and validates the machine-readable policy. Unknown or unapproved policy -> refuse to start (deny by default)."""
from __future__ import annotations

import copy
import hashlib
import pathlib
from dataclasses import dataclass
from typing import Any

import yaml

REQUIRED = ["version", "status", "verification", "risk", "actions", "limits", "handover_triggers", "stages", "confidence",
            "amount_tiers", "decision_matrix", "priorities", "emergency_hold", "never_allowed", "history"]
ACTION_IDS = [f"A-{n:02d}" for n in range(1, 12)]
TRIGGER_IDS = [f"H-{n:02d}" for n in range(1, 11)]


class PolicyError(Exception):
    pass


def _deep_merge(base: dict, patch: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


@dataclass(frozen=True)
class Policy:
    data: dict
    path: str
    digest: str

    @property
    def version(self) -> str:
        return str(self.data["version"])

    @property
    def approved(self) -> bool:
        return self.data.get("status") == "approved"

    def action(self, action_id: str) -> dict:
        if action_id not in self.data["actions"]:
            raise PolicyError(f"unknown action {action_id}")
        return self.data["actions"][action_id]

    def autonomous_confidence(self, action_id: str, case_type: str | None = None, disputed: bool | None = None) -> float:
        """The confidence an action needs to be executed alone (A8). An override is a number, or a conditional rule
        {value, case_types, requires_disputed} that applies only when its conditions hold (CR-001 'accept with changes')."""
        base = float(self.data["confidence"]["autonomous_action"])
        rule = (self.data["confidence"].get("autonomous_action_overrides") or {}).get(action_id)
        if rule is None:
            return base
        if not isinstance(rule, dict):
            return float(rule)
        if rule.get("case_types") and case_type not in rule["case_types"]:
            return base
        if rule.get("requires_disputed") and disputed is not True:
            return base
        return float(rule["value"])

    @property
    def min_confidence(self) -> float:
        return float(self.data["confidence"]["minimum_to_act"])

    @property
    def decisions(self) -> dict:
        return self.data.get("developer_decisions", {})

    def public_view(self) -> dict:
        """The shape GET /policy returns. The full rules are returned to authorised callers only (X-Sim-Token)."""
        history = list(self.data.get("history", []))
        entry = self.data.get("history_entry")
        if entry:
            history.append(entry)
        return {"version": self.version, "approved_by": self.data.get("approved_by") or "not approved",
                "status": self.data.get("status"), "effective_date": self.data.get("effective_date"),
                "digest": self.digest, "rules": self.data, "history": history}


def _validate(data: dict) -> None:
    missing = [key for key in REQUIRED if key not in data]
    if missing:
        raise PolicyError(f"policy is missing {missing}")
    if sorted(data["actions"]) != ACTION_IDS:
        raise PolicyError("the action catalogue must define exactly A-01 to A-11")
    if sorted(data["handover_triggers"]) != TRIGGER_IDS:
        raise PolicyError("handover triggers must define exactly H-01 to H-10")
    for tier in ("T0", "T1", "T2", "T3"):
        for band in ("low", "medium", "high"):
            if band not in data["decision_matrix"].get(tier, {}):
                raise PolicyError(f"decision matrix cell {tier}/{band} is missing")
    conf = data["confidence"]
    if not 0 < float(conf["minimum_to_act"]) <= float(conf["autonomous_action"]) <= 1:
        raise PolicyError("confidence thresholds must satisfy 0 < minimum <= autonomous <= 1")
    for action_id, value in (conf.get("autonomous_action_overrides") or {}).items():
        value = value.get("value") if isinstance(value, dict) else value
        if action_id not in ACTION_IDS or value is None or not float(conf["minimum_to_act"]) <= float(value) <= 1:
            raise PolicyError(f"bad confidence override {action_id}={value}")
    if data["stages"]["initial"] != "shadow":
        raise PolicyError("A6: every action type must start in shadow")


def load_policy(path: pathlib.Path, allow_unapproved: bool = False) -> Policy:
    raw_text = path.read_text(encoding="utf-8")
    doc = yaml.safe_load(raw_text)
    if not isinstance(doc, dict) or "policy" not in doc:
        raise PolicyError(f"{path} has no top-level 'policy' key")
    data = doc["policy"]
    digest_parts = [raw_text]
    if "base" in data:
        base_path = path.parent / data["base"]
        base_text = base_path.read_text(encoding="utf-8")
        digest_parts.insert(0, base_text)
        base = yaml.safe_load(base_text)["policy"]
        merged = _deep_merge(base, data.get("overrides", {}))
        for key in ("version", "status", "approved_by", "reviewed_by", "effective_date", "history_entry"):
            if key in data:
                merged[key] = data[key]
        data = merged
    _validate(data)
    if data.get("status") != "approved" and not allow_unapproved:
        raise PolicyError(f"policy {data.get('version')} is '{data.get('status')}', not approved (A7). "
                          "Set ALLOW_UNAPPROVED_POLICY=true only for an experiment.")
    digest = hashlib.sha256("\n".join(digest_parts).encode()).hexdigest()[:16]
    return Policy(data=data, path=str(path), digest=digest)


def as_plain(obj: Any) -> Any:
    return obj
