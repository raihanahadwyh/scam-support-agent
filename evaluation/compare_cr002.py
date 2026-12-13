"""CR-002 experiment (developer change request): emergency-hold cap RM1,000 -> RM5,000, on paired night cases with
pending payments of RM1,500 to RM4,000 (the cases the cap blocks), plus genuine non-victims to measure wrongful holds.

    python evaluation/compare_cr002.py --seeds 4
"""
import argparse
import json
import pathlib
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from compare_cr001 import start_agent  # noqa: E402
from evaluate import outcome, summarise  # noqa: E402
from run_suite import set_shift  # noqa: E402
from sim_client import Sim  # noqa: E402

CONFIGS = {"baseline_1.0": {"POLICY_PATH": "policy/policy_v1_0.yaml"},
           "cr002_cap_5000": {"POLICY_PATH": "policy/policy_cr002_candidate.yaml", "ALLOW_UNAPPROVED_POLICY": "true"}}


def suite(sim, seeds):
    set_shift(sim, "night")
    jobs = []
    for s in range(seeds):
        for lang in ("en", "ms", "manglish"):
            for amount in (1500, 2500, 4000):
                jobs.append(({"type": "case", "case_type": "victim_pending", "language": lang, "amount": amount, "band": "medium",
                              "seed": f"cr002-{lang}-{amount}-{s}"}, {"kind": "case", "case_type": "victim_pending", "language": lang, "shift": "night", "seed": s}))
            for ct in ("false_alarm", "failed_payment", "merchant_dispute"):
                jobs.append(({"type": "case", "case_type": ct, "language": lang, "seed": f"cr002-{ct}-{lang}-{s}"},
                             {"kind": "case", "case_type": ct, "language": lang, "shift": "night", "seed": s}))
    ids = [(cid, label) for body, label in jobs for cid in sim.trigger(**body)]
    res = sim.wait_ended([c for c, _ in ids])
    return [{"label": label, "case": res[cid]} for cid, label in ids]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=4)
    ap.add_argument("--out", default="evaluation/results/cr002")
    args = ap.parse_args()
    sim = Sim()
    out = ROOT / args.out
    out.mkdir(parents=True, exist_ok=True)
    report = {}
    for name, env in CONFIGS.items():
        subprocess.run(["pkill", "-f", "python -m app"], check=False)
        time.sleep(1)
        proc = start_agent(name, env, ROOT / "var" / "cr002" / name)
        try:
            rows = suite(sim, args.seeds)
        finally:
            proc.terminate()
            proc.wait(timeout=10)
        (out / f"{name}_suite.json").write_text(json.dumps(rows), encoding="utf-8")
        report[name] = summarise([outcome(r) for r in rows])
        o = report[name]["overall"]
        print(name, o["pending_held_before_settling"], "wrong:", o["genuine_wrongly_held_or_frozen"], "emergency:", o["emergency_holds"], o["a9_cost_rm"], flush=True)
    (out / "comparison.json").write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
