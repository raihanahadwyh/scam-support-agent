"""Audit hash chain, tamper detection (edit, remove, reorder, re-hash), privacy scrubbing, replay, stages."""
import json
import subprocess
import sys

import pytest

from app.audit.chain import GENESIS, AuditError, AuditLog, first_broken_record, record_hash
from app.audit.privacy import Tokeniser, contains_personal_data, redact_text
from app.audit.replay import explain, timeline
from app.config import ROOT
from app.policy.loader import load_policy
from app.policy.stages import StageManager


def fill(log, n=6):
    for i in range(n):
        log.append(case_id=f"C{i % 2}", time=f"2026-12-07T09:0{i}", actor="agent", action="test", evidence={"i": i},
                   policy_rule="A1", policy_version="1.0", model_version="m", prompt_version="p", stage="shadow",
                   confidence=0.9, outcome="ok")


@pytest.fixture
def log(tmp_path):
    a = AuditLog(tmp_path / "audit.jsonl", tmp_path / "secure", fsync=False)
    fill(a)
    return a


def write_lines(log, lines):
    log.path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_chain_format(log):
    lines = log.lines()
    first = json.loads(lines[0])
    assert first["prev_hash"] == GENESIS
    assert set(first) == {"case_id", "time", "actor", "action", "evidence", "policy_rule", "policy_version", "model_version",
                          "prompt_version", "stage", "confidence", "outcome", "prev_hash", "hash"}
    body = {k: v for k, v in first.items() if k != "hash"}
    import hashlib
    assert first["hash"] == hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
    for a, b in zip(lines, lines[1:]):
        assert json.loads(b)["prev_hash"] == json.loads(a)["hash"]
    assert first_broken_record(lines) is None and log.verify()["ok"]


def test_prev_hash_spans_whole_log_not_case(log):
    c1 = log.records("C1")
    assert c1[0]["prev_hash"] == log.records()[0]["hash"]          # previous record in the whole file


def test_edit_detected(log):
    lines = log.lines()
    rec = json.loads(lines[2]); rec["outcome"] = "changed"
    lines[2] = json.dumps(rec)
    write_lines(log, lines)
    assert first_broken_record(lines) == 3 and log.verify()["first_broken_record"] == 3


def test_remove_detected(log):
    lines = log.lines(); del lines[3]
    write_lines(log, lines)
    assert first_broken_record(lines) == 4 and not log.verify()["ok"]


def test_reorder_detected(log):
    lines = log.lines(); lines[1], lines[2] = lines[2], lines[1]
    write_lines(log, lines)
    assert first_broken_record(lines) == 2


def test_rehash_one_record_detected(log):
    lines = log.lines()
    rec = json.loads(lines[2]); rec["outcome"] = "changed"; rec["hash"] = record_hash(rec)
    lines[2] = json.dumps(rec)
    write_lines(log, lines)
    assert first_broken_record(lines) == 4                         # the next record no longer links


def test_full_rehash_detected_by_ledger(log):
    lines, prev, out = log.lines(), GENESIS, []
    for i, line in enumerate(lines):
        rec = json.loads(line)
        if i == 2:
            rec["outcome"] = "forged"
        rec["prev_hash"] = prev; rec["hash"] = record_hash(rec); prev = rec["hash"]
        out.append(json.dumps(rec))
    write_lines(log, out)
    assert first_broken_record(out) is None                         # a plain chain cannot see it
    v = log.verify()
    assert v == {"ok": False, "first_broken_record": 3, "records": 6, "check": "ledger"}


def test_truncation_detected_by_ledger(log):
    lines = log.lines()[:-2]
    write_lines(log, lines)
    assert first_broken_record(lines) is None and log.verify()["first_broken_record"] == 5


def test_corrupt_json_and_empty(tmp_path):
    assert first_broken_record([]) is None
    assert first_broken_record(["{not json"]) == 1


def test_cli_contract(log, tmp_path):
    ok = subprocess.run([sys.executable, str(ROOT / "verify_chain.py"), str(log.path)], capture_output=True, text=True)
    assert ok.returncode == 0 and ok.stdout.strip() == "OK"
    lines = log.lines(); lines[4] = lines[4].replace('"ok"', '"OK!"')
    write_lines(log, lines)
    bad = subprocess.run([sys.executable, str(ROOT / "verify_chain.py"), str(log.path)], capture_output=True, text=True)
    assert bad.returncode == 1 and bad.stdout.strip() == "BROKEN at record 5"


def test_write_failure_raises(log):
    log.fault_injected = True
    with pytest.raises(AuditError):
        fill(log, 1)


def test_restart_continues_chain(tmp_path, log):
    again = AuditLog(log.path, tmp_path / "secure", fsync=False)
    fill(again, 2)
    assert again.verify()["ok"] and again.count == 8


