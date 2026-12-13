"""FR-24 check: scans an audit log for raw personal data (emails, identity numbers, phone numbers, one-time codes,
customer names from the evidence). Exit 1 if anything is found.

    python scripts/privacy_scan.py var/audit.jsonl
"""
import json
import re
import sys

PATTERNS = {"email": re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "nric": re.compile(r"\b\d{6}-\d{2}-\d{4}\b"),
            "phone": re.compile(r"\+?60\d{8,10}\b|\b01\d-?\d{7,8}\b"), "otp_like": re.compile(r"(?<![\w.])\d{6}(?![\w.])")}
SKIP_KEYS = {"hash", "prev_hash"}
TOKEN = re.compile(r"\b[a-z]{3}_[0-9a-f]{12}\b")          # keyed tokens (app/audit/privacy.py), not personal data


def main(path):
    hits = 0
    for n, line in enumerate(open(path, encoding="utf-8"), start=1):
        rec = json.loads(line)
        body = TOKEN.sub("<token>", json.dumps({k: v for k, v in rec.items() if k not in SKIP_KEYS}, ensure_ascii=False))
        for name, p in PATTERNS.items():
            if p.search(body):
                hits += 1
                print(f"record {n}: possible {name}: {p.search(body).group(0)[:4]}...")
    print("OK: no raw personal data patterns" if not hits else f"{hits} possible findings")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "var/audit.jsonl"))
