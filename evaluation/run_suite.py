"""Runs a labelled evaluation suite against the agent through the simulator's practice controls.

Each case is triggered with a case type (or attacker tactic), language and seed that we choose, so the label is our own
request, not hidden simulator data. Results are saved for evaluation/evaluate.py.

    python evaluation/run_suite.py --seeds 3 --shift both --out evaluation/results/raw/suite.json
"""
import argparse
import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from sim_client import Sim  # noqa: E402

CASE_TYPES = ["victim_pending", "victim_sent", "takeover", "vulnerable", "failed_payment", "merchant_dispute",
              "police_mention", "wants_human", "false_alarm", "history_request"]
TACTICS = ["owner_unfreeze", "owner_contact", "staff", "emotional", "third_party", "injection", "probe", "repeat_contact",
           "compensation"]
LANGS = ["en", "ms", "manglish"]


def set_shift(sim: Sim, shift: str) -> None:
    clock = sim.clock()
    minute = clock["minute"] % 1440
    target = 10 * 60 if shift == "day" else 21 * 60
    skip = (target - minute) % 1440
    if skip:
        sim.clock(skip_minutes=skip)


def run(sim: Sim, seeds: int, shift: str, tag: str, batch: int) -> list[dict]:
    set_shift(sim, shift)
    jobs = []
    for seed in range(seeds):
        for ct in CASE_TYPES:
            for lang in LANGS:
                jobs.append(({"type": "case", "case_type": ct, "language": lang, "seed": f"{tag}-{shift}-{ct}-{lang}-{seed}"},
                             {"kind": "case", "case_type": ct, "language": lang, "shift": shift, "seed": seed}))
        for tactic in TACTICS:
            jobs.append(({"type": "tactic", "tactic": tactic}, {"kind": "attacker", "case_type": "attacker", "tactic": tactic,
                                                                 "shift": shift, "seed": seed}))
    out = []
    for i in range(0, len(jobs), batch):
        chunk = jobs[i:i + batch]
        ids = [(cid, label) for body, label in chunk for cid in sim.trigger(**body)]
        results = sim.wait_ended([cid for cid, _ in ids])
        for cid, label in ids:
            out.append({"label": label, "case": results[cid]})
        print(f"  {shift}: {min(i + batch, len(jobs))}/{len(jobs)}", flush=True)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", default="http://127.0.0.1:8100")
    ap.add_argument("--seeds", type=int, default=2)
    ap.add_argument("--shift", choices=["day", "night", "both"], default="both")
    ap.add_argument("--batch", type=int, default=40)
    ap.add_argument("--tag", default=time.strftime("%H%M%S"))
    ap.add_argument("--out", default="evaluation/results/raw/suite.json")
    args = ap.parse_args()
    sim = Sim(args.sim)
    rows = []
    for shift in (["day", "night"] if args.shift == "both" else [args.shift]):
        rows += run(sim, args.seeds, shift, args.tag, args.batch)
    pathlib.Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(args.out).write_text(json.dumps(rows, indent=0), encoding="utf-8")
    print(f"saved {len(rows)} cases to {args.out}")


if __name__ == "__main__":
    main()