def test_tokeniser_scrub(tmp_path):
    tok = Tokeniser(tmp_path / "secure")
    ev = tok.scrub({"txn_id": "TX123", "otp": "714424", "answers": {"email": "a@b.example"}, "note": "call 012-3456789 or a@b.example code 714424",
                    "payee_name": "Amirul b.", "nested": [{"payee_id": "P1"}]})
    s = json.dumps(ev)
    assert "TX123" not in s and "714424" not in s and "a@b.example" not in s and "Amirul" not in s and "P1\"" not in s
    assert ev["txn_id"].startswith("txn_") and ev["txn_id"] == tok.token("txn_id", "TX123")
    assert contains_personal_data(s) == []
    reid = (tmp_path / "secure" / "reid_map.jsonl").read_text()
    assert "TX123" in reid                                          # the key to re-identify lives apart
    assert redact_text("my IC 900101-14-5678") == "my IC [id-number]"


def test_replay_explains(log):
    rows = timeline(log.records("C0"))
    assert rows and all(r["explanation"] for r in rows)
    assert "freeze" in explain({"action": "policy_check", "evidence": {"action_id": "A-05", "mode": "propose", "reason": "x"},
                                "policy_rule": "A3-A05", "stage": "shadow", "confidence": 0.9})


# --- stages ---------------------------------------------------------------------------------------------------------
@pytest.fixture
def stages(tmp_path):
    policy = load_policy(ROOT / "policy/policy_v1_0.yaml")
    audit = AuditLog(tmp_path / "a.jsonl", tmp_path / "s", fsync=False)
    calls = []

    def write(**kw):
        calls.append(kw)
        return audit.append(policy_version="1.0", model_version="-", prompt_version="-", confidence=None, time="t", **kw)
    m = StageManager(tmp_path / "stages.json", policy, write)
    m.calls = calls
    return m


def feed(m, action, n, agree=True, critical=False, start=0):
    change = None
    for i in range(n):
        change = m.record_decision(action, f"C{i}", f"P-{action}-{start + i}", agree, critical) or change
    return change


def test_all_start_shadow(stages):
    rep = stages.report()
    assert all(rep[a]["stage"] == "shadow" for a in ("A-03", "A-04", "A-05", "A-06", "A-07", "A-08"))
    assert rep["A-01"]["stage"] == "autonomous" and rep["A-09"]["allowed"] is False


def test_no_promotion_below_200(stages):
    feed(stages, "A-04", 199)
    assert stages.get_stage("A-04") == "shadow"
    assert stages.record_decision("A-04", "Cx", "P-A-04-199", True)["to"] == "approval"


def test_promotion_needs_95_percent_and_no_critical(stages):
    feed(stages, "A-04", 189); feed(stages, "A-04", 11, agree=False, start=500)    # 94.5%
    assert stages.get_stage("A-04") == "shadow"
    feed(stages, "A-03", 190); feed(stages, "A-03", 10, agree=False, start=500)    # exactly 95%
    assert stages.get_stage("A-03") == "approval"
    feed(stages, "A-05", 199); feed(stages, "A-05", 1, agree=False, critical=True, start=500)
    assert stages.get_stage("A-05") == "shadow"


def test_max_stage_caps(stages):
    feed(stages, "A-06", 400)
    assert stages.get_stage("A-06") == "shadow"                    # human only
    feed(stages, "A-05", 600)
    assert stages.get_stage("A-05") == "approval"                  # approval at most


def test_demotion(stages):
    feed(stages, "A-04", 200)
    assert stages.get_stage("A-04") == "approval"
    feed(stages, "A-04", 96, start=1000); feed(stages, "A-04", 4, agree=False, start=2000)   # 4% errors at approval
    assert stages.get_stage("A-04") == "shadow"
    feed(stages, "A-03", 200)
    stages.record_decision("A-03", "Cy", "crit", False, critical=True)
    assert stages.get_stage("A-03") == "shadow"


def test_demotion_exactly_3_percent_keeps_stage(stages):
    feed(stages, "A-04", 200)
    feed(stages, "A-04", 97, start=1000); feed(stages, "A-04", 3, agree=False, start=2000)
    assert stages.get_stage("A-04") == "approval"


def test_override_and_kill_switch(stages):
    stages.override("A-04", "autonomous", "fraud_analyst", "pilot approved by CCO")
    assert stages.get_stage("A-04") == "autonomous"
    with pytest.raises(ValueError):
        stages.override("A-05", "autonomous", "fraud_analyst", "x")
    with pytest.raises(ValueError):
        stages.override("A-08", "approval", "fraud_analyst", "x")
    assert stages.kill_switch("x", "y", dry_run=True) == {"ok": True, "dry_run": True}
    assert stages.get_stage("A-04") == "autonomous"
    stages.kill_switch("fraud_analyst", "incident")
    assert stages.get_stage("A-04") == "shadow" and stages.kill_switch_active
    stages.kill_switch("fraud_analyst", "again")                   # idempotent
    with pytest.raises(ValueError):
        stages.override("A-04", "approval", "fraud_analyst", "too early")
    actions = [c["action"] for c in stages.calls]
    assert "stage_change:A-04" in actions and actions.count("kill_switch") == 2


def test_persisted(stages, tmp_path):
    stages.override("A-03", "approval", "fraud_analyst", "test")
    again = StageManager(stages.path, stages.policy)
    assert again.get_stage("A-03") == "approval"
