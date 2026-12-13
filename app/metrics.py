"""Operational metrics for the dashboard (FR-25, FR-26, NFR-01, NFR-06). In memory, with a JSON snapshot on disk."""
from __future__ import annotations

import json
import pathlib
import statistics
import threading
import time
from collections import Counter, defaultdict


def _pct(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, int(q * len(ordered)))], 3)


class Metrics:
    def __init__(self, path: pathlib.Path, price_in: float, price_out: float, usd_to_myr: float):
        self.path = pathlib.Path(path)
        self.lock = threading.Lock()
        self.price_in, self.price_out, self.fx = price_in, price_out, usd_to_myr
        self.first_reply: list[float] = []
        self.turn_latency: list[float] = []
        self.investigation: list[float] = []
        self.cases: dict[str, dict] = {}
        self.handovers: Counter = Counter()
        self.handovers_shift: Counter = Counter()
        self.actions: Counter = Counter()
        self.by_language: dict[str, Counter] = defaultdict(Counter)
        self.tokens = Counter()
        self.failures: Counter = Counter()
        self.started = time.time()

    def turn(self, case_id: str, language: str, seconds: float, first: bool, usage: dict) -> None:
        with self.lock:
            self.turn_latency.append(seconds)
            self.turn_latency = self.turn_latency[-5000:]
            if first:
                self.first_reply.append(seconds)
                self.first_reply = self.first_reply[-5000:]
                self.by_language[language]["cases"] += 1
            self.cases.setdefault(case_id, {"language": language, "turns": 0, "tokens": 0})
            self.cases[case_id]["turns"] += 1
            self.cases[case_id]["language"] = language
            self.cases[case_id]["tokens"] += int(usage.get("input_tokens", 0)) + int(usage.get("output_tokens", 0))
            self.tokens["input"] += int(usage.get("input_tokens", 0))
            self.tokens["output"] += int(usage.get("output_tokens", 0))
            if len(self.cases) > 20000:
                self.cases.pop(next(iter(self.cases)))

    def investigated(self, seconds: float) -> None:
        with self.lock:
            self.investigation.append(seconds)
            self.investigation = self.investigation[-5000:]

    def handover(self, language: str, priority: str, night: bool) -> None:
        with self.lock:
            self.handovers[priority] += 1
            self.handovers_shift["night" if night else "day"] += 1
            self.by_language[language][f"handover_{priority}"] += 1

    def action(self, language: str, action_id: str, mode: str, stage: str) -> None:
        with self.lock:
            self.actions[f"{action_id}:{mode}:{stage}"] += 1
            self.by_language[language][f"{action_id}:{mode}"] += 1

    def failure(self, kind: str) -> None:
        with self.lock:
            self.failures[kind] += 1

    def snapshot(self, agreement: dict | None = None) -> dict:
        with self.lock:
            n = max(1, len(self.cases))
            cost_usd = self.tokens["input"] / 1e6 * self.price_in + self.tokens["output"] / 1e6 * self.price_out
            snap = {
                "since": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(self.started)),
                "cases": len(self.cases),
                "first_reply_seconds": {"p50": _pct(self.first_reply, 0.5), "p95": _pct(self.first_reply, 0.95), "p99": _pct(self.first_reply, 0.99),
                                        "mean": round(statistics.mean(self.first_reply), 3) if self.first_reply else None, "target": 5},
                "turn_seconds": {"p50": _pct(self.turn_latency, 0.5), "p95": _pct(self.turn_latency, 0.95), "p99": _pct(self.turn_latency, 0.99)},
                "investigation_seconds": {"p50": _pct(self.investigation, 0.5), "p95": _pct(self.investigation, 0.95), "target": 30},
                "handovers": dict(self.handovers), "handovers_by_shift": dict(self.handovers_shift),
                "actions_by_stage": dict(self.actions), "by_language": {k: dict(v) for k, v in self.by_language.items()},
                "tokens": {"input": self.tokens["input"], "output": self.tokens["output"],
                           "per_case": round((self.tokens["input"] + self.tokens["output"]) / n, 1)},
                "model_cost": {"usd_total": round(cost_usd, 4), "myr_per_case": round(cost_usd * self.fx / n, 5),
                               "price_in_per_mtok_usd": self.price_in, "price_out_per_mtok_usd": self.price_out},
                "failures": dict(self.failures), "agreement": agreement or {},
            }
        return snap

    def save(self, agreement: dict | None = None) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.snapshot(agreement), indent=1), encoding="utf-8")
        except OSError:
            pass
