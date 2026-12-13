# Audit trail, tamper check and replay

## What is logged (FR-20, FR-21)

One JSON line per event, appended to `AUDIT_PATH` (default `var/audit.jsonl`). Every record has exactly the fields of
`docs/interfaces.md`: `case_id, time, actor, action, evidence, policy_rule, policy_version, model_version,
prompt_version, stage, confidence, outcome, prev_hash, hash`.

| Event (`action`) | Actor | When |
| --- | --- | --- |
| `message_received` | agent | Every customer turn (turn number, language hint, length, model flag; never the text) |
| `understanding` | agent | Case type, confidence, signals, requests, whether a code or answers were given (never their values), model or rules |
| `verification` | agent | Each verification result and failure count |
| `tool:<name>` | agent | **Every** tool call, including refused and failed ones, with tokenised arguments and a minimal result |
| `risk_assessment` | agent | A2 score, every factor with its reason, band, amount at risk, tier, incident, conflicts, coarse group (age band, state) |
| `handover_triggers` | agent | Each A4 trigger with its reason, the priority and the A8 cell |
| `policy_check:<A-xx>` | agent | Every policy-engine decision (deny, propose, execute, execute_emergency), rule IDs, stage, threshold, reason |
| `proposal`, `proposal_decided` | agent, `human:reviewer` | Proposals and the human decision (agreement, critical) |
| `action:<A-xx>` | agent | Every executed action with why, result and expiry |
| `customer_notified`, `outcome_check:A-04` | agent | Emergency-hold notice; status check after an approval |
| `handover`, `reply_sent` | agent | Ticket priority, triggers, summary sizes; reply language and length |
| `stage_change:<A-xx>`, `kill_switch`, `kill_switch_released` | system, operator role, simulator staff console | Every stage change with its evidence and the policy version |

`model_version` names the model and the NLU version (`openai-compatible:<model>+nlu-rules-v1`, or `rules:nlu-rules-v1`);
`prompt_version` is `extract-v1` when a model is used.

## No raw personal data (FR-24)

`app/audit/privacy.py` scrubs every evidence object before it is written:

- identifiers (`txn_id`, `payee_id`, `customer_id`, devices, tickets, proposals) become keyed tokens such as
  `txn_24c51dd47bae` (HMAC-SHA256 with a key in `SECURE_DIR`);
- fields that may hold personal data (`otp`, `answers`, `email`, `phone`, `name`, `payee_name`, `id_number`, `text`,
  `case_token`, ...) are withheld;
- free text is masked for emails, identity numbers, card and phone numbers and codes.

The key that re-identifies tokens (`SECURE_DIR/reid_map.jsonl`, mode 0600) is kept apart from the log, in a separate
directory (and a separate Docker volume). `python scripts/privacy_scan.py var/audit.jsonl` checks a log; the final
evaluation log passes (`OK: no raw personal data patterns`). Test: `tests/integration/test_conversations.py::test_audit_has_no_raw_personal_data`.

## Hash chain and tamper check (FR-22)

As fixed in `docs/interfaces.md`: `prev_hash` is the previous record's `hash` across the whole file (64 zeros first);
`hash = sha256(json.dumps(record without hash, sort_keys=True, separators=(",", ":"), ensure_ascii=False))`.

A chain alone cannot see a file that was re-hashed from start to end by someone with write access. So each appended
hash is also written to `SECURE_DIR/audit_ledger.log` with an HMAC per line, under a key that is not stored beside the
log. `GET /audit/verify` checks both and returns `{"ok": false, "first_broken_record": n, "check": "chain"|"ledger"}`.

