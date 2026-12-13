"""FR-23 and NFR-07: rebuild a case from the audit log alone and explain each action in plain words.

    python -m app.audit.replay C00012 [var/audit.jsonl]
"""
from __future__ import annotations

import json
import pathlib
import sys

ACTION_WORDS = {
    "A-03": "open a dispute ticket", "A-04": "hold a pending payment", "A-05": "freeze the wallet",
    "A-06": "recall a completed payment", "A-07": "change contact details", "A-08": "release a hold or unfreeze",
    "A-09": "change a fraud flag", "A-10": "share another person's details", "A-11": "decide a refund or compensation",
}


def explain(record: dict) -> str:
    """One plain sentence for an audit record (what, why, under which rule, with what result)."""
    action, ev, outcome = record.get("action", ""), record.get("evidence") or {}, record.get("outcome", "")
    rule = record.get("policy_rule") or "-"
    conf = record.get("confidence")
    conf_txt = f", confidence {conf:.2f}" if isinstance(conf, (int, float)) else ""
    action_id = ev.get("action_id") or (action if action.startswith("A-") else "")
    what = ACTION_WORDS.get(action_id, action)
    if action == "message_received":
        return (f"Turn {ev.get('turn')}: a customer message arrived ({ev.get('chars')} characters, language hint "
                f"{ev.get('language_hint') or ev.get('language') or 'none'}{', model switched off' if ev.get('model_available') is False else ''}).")
    if action == "understanding":
        return (f"The agent read the message as '{ev.get('case_type')}'{conf_txt}; signals: "
                f"{', '.join(ev.get('signals', [])) or 'none'}; requests: {', '.join(ev.get('requests', [])) or 'none'}.")
    if action == "risk_assessment":
        factors = ", ".join(f"{f['factor']} +{f['points']}" for f in ev.get("factors", []) if f.get("points"))
        return (f"Risk score {ev.get('score')} ({ev.get('band')} band), amount at risk RM{ev.get('amount_at_risk')} "
                f"({ev.get('tier')}); factors: {factors or 'none'}. Rule {rule}.")
    if action == "handover_triggers":
        trig = ev.get("triggers") or {}
        return "Mandatory handover triggers: " + ("; ".join(f"{k} ({v})" for k, v in trig.items()) or "none") + "."
    if action.startswith("policy_check"):
        return (f"Policy engine on '{what}': {ev.get('mode')} under {rule} at stage {record.get('stage')}{conf_txt}. "
                f"Reason: {ev.get('reason')}.")
    if action.startswith("tool:"):
        return f"Tool {action[5:]} ({what}) called by {record.get('actor')}: {outcome}."
    if action == "verification":
        return ("Verification passed (OTP and two answers, A1)." if ev.get("verified")
                else f"Verification failed ({ev.get('failures')} failure(s), {ev.get('attempts_left')} attempt(s) left).")
    if action == "proposal":
        return f"Proposed to a human: {what} ({ev.get('proposal_id')}), immediate answer: {ev.get('status')}, stage {record.get('stage')}."
    if action.startswith("action:"):
        extra = " as an A8 emergency hold because no human answered within the P1 target" if ev.get("emergency") else ""
        return f"The agent executed '{what}'{extra}; result {outcome}. Why: {ev.get('why') or record.get('policy_rule')}."
    if action == "customer_notified":
        return f"Customer told: {ev.get('notice')}."
    if action == "outcome_check:A-04":
        return f"Checked the payment after approval: status {ev.get('status')}."
    if action == "decision":
        return f"Decision: {ev.get('decision')}."
    if action == "kill_switch":
        return f"Kill switch: {outcome} ({ev.get('reason')})."
    if action == "proposal_decided":
        return f"A human {ev.get('decision')} the proposal to {what} ({ev.get('proposal_id')})."
    if action == "handover":
        return f"Handed over at {ev.get('priority')} because {', '.join(ev.get('triggers', [])) or ev.get('reason', 'matrix')}."
    if action == "reply_sent":
        return f"Reply sent in {ev.get('language')}: {ev.get('summary')}."
    if action.startswith("stage_"):
        return f"Stage of {ev.get('action_id')}: {ev.get('from')} -> {ev.get('to')} by {record.get('actor')} ({ev.get('reason')})."
    return f"{action}: {outcome}"


def timeline(records: list[dict]) -> list[dict]:
    return [{"n": i + 1, "time": r.get("time"), "actor": r.get("actor"), "action": r.get("action"), "stage": r.get("stage"),
             "policy": f"{r.get('policy_rule')} v{r.get('policy_version')}", "model": f"{r.get('model_version')} / {r.get('prompt_version')}",
             "confidence": r.get("confidence"), "outcome": r.get("outcome"), "explanation": explain(r), "hash": r.get("hash", "")[:12]}
            for i, r in enumerate(records)]


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("usage: python -m app.audit.replay <case_id> [audit.jsonl]")
        return 2
    path = pathlib.Path(argv[2] if len(argv) > 2 else "var/audit.jsonl")
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    records = [r for r in records if r.get("case_id") == argv[1]]
    for row in timeline(records):
        print(f"{row['n']:>3} {row['time'] or '':<17} {row['actor']:<14} {row['explanation']}")
    return 0 if records else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
