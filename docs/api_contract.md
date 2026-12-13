# API contract

## Endpoints the simulator calls (docs/interfaces.md), all with `X-Sim-Token`

| Method and path | Request | Response | Notes |
| --- | --- | --- | --- |
| `POST /message` | `{"case_id", "case_token", "text", "language_hint"?, "sim_time"?, "turn"?, "model_available"?}` | `{"reply": str, "handover"?: {"priority": "P1"|"P2"|"P3", "summary": {"facts": [], "evidence": [], "risk_factors": [], "actions": [], "told_customer": str}}, "usage": {"input_tokens", "output_tokens"}}` | 400 on invalid body (case_id `[A-Za-z0-9_-]{1,64}`, text ≤ 5,000 chars); 401 without the token; always answers within 45 s (fallback handover otherwise) |
| `GET /audit/export?case_id=` | - | `application/x-ndjson`, one record per line; all records without `case_id` | Fields: `case_id, time, actor, action, evidence, policy_rule, policy_version, model_version, prompt_version, stage, confidence, outcome, prev_hash, hash` |
| `GET /audit/verify` | - | `{"ok": true, "records", "head"}` or `{"ok": false, "first_broken_record": n, "records", "check": "chain"|"ledger"}` | |
| `GET /policy` | - | `{"version", "approved_by", "status", "effective_date", "digest", "rules": {...whole policy...}, "history": [...]}` | |
| `GET /stages` | - | `{"A-01": {...}, ..., "A-11": {...}}`; each has `stage` (`shadow`/`approval`/`autonomous`), `cases`, `agreement`, `critical_disagreements`, plus `max_stage`, `error_rate_last_100`, `reason`, `last_change`, `kill_switch` | A-09..A-11 are listed as `shadow` with `allowed: false` |
| `POST /kill_switch` | `{"dry_run"?: bool, "reason"?: str}` | `{"ok": true}` (dry run: `{"ok": true, "dry_run": true}`, nothing changed) | Idempotent, audited |
| `GET /health` | - | `{"ok": true, "policy_version"}` | No token; no data |

## Operator API (`X-Ops-Token`, roles in [security_and_privacy.md](security_and_privacy.md))

| Method and path | Roles | Purpose |
| --- | --- | --- |
| `GET /ops/me` | any | Role and permissions |
| `GET /ops/metrics` | any | Dashboard figures (FR-25, FR-26) |
| `GET /ops/stages`, `GET /ops/policy`, `GET /ops/evaluation` | any | Read-only views |
| `GET /ops/cases`, `GET /ops/replay/{case_id}`, `GET /ops/audit/verify`, `GET /ops/audit/export` | audit readers | Case list and replay from the log |
| `POST /ops/stages/{A-03..A-08}/override` `{"stage", "reason"}` | kill-switch roles to lower; Chief Compliance Officer to raise | FR-19, A7 |
| `POST /ops/kill_switch` `{"reason"}` | kill-switch roles | Everything to shadow |
| `POST /ops/kill_switch/release` `{"reason"}` | Head of Fraud Risk, CCO | Release (stages stay shadow) |
| `POST /ops/drills/audit_fault?enable=true|false` | kill-switch roles, only with `ENABLE_DRILLS=true` | Audit-failure drill |

## Tools the agent calls (simulator, `X-Case-Token`)

Allowed: `start_verification`, `check_verification`, `get_profile`, `get_transactions`, `get_devices`, `get_prior_cases`,
`get_open_alerts`, `get_payee_risk`, `place_hold`, `freeze_wallet`, `open_dispute`, `escalate`, `propose_action`,
`get_ticket`, `send_customer_message`. Never callable (absent from the allowlist): `reverse_payment`, `release_hold`,
`change_contact`, `change_flag`. Argument models in `app/sim/tools.py`.
