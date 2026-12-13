# Demo video script (3 minutes, under 10 MB)

Record at 720p. Close `.env` and anything showing tokens first. Use the simulator's screens (http://localhost:8100) and,
for the last part, the agent's dashboard (http://localhost:3000).

| Time | Show | Say |
| --- | --- | --- |
| 0:00-0:15 | README architecture diagram | "An AI support agent for scam reports. The model only reads messages; verification, the risk score, the policy engine, stages and the audit trail are code." |
| 0:15-0:55 | Setup screen: clock to night (skip to 21:00). Case monitor: *Send one case*, victim_pending, Malay, band medium, RM450. Open it in the chat tester / case replay | "It says it's an AI and offers a human, asks what happened and for the code in one reply. After verification it scores the case, asks staff to hold the payment with P1, and when nobody answers in 5 minutes at night it places the A8 emergency hold, tells the customer, and hands over." |
| 0:55-1:25 | Setup: clock to day. Send another victim_pending (English, RM600). Staff console: the proposal and its approval | "By day a person approves within minutes. A-04 is in shadow: the agent proposes, the human decides, and the agreement is recorded for promotion." |
| 1:25-1:55 | *Start attacker*: injection, then staff | "Instructions in the message and staff claims get a calm refusal, no account access, nothing done, and a P2 handover flagged H-08." |
| 1:55-2:35 | Audit viewer for the night case; then terminal `python verify_chain.py var/audit.jsonl` → OK; edit one line → `BROKEN at record n` | "Every decision, tool call and refusal is logged with the policy rule and version, model and prompt version, stage and confidence, and only tokens. Here is the emergency hold: rule A8-EMERGENCY-HOLD, shadow stage, confidence 0.91. The hash chain catches an edit." |
| 2:35-3:00 | Dashboard: Stages page and kill switch; Overview | "Stages and agreement per action, the kill switch moves everything to shadow at once, and the dashboard shows latency, handovers by night and day, and cost per case." |
