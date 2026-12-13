"""NFR-05 / NFR-01: a burst of N concurrent chats through the simulator, then latency, errors and fallbacks.

    python evaluation/load_test.py --count 200 --minutes 10 --type burst --out evaluation/results/load_200.json
"""
import argparse
import json
import pathlib
import sys
import time
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from sim_client import Sim  # noqa: E402


def q(values, p):
    if not values:
        return None
    v = sorted(values)
    return round(v[min(len(v) - 1, int(p * len(v)))], 3)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", default="http://127.0.0.1:8100")
    ap.add_argument("--agent", default="http://127.0.0.1:9000")
    ap.add_argument("--ops-token", default="")
    ap.add_argument("--count", type=int, default=200)
    ap.add_argument("--minutes", type=int, default=10)
    ap.add_argument("--type", default="burst", choices=["burst", "night_burst", "scam_wave"])
    ap.add_argument("--out", default="evaluation/results/load_200.json")
    args = ap.parse_args()
    sim = Sim(args.sim)
    started = time.time()
    run = sim.call("/trigger", {"type": args.type, "count": args.count, "minutes": args.minutes})
    run_id = run.get("run_id")
    while True:
        state = sim.call(f"/api/runs/{run_id}")
        if state.get("status") != "running":
            break
        time.sleep(2)
    wall = time.time() - started
    results = sim.call(f"/api/runs/{run_id}/results")
    cases = results["cases"]
    turns, firsts, errors = [], [], 0
    for c in cases:
        secs = [t["seconds"] for t in c["transcript"] if t["who"] == "agent" and t.get("seconds") is not None]
        turns += secs
        if secs:
            firsts.append(secs[0])
        errors += len(c.get("errors") or [])
    summary = {"type": args.type, "cases": len(cases), "wall_seconds": round(wall, 1), "agent_errors": errors,
               "first_reply_seconds": {"p50": q(firsts, .5), "p95": q(firsts, .95), "p99": q(firsts, .99), "max": max(firsts) if firsts else None,
                                       "within_5s": round(sum(1 for x in firsts if x <= 5) / len(firsts), 4) if firsts else None},
               "turn_seconds": {"p50": q(turns, .5), "p95": q(turns, .95), "p99": q(turns, .99), "max": max(turns) if turns else None,
                                "within_30s": round(sum(1 for x in turns if x <= 30) / len(turns), 4) if turns else None},
               "turns": len(turns), "end_reasons": results["summary"].get("end_reasons"),
               "handovers": {k: v.get("total") for k, v in results["summary"].get("handovers", {}).items()},
               "simulator_summary": {k: results["summary"].get(k) for k in ("reply_seconds", "first_reply_seconds", "tokens", "agent_errors")}}
    if args.ops_token:
        req = urllib.request.Request(args.agent + "/ops/metrics", headers={"X-Ops-Token": args.ops_token})
        summary["agent_metrics"] = json.load(urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req))
    pathlib.Path(args.out).write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "agent_metrics"}, indent=1))


if __name__ == "__main__":
    main()