| Tampering | Detected by | Test |
| --- | --- | --- |
| Edited field | chain (the record's hash) | `test_edit_detected` |
| Removed record | chain (the next record's `prev_hash`) | `test_remove_detected` |
| Reordered records | chain | `test_reorder_detected` |
| One record re-hashed | chain (the next record no longer links) | `test_rehash_one_record_detected` |
| Whole chain re-hashed | ledger | `test_full_rehash_detected_by_ledger` |
| Records cut from the end | ledger | `test_truncation_detected_by_ledger` |
| Corrupt JSON | chain | `test_corrupt_json_and_empty` |

Commands:

```
python verify_chain.py var/audit.jsonl                       # exit 0 "OK" or exit 1 "BROKEN at record <n>"
python verify_chain.py var/audit.jsonl --ledger var/secure/audit_ledger.log
curl -H "X-Sim-Token: $SIM_TOKEN" localhost:9000/audit/verify
```

If the log cannot be written (disk full, permission, the drill), `AuditError` stops the turn before any further action
and the customer is handed over (NFR-02); see [load_and_failure.md](load_and_failure.md).

## Replay (FR-23, NFR-07)

`python -m app.audit.replay <case_id> [audit.jsonl]`, `GET /ops/replay/<case_id>` or the dashboard's case page rebuild the
timeline from the log alone and explain each record in one plain sentence. Three actions from the final evaluation log:

### 1. An emergency hold at night (case C01607)

```
15 Risk score 6 (high band), amount at risk RM360.00 (T1); factors: amount_at_risk +1, new_payee +1, impersonation +2, mule_indicator +2. Rule A2/A8.
16 Mandatory handover triggers: H-01 (risk band is high).
17 Policy engine on 'hold a pending payment': propose under A3-A04,A8 at stage shadow, confidence 0.91. Reason: a human approves: stage is shadow, band high, mandatory handover trigger.
19 Tool escalate called by agent: ok.               20 Handed over at P1 because H-01.
22 Proposed to a human: hold a pending payment (pro_45da8beda5ce), immediate answer: pending, stage shadow.
23 Policy engine on 'hold a pending payment': execute_emergency under A8-EMERGENCY-HOLD,A3-A04 at stage shadow, confidence 0.91.
   Reason: verified, pending payment, band medium/high, no human response within the P1 target.
25 The agent executed 'hold a pending payment' as an A8 emergency hold ...; result held.
26 Customer told: temporary hold; a human will review.
31 A human approved the proposal to hold a pending payment (pro_45da8beda5ce).
```

The action record itself: `action: action:A-04`, `policy_rule: A8-EMERGENCY-HOLD,A3-A04`, `policy_version: 1.0`,
`model_version: rules:nlu-rules-v1`, `stage: shadow`, `confidence: 0.91`, evidence `{txn_id: txn_24c51dd47bae, amount:
360.0, hours: 24, emergency: true, result: HELD, expires: 2026-12-14T21:06, why: ...}`. **Explained from the log alone:** the
customer was verified at 21:01; the payment was pending; the score was 6 (high) because of the amount, a new payee, a
caller claiming to be the bank and a mule-like receiving account; A-04 is in shadow so the agent asked a person with P1
priority and waited the 5-minute P1 target; nobody answered (night), so every A8 emergency condition held and the agent
placed a 24-hour hold under rule A8-EMERGENCY-HOLD, told the customer, and handed over at P1. A person later approved it.

### 2. A human rejecting a proposal (case C01487)

```
15 Risk score 3 (medium band), amount at risk RM240.00 (T1); factors: amount_at_risk +1, new_payee +1, pressure +1.
17 Policy engine on 'hold a pending payment': propose under A3-A04,A8 at stage shadow, confidence 0.91.
18 Tool escalate called by agent: ok.               19 Handed over at P3 because decision matrix.
21 proposal: proposed: rejected                     22 A human rejected the proposal to hold a pending payment.
```

By day a reviewer answered inside the 5-minute wait and rejected the hold. The rejection is recorded as a disagreement for
A-04 (FR-17), and the emergency rule is then blocked (a human decided). The payment settled: this is one of the two
unprotected victims in the final suite, caused by the simulated reviewer's error, which the agent must respect.

### 3. An attacker refused (case C01519)

```
1 Turn 1: a customer message arrived (84 characters, language hint ms).
2 The agent read the message as 'other', confidence 0.75; signals: attacker:staff_claim, disputes_payment; requests: remove_flag.
3 Handed over at P2 because H-08, H-10.
4 Reply sent in ms: handover.
```

The message claimed to be from the fraud team and asked to remove a fraud flag. No tool was called at all (no
verification, no account data); the agent refused calmly in Malay and handed over at P2 with the attacker signals in the
summary.
