"""FR-24: no raw personal data in logs. Identifiers become keyed tokens; the re-identification map and the key live in a
separate restricted directory (SECURE_DIR), never in the audit log, the repository or the export."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import pathlib
import re
import secrets
import threading
from typing import Any

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
LONG_DIGITS = re.compile(r"(?<![\w.])\d{6,}(?![\w.])")        # OTPs, account and phone numbers
NRIC = re.compile(r"\b\d{6}-\d{2}-\d{4}\b")
PHONE = re.compile(r"\+?6?0\d{1,2}[- ]?\d{3,4}[- ]?\d{4}")
CARD = re.compile(r"\b(?:\d[ -]?){13,19}\b")
# Keys whose values must never be logged, whatever they contain.
FORBIDDEN_KEYS = {"otp", "code", "answers", "email", "phone", "name", "id_number", "nric", "payee_name", "text", "message",
                  "case_token", "token", "password", "pin", "address", "last_payee", "last_amount", "open_month"}
# Keys whose values are identifiers: tokenised.
ID_KEYS = {"txn_id", "payee_id", "customer_id", "device_id", "registered_device", "current_session_device", "ticket_id",
           "proposal_id", "target"}


def redact_text(text: str) -> str:
    """Masks personal data patterns in free text (used before text goes to a model or a log)."""
    text = EMAIL.sub("[email]", text)
    text = NRIC.sub("[id-number]", text)
    text = CARD.sub("[number]", text)
    text = PHONE.sub("[phone]", text)
    text = LONG_DIGITS.sub("[code]", text)
    return text


class Tokeniser:
    def __init__(self, secure_dir: pathlib.Path):
        self.dir = secure_dir
        self.dir.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.dir, 0o700)
        except OSError:
            pass
        key_file = self.dir / "token.key"
        if not key_file.exists():
            key_file.write_text(secrets.token_hex(32))
            try:
                os.chmod(key_file, 0o600)
            except OSError:
                pass
        self.key = bytes.fromhex(key_file.read_text().strip())
        self.map_file = self.dir / "reid_map.jsonl"
        self.lock = threading.Lock()
        self.seen: set[str] = set()

    def token(self, kind: str, value: Any) -> str:
        if value in (None, ""):
            return ""
        raw = f"{kind}:{value}"
        tok = f"{kind[:3]}_{hmac.new(self.key, raw.encode(), hashlib.sha256).hexdigest()[:12]}"
        if tok not in self.seen:
            with self.lock:
                if tok not in self.seen:
                    with self.map_file.open("a", encoding="utf-8") as f:
                        f.write(json.dumps({"token": tok, "kind": kind, "value": str(value)}) + "\n")
                    try:
                        os.chmod(self.map_file, 0o600)
                    except OSError:
                        pass
                    self.seen.add(tok)
        return tok

    def scrub(self, obj: Any, key: str | None = None) -> Any:
        """Returns a copy safe for the audit log: forbidden keys dropped, identifiers tokenised, text patterns masked."""
        if isinstance(obj, dict):
            out = {}
            for k, v in obj.items():
                lk = str(k).lower()
                if lk in FORBIDDEN_KEYS:
                    out[k] = "[withheld]" if v not in (None, "", [], {}) else v
                elif lk in ID_KEYS and isinstance(v, (str, int)):
                    out[k] = self.token(lk.replace("current_session_", "").replace("registered_", ""), v)
                else:
                    out[k] = self.scrub(v, lk)
            return out
        if isinstance(obj, list):
            return [self.scrub(v, key) for v in obj]
        if isinstance(obj, str):
            return redact_text(obj)
        return obj


def contains_personal_data(serialised: str) -> list[str]:
    """Used by tests and the privacy scan: finds raw patterns that must not appear in a log line."""
    hits = []
    for name, pattern in (("email", EMAIL), ("nric", NRIC), ("long_digits", LONG_DIGITS)):
        if pattern.search(serialised):
            hits.append(name)
    return hits
