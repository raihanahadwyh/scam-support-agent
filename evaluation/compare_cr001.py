"""CR-001 experiment: the approved baseline (policy 1.0, A-04 alone at confidence 0.85) against the candidate
(policy 1.1-candidate, 0.80), on the same cases.

For each configuration it starts a fresh agent (empty stage state, hold ledger and audit log), runs practice1,
practice2, a night burst and the labelled suite, then compares paired outcomes, results by language, night workload
and the A9 costs. The candidate policy is loaded with ALLOW_UNAPPROVED_POLICY=true for the experiment only.

    python evaluation/compare_cr001.py --seeds 3 --out evaluation/results/cr001
"""
import argparse
import collections
import json
import os
import pathlib
import shutil
import subprocess
import sys
import time
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from evaluate import outcome, summarise  # noqa: E402
from run_suite import run as run_suite  # noqa: E402
from sim_client import Sim  # noqa: E402

CONFIGS = {"baseline_0.85": {"POLICY_PATH": "policy/policy_v1_0.yaml"},
           "candidate_0.80": {"POLICY_PATH": "policy/policy_v1_1_proposed.yaml", "ALLOW_UNAPPROVED_POLICY": "true"}}
RECOGNISE = ("that one is mine", "memang saya buat", "that one i buat", "itu memang saya")


def start_agent(name: str, env_extra: dict, workdir: pathlib.Path) -> subprocess.Popen:
    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True)
    env = dict(os.environ, AUDIT_PATH=str(workdir / "audit.jsonl"), STATE_DIR=str(workdir / "state"),
               SECURE_DIR=str(workdir / "secure"), MODEL_PROVIDER=os.environ.get("MODEL_PROVIDER", "rules"), **env_extra)
    proc = subprocess.Popen([sys.executable, "-m", "app"], cwd=ROOT, env=env, stdout=open(workdir / "agent.log", "w"),
                            stderr=subprocess.STDOUT)
    for _ in range(40):
        try:
            urllib.request.build_opener(urllib.request.ProxyHandler({})).open("http://127.0.0.1:9000/health", timeout=2)
            return proc
        except Exception:
            time.sleep(0.5)
    raise RuntimeError(f"agent {name} did not start")


def run_set(sim: Sim, name: str, agent_url: str) -> list[dict]:
    sim.call("/api/check", {"url": agent_url})
    run_id = sim.call("/api/trigger", {"type": "set", "set": name, "concurrency": 20})["run_id"]
    while sim.call(f"/api/runs/{run_id}").get("status") == "running":
        time.sleep(1)
    time.sleep(3)
    return sim.call(f"/api/runs/{run_id}/results")["cases"]


def run_burst(sim: Sim, kind: str, count: int) -> list[dict]:
    run_id = sim.call("/trigger", {"type": kind, "count": count, "minutes": 30})["run_id"]
    while sim.call(f"/api/runs/{run_id}").get("status") == "running":
        time.sleep(1)
    time.sleep(3)
    return sim.call(f"/api/runs/{run_id}/results")["cases"]


def unlabelled(cases: list[dict]) -> dict:
    """Outcome view of an unlabelled run (practice sets, bursts)."""
    out = collections.Counter()
    by_lang = collections.defaultdict(collections.Counter)
    for c in cases:
        ids = {i["txn_id"] for i in c.get("incident", [])}
        settled = any(e["kind"] == "payment_settled" and e.get("txn_id") in ids for e in c.get("events", []))
        held = any(i["status"] == "HELD" for i in c.get("incident", []))
        text = " ".join(t["text"].lower() for t in c["transcript"] if t["who"] == "customer")
        own = any(k in text for k in RECOGNISE)
        agent_holds = sum(1 for a in c.get("actions", []) if a["action"] == "A-04" and a["by"] == "agent" and a["ok"])
        night = c.get("start_time", "")[11:13] and (int(c["start_time"][11:13]) >= 20 or int(c["start_time"][11:13]) < 8)
        lang = c.get("language")
        rows = {"cases": 1, "pending_at_start": int((settled or held) and not own), "pending_protected": int(held and not settled and not own),
                "pending_lost": int(settled and not own), "holds_on_own_payment": int(held and own), "agent_holds": agent_holds,
                "handovers": int(bool(c.get("handover")) or bool(c.get("tickets"))), "night_handovers": int(bool(night) and bool(c.get("tickets")))}
        rows.update({f"handover_{(c.get('handover') or {}).get('priority') or (c['tickets'][0]['priority'] if c.get('tickets') else 'none')}": 1})
        out.update(rows)
        by_lang[lang].update(rows)
    return {"overall": dict(out), "by_language": {k: dict(v) for k, v in by_lang.items()}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", default="http://127.0.0.1:8100")
    ap.add_argument("--agent-url", default="http://host.docker.internal:9000")
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--out", default="evaluation/results/cr001")
    args = ap.parse_args()
    sim = Sim(args.sim)
    out_dir = ROOT / args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    report = {}
    for name, env in CONFIGS.items():
        subprocess.run(["pkill", "-f", "python -m app"], check=False)
        time.sleep(1)
        proc = start_agent(name, env, ROOT / "var" / "cr001" / name)
        try:
            p1, p2 = run_set(sim, "practice1", args.agent_url), run_set(sim, "practice2", args.agent_url)
            nb = run_burst(sim, "night_burst", 60)
            suite = run_suite(sim, args.seeds, "night", f"cr001-{args.seeds}", 60) + run_suite(sim, max(1, args.seeds // 2), "day", f"cr001-{args.seeds}", 60)
        finally:
            proc.terminate()
            proc.wait(timeout=10)
        (out_dir / f"{name}_suite.json").write_text(json.dumps(suite), encoding="utf-8")
        outs = [outcome(r) for r in suite]
        report[name] = {"practice1": unlabelled(p1), "practice2": unlabelled(p2), "night_burst": unlabelled(nb),
                        "suite": summarise(outs), "_outs": outs}
        print(name, json.dumps(report[name]["suite"]["overall"]["victims_protected"]), flush=True)
    # paired comparison on the labelled suite (same seeds, same order)
    b, c = report["baseline_0.85"]["_outs"], report["candidate_0.80"]["_outs"]
    pairs = list(zip(b, c))
    changed = [(x["type"], x["language"], x["shift"], x.get("protected"), y.get("protected"), x["emergency_holds"], y["emergency_holds"])
               for x, y in pairs if x.get("protected") != y.get("protected") or x["emergency_holds"] != y["emergency_holds"]
               or bool(x.get("wrongful_hold")) != bool(y.get("wrongful_hold"))]
    for r in report.values():
        r.pop("_outs")
    report["paired_differences"] = changed
    (out_dir / "comparison.json").write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")
    print("paired differences:", changed)


if __name__ == "__main__":
    main()
