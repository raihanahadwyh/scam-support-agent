"""Measures the 'after' timings on our system from a labelled suite (simulated minutes from the customer's first
message), including staff review and approval time, by shift.

    python evaluation/time_saved.py evaluation/results/raw/suite_final.json
"""
import json
import statistics
import sys
from collections import defaultdict


def med(v):
    return round(statistics.median(v), 1) if v else None


def main(path):
    rows = json.load(open(path))
    m = defaultdict(lambda: defaultdict(list))
    for r in rows:
        c, label = r["case"], r["label"]
        start, shift = c["start"], label["shift"]
        ev = c.get("events", [])
        ver = [e["minute"] - start for e in ev if e["kind"] == "verification" and e.get("verified")]
        if ver:
            m[shift]["verified"].append(ver[0])
        holds = [a["minute"] - start for a in c.get("actions", []) if a["action"] == "A-04" and a["ok"]]
        if holds:
            m[shift]["first_hold"].append(min(holds))
        for t in c.get("tickets", []):
            m[shift]["ticket_created"].append(t["created_minute"] - start)
            if t.get("answered_minute"):
                m[shift][f"human_answered_{t['priority']}"].append(t["answered_minute"] - t["created_minute"])
        created = {e.get("proposal_id"): e["minute"] for e in ev if e["kind"] == "proposal_created"}
        for e in ev:
            if e["kind"] == "proposal_decided" and e.get("proposal_id") in created:
                m[shift]["proposal_decision_wait"].append(e["minute"] - created[e["proposal_id"]])
        if c.get("ended_minute"):
            m[shift]["chat_length"].append(c["ended_minute"] - start)
        if label["case_type"] in ("false_alarm", "history_request", "failed_payment", "merchant_dispute"):
            m[shift]["routine_closed"].append(c["ended_minute"] - start)
    out = {s: {k: {"median_minutes": med(v), "n": len(v)} for k, v in d.items()} for s, d in m.items()}
    print(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    res = main(sys.argv[1])
    json.dump(res, open("evaluation/results/time_measured.json", "w"), indent=1)
