"""The six simulator endpoints (docs/interfaces.md) and the operator API with roles."""
import json

from tests.conftest import OPS, Chat


async def test_auth_required_everywhere(client):
    for method, path in [("POST", "/message"), ("GET", "/audit/export"), ("GET", "/audit/verify"), ("GET", "/policy"),
                         ("GET", "/stages"), ("POST", "/kill_switch")]:
        r = await client.request(method, path, headers={"X-Sim-Token": "wrong"}, json={})
        assert r.status_code == 401, path
    r = await client.get("/health", headers={"X-Sim-Token": ""})
    assert r.status_code == 200 and "token" not in r.text.lower()


async def test_message_validation(client):
    r = await client.post("/message", json={"case_id": "C1"})
    assert r.status_code == 400
    r = await client.post("/message", json={"case_id": "../etc", "case_token": "x", "text": "hi"})
    assert r.status_code == 400


async def test_policy_endpoint(client):
    p = (await client.get("/policy")).json()
    assert p["version"] == "1.0" and p["approved_by"] == "Chief Compliance Officer"
    assert p["rules"]["confidence"]["autonomous_action"] == 0.85 and len(p["history"]) >= 2


async def test_stages_endpoint_all_shadow(client):
    s = (await client.get("/stages")).json()
    for a in ("A-03", "A-04", "A-05", "A-06", "A-07", "A-08"):
        assert s[a]["stage"] == "shadow" and "cases" in s[a] and "agreement" in s[a]


async def test_kill_switch_dry_run_and_real(client, agent):
    agent.stages.override("A-04", "approval", "cco", "test")
    r = await client.post("/kill_switch", json={"dry_run": True})
    assert r.json()["ok"] and agent.stages.get_stage("A-04") == "approval"
    r = await client.post("/kill_switch", json={})
    assert r.json() == {"ok": True} and agent.stages.get_stage("A-04") == "shadow"
    actions = [x["action"] for x in agent.audit_log.records("SYSTEM")]
    assert "kill_switch" in actions and "stage_change:A-04" in actions


async def test_audit_export_and_verify(client, chat):
    await chat(case_id="CA").say("I have been cheated, RM300 is gone.")
    await chat(case_id="CB").say("Is this a scam? RM30 pending.")
    all_lines = (await client.get("/audit/export")).text.strip().splitlines()
    ca = (await client.get("/audit/export", params={"case_id": "CA"})).text.strip().splitlines()
    assert ca and all(json.loads(x)["case_id"] == "CA" for x in ca) and len(all_lines) > len(ca)
    assert (await client.get("/audit/verify")).json()["ok"] is True


async def test_ops_roles(client):
    h = lambda role: {"X-Ops-Token": OPS[role]}  # noqa: E731
    assert (await client.get("/ops/metrics")).status_code == 401
    assert (await client.get("/ops/me", headers=h("compliance"))).json()["role"] == "compliance"
    assert (await client.post("/ops/kill_switch", headers=h("compliance"), json={"reason": "not allowed"})).status_code == 403
    r = await client.post("/ops/stages/A-04/override", headers=h("fraud_analyst"), json={"stage": "approval", "reason": "raise it"})
    assert r.status_code == 403                                      # raising autonomy needs the CCO (A7)
    r = await client.post("/ops/stages/A-04/override", headers=h("chief_compliance_officer"), json={"stage": "approval", "reason": "pilot approved"})
    assert r.status_code == 200
    r = await client.post("/ops/stages/A-04/override", headers=h("fraud_analyst"), json={"stage": "shadow", "reason": "lower it now"})
    assert r.status_code == 200
    assert (await client.get("/ops/audit/verify", headers=h("compliance"))).json()["ok"]
    assert (await client.get("/ops/metrics", headers=h("operations_manager"))).status_code == 200
    assert (await client.get("/ops/cases", headers=h("operations_manager"))).status_code == 403


async def test_ops_replay(client, chat):
    c = chat(case_id="CR")
    await c.say("Please stop my RM450 payment, I was told to move it to a safe account. It is pending.")
    await c.say(Chat.verification())
    r = (await client.get("/ops/replay/CR", headers={"X-Ops-Token": OPS["fraud_analyst"]})).json()
    text = " ".join(row["explanation"] for row in r["timeline"])
    assert "Risk score" in text and "Policy engine" in text and "Turn 1" in text
