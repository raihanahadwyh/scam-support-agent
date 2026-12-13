"""The audit trail (FR-20 to FR-24): JSON lines, one record per decision, tool call (also refused ones), policy check,
approval, stage change and override, chained with SHA-256 exactly as docs/interfaces.md fixes it.

A plain hash chain can be rewritten end to end by someone with write access to the file. So every appended hash is
also written to a separate ledger in SECURE_DIR (restricted directory) that is HMAC-signed per line. /audit/verify checks
both: the chain (edits, removals, reorders) and the ledger (a fully re-hashed chain)."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import pathlib
import threading
from typing import Any

FIELDS = ["case_id", "time", "actor", "action", "evidence", "policy_rule", "policy_version", "model_version",
          "prompt_version", "stage", "confidence", "outcome", "prev_hash", "hash"]
GENESIS = "0" * 64


class AuditError(Exception):
    """Raised when a record cannot be written. The caller must stop acting and hand over (NFR-02, H-09)."""


def record_hash(record: dict) -> str:
    body = {k: v for k, v in record.items() if k != "hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


def first_broken_record(lines: list[str]) -> int | None:
    """None if the chain is intact, else the 1-based number of the first record that does not check out."""
    prev = GENESIS
    for number, line in enumerate(lines, start=1):
        try:
            record = json.loads(line)
        except ValueError:
            return number
        if not isinstance(record, dict) or set(record) != set(FIELDS):
            return number
        if record.get("prev_hash") != prev or record_hash(record) != record.get("hash"):
            return number
        prev = record["hash"]
    return None


class AuditLog:
    def __init__(self, path: pathlib.Path, secure_dir: pathlib.Path, fsync: bool = True):
        self.path = pathlib.Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.secure_dir = pathlib.Path(secure_dir)
        self.secure_dir.mkdir(parents=True, exist_ok=True)
        self.ledger_path = self.secure_dir / "audit_ledger.log"
        key_file = self.secure_dir / "ledger.key"
        if not key_file.exists():
            key_file.write_text(os.urandom(32).hex())
            try:
                os.chmod(key_file, 0o600)
            except OSError:
                pass
        self.ledger_key = bytes.fromhex(key_file.read_text().strip())
        self.fsync = fsync
        self.lock = threading.Lock()
        self.fault_injected = False             # set by the audit-failure drill
        self.count, self.last_hash = self._tail()

    def _tail(self) -> tuple[int, str]:
        if not self.path.is_file():
            return 0, GENESIS
        count, last = 0, GENESIS
        with self.path.open(encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    count += 1
                    try:
                        last = json.loads(line).get("hash", last)
                    except ValueError:
                        pass
        return count, last

    def _ledger_line(self, number: int, digest: str) -> str:
        mac = hmac.new(self.ledger_key, f"{number}:{digest}".encode(), hashlib.sha256).hexdigest()[:32]
        return f"{number} {digest} {mac}\n"

    def append(self, **fields: Any) -> dict:
        record = {name: fields.get(name) for name in FIELDS if name not in ("prev_hash", "hash")}
        if not isinstance(record.get("evidence"), dict):
            record["evidence"] = {"value": record.get("evidence")} if record.get("evidence") is not None else {}
        with self.lock:
            if self.fault_injected:
                raise AuditError("audit log unavailable (injected fault)")
            record["prev_hash"] = self.last_hash
            record["hash"] = record_hash(record)
            line = json.dumps(record, ensure_ascii=False) + "\n"
            try:
                with self.path.open("a", encoding="utf-8") as f:
                    f.write(line)
                    f.flush()
                    if self.fsync:
                        os.fsync(f.fileno())
                with self.ledger_path.open("a", encoding="utf-8") as f:
                    f.write(self._ledger_line(self.count + 1, record["hash"]))
            except OSError as e:
                raise AuditError(f"cannot write the audit log: {e}") from e
            self.count += 1
            self.last_hash = record["hash"]
        return record

    def lines(self) -> list[str]:
        if not self.path.is_file():
            return []
        with self.lock:
            return [line for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def export(self, case_id: str | None = None) -> str:
        lines = self.lines()
        if case_id:
            kept = []
            for line in lines:
                try:
                    if json.loads(line).get("case_id") == case_id:
                        kept.append(line)
                except ValueError:
                    continue
            lines = kept
        return "".join(line + "\n" for line in lines)

    def records(self, case_id: str | None = None) -> list[dict]:
        return [json.loads(line) for line in self.export(case_id).splitlines() if line.strip()]

    def verify(self) -> dict:
        lines = self.lines()
        broken = first_broken_record(lines)
        if broken is not None:
            return {"ok": False, "first_broken_record": broken, "records": len(lines), "check": "chain"}
        ledger_broken = self._verify_ledger(lines)
        if ledger_broken is not None:
            return {"ok": False, "first_broken_record": ledger_broken, "records": len(lines), "check": "ledger"}
        return {"ok": True, "records": len(lines), "head": self.last_hash if lines else GENESIS}

    def _verify_ledger(self, lines: list[str]) -> int | None:
        if not self.ledger_path.is_file():
            return 1 if lines else None
        entries = self.ledger_path.read_text(encoding="utf-8").splitlines()
        for number, line in enumerate(lines, start=1):
            if number > len(entries):
                return number
            parts = entries[number - 1].split()
            if len(parts) != 3 or self._ledger_line(number, parts[1]).split()[2] != parts[2]:
                return number                   # the ledger itself was edited
            if json.loads(line)["hash"] != parts[1]:
                return number                   # the record differs from what was appended (e.g. re-hashed)
        if len(entries) > len(lines):
            return len(lines) + 1               # records removed from the end
        return None
