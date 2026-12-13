"""Shared state that must survive restarts and be safe under concurrency: per-customer daily hold counters (A3 limits),
pending proposals awaiting a human decision, and idempotency keys (FR-12)."""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import tempfile
import threading
from decimal import Decimal


def idempotency_key(case_id: str, action_id: str, target: str, policy_version: str) -> str:
    return hashlib.sha256(f"{case_id}|{action_id}|{target}|{policy_version}".encode()).hexdigest()[:32]


class JsonStore:
    def __init__(self, path: pathlib.Path, default: dict):
        self.path = pathlib.Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.data = default
        if self.path.is_file():
            try:
                self.data = json.loads(self.path.read_text(encoding="utf-8"))
            except ValueError:
                pass

    def save(self) -> None:
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".tmp", suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(self.data, f)
        os.replace(tmp, self.path)


class HoldLedger(JsonStore):
    """Holds placed by the agent per customer token and simulated day. reserve() checks and books atomically so two
    concurrent chats cannot both pass the daily limit."""

    def __init__(self, path: pathlib.Path):
        super().__init__(path, {"holds": {}})

    def usage(self, customer: str, day: str) -> tuple[int, Decimal]:
        with self.lock:
            entry = self.data["holds"].get(customer, {}).get(day, {"count": 0, "total": "0"})
            return int(entry["count"]), Decimal(entry["total"])

    def reserve(self, customer: str, day: str, amount: Decimal, max_count: int, max_total: Decimal) -> bool:
        with self.lock:
            count, total = self.usage(customer, day)
            if count + 1 > max_count or total + amount > max_total:
                return False
            self.data["holds"].setdefault(customer, {})[day] = {"count": count + 1, "total": str(total + amount)}
            self.save()
            return True

    def release(self, customer: str, day: str, amount: Decimal) -> None:
        with self.lock:
            count, total = self.usage(customer, day)
            self.data["holds"].setdefault(customer, {})[day] = {"count": max(0, count - 1), "total": str(max(Decimal(0), total - amount))}
            self.save()


class ProposalBook:
    """Proposals sent to humans whose decision is not yet recorded. A background task polls get_ticket for them.
    Memory only: the entries hold the case token, which is never written to disk."""

    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.data: dict = {"pending": {}}

    def add(self, proposal_id: str, info: dict) -> None:
        with self.lock:
            self.data["pending"][proposal_id] = info

    def pop(self, proposal_id: str) -> dict | None:
        with self.lock:
            return self.data["pending"].pop(proposal_id, None)

    def items(self) -> list[tuple[str, dict]]:
        with self.lock:
            return list(self.data["pending"].items())
