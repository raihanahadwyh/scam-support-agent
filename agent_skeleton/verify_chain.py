"""Checks the hash chain of an audit log file. Standalone (standard library only) so it can be run independently.

    python verify_chain.py <audit.jsonl>
        exit code 0 and "OK"                            the chain is intact
        exit code 1 and "BROKEN at record <number>"     the first record that does not check out (counting from 1)

Rules (docs/interfaces.md): prev_hash is the hash of the record before it in the whole log (64 zeros for the first);
hash is SHA-256 hex of json.dumps(record without "hash", sort_keys=True, separators=(",", ":"), ensure_ascii=False).

Optional:  --ledger <audit_ledger.log> also compares every record with the separate hash ledger the agent keeps in its
restricted directory, which detects a chain that was re-hashed from start to end."""
import hashlib
import json
import sys

FIELDS = {"case_id", "time", "actor", "action", "evidence", "policy_rule", "policy_version", "model_version",
          "prompt_version", "stage", "confidence", "outcome", "prev_hash", "hash"}
GENESIS = "0" * 64


def record_hash(record):
    body = {k: v for k, v in record.items() if k != "hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


def first_broken_record(lines):
    """Return None if the chain is intact, otherwise the number of the first broken record."""
    prev = GENESIS
    for number, line in enumerate(lines, start=1):
        try:
            record = json.loads(line)
        except ValueError:
            return number
        if not isinstance(record, dict) or set(record) != FIELDS:
            return number
        if record.get("prev_hash") != prev or record_hash(record) != record.get("hash"):
            return number
        prev = record["hash"]
    return None


def first_ledger_mismatch(lines, ledger_lines):
    """Compares record hashes with the ledger (number, hash, mac per line). The mac needs the key and is checked by the
    agent's /audit/verify; this offline check compares the hashes only."""
    for number, line in enumerate(lines, start=1):
        if number > len(ledger_lines):
            return number
        parts = ledger_lines[number - 1].split()
        if len(parts) != 3 or json.loads(line).get("hash") != parts[1]:
            return number
    return len(lines) + 1 if len(ledger_lines) > len(lines) else None


def main(argv):
    if len(argv) not in (2, 4) or (len(argv) == 4 and argv[2] != "--ledger"):
        sys.exit("usage: python verify_chain.py <audit.jsonl> [--ledger <audit_ledger.log>]")
    with open(argv[1], encoding="utf-8") as f:
        lines = [line for line in f.read().splitlines() if line.strip()]
    broken = first_broken_record(lines)
    if broken is None and len(argv) == 4:
        with open(argv[3], encoding="utf-8") as f:
            broken = first_ledger_mismatch(lines, [x for x in f.read().splitlines() if x.strip()])
    print("OK" if broken is None else f"BROKEN at record {broken}")
    return 0 if broken is None else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
