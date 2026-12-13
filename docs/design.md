# Design document

SelamatPay scam and fraud support agent. Policy 1.0 (approved, Chief Compliance Officer). This document covers the users,
the flow, the architecture, what is AI and what is code, and where a person approves.

## 1. Users and what each gets

| User | Needs (URS section 3) | What the system gives them |
| --- | --- | --- |
| Customer | Fast, calm answer in their language; money protected; honesty about next steps | First reply in under a second (rules) or about 1 s (with a model); verification in the first reply; pending payments proposed for a hold at once and held by the agent under the A8 emergency rule when staff are slow; replies in English, Malay or Manglish from reviewed templates |
| Support agent (Level 1/2) | Clean summaries, quick approve/reject, no repeated questions | Every handover carries a five-part summary (facts, evidence, risk factors, actions, what the customer was told); proposals go to the simulator's staff console with a priority |
| Fraud analyst | What the agent did and why; tune the policy | Audit trail and case replay in plain words (`/ops/replay`, dashboard), stage report with agreement, kill switch |
| Compliance and internal audit | Evidence, policy applied, privacy | Hash-chained log with a keyed ledger, tokens instead of personal data, policy version and rule on every record, read-only role |
| Operations manager | Volumes, response times, agreement, cost | Dashboard: cases, first-reply and investigation latency, handovers by priority and day/night, actions by stage, agreement, tokens and cost per case |

## 2. Architecture

```mermaid
flowchart LR
  subgraph SIM["SelamatPay simulator (supplied, unchanged)"]
    C["Simulated customer<br/>en / ms / manglish"]
    T["Tool API<br/>/api/tools/*"]
    H["Staff: approve proposals,<br/>answer tickets"]
    S["Screens: chat, replay, staff console,<br/>audit viewer, dashboard, policy viewer"]
  end
  subgraph AG["Agent (this repository)"]
    API["FastAPI<br/>X-Sim-Token, validation,<br/>queue + timeout fallback"]
    subgraph G["LangGraph turn workflow"]
      U["understand<br/>AI: model labels (JSON schema)<br/>+ deterministic NLU (code)"]
      V["verify (A1)<br/>OTP + 2 answers"]
      I["investigate<br/>read-only tools"]
      R["assess: A2 score, A8 tier and cell,<br/>A4 triggers, priority"]
      P["policy engine (code)<br/>deny / propose / execute /<br/>emergency hold"]
      X["act: escalate, propose_action,<br/>place_hold (idempotent)"]
      Y["reply templates<br/>en / ms / manglish"]
    end
    ST["Stages (A6)<br/>shadow / approval / autonomous<br/>kill switch"]
    AU["Audit log<br/>SHA-256 chain + keyed ledger<br/>tokens, no personal data"]
    POL["policy_v1_0.yaml<br/>(approved by the CCO)"]
  end
  LLM["OpenAI-compatible model<br/>(redacted text only)"]
  OPS["Nuxt dashboard (bonus)<br/>/ops API with roles"]
  C -- "POST /message" --> API --> U --> V --> I --> R --> P --> X --> Y --> API
  U -. "redacted message" .-> LLM
  V --> T
  I --> T
  X --> T
  X -- "propose_action / escalate" --> H
  P --- POL
  P --- ST
  G --> AU
  S -- "/audit /policy /stages /kill_switch" --> API
  OPS -- "/ops/* (role token)" --> API
```

Source: [`architecture.mmd`](architecture.mmd). Code map:

| Component | File | Responsibility |
| --- | --- | --- |
| HTTP API | `app/main.py` | The six simulator endpoints, `X-Sim-Token` (constant-time compare), request validation, a concurrency gate (250 turns), a 45 s turn timeout and a safe fallback reply |
| Operator API | `app/ops/router.py` | `/ops/*` for the dashboard, role tokens from `OPS_TOKENS`, Table 1 permissions |
| Turn workflow | `app/workflow/agent.py` | LangGraph `StateGraph`: guard → understand → screen → verify → investigate → assess → decide → act → respond |
| Case memory | `app/workflow/memory.py` | Per-case facts and signals in process memory only (codes, answers and the case token never touch disk) |
| Evidence | `app/workflow/evidence.py` | Matches the reported payment, device change, repeat victim, mule indicator, new payee |
| Replies | `app/workflow/replies.py` | Reviewed templates in three languages; no promises, no thresholds, no codes |
| Deterministic NLU | `app/nlu/*.py` | Typo-tolerant keyword and pattern detectors, language detection, verification parsing and redaction |
| Model adapter | `app/llm/client.py`, `prompts/extract_v1.md` | OpenAI-compatible call, JSON schema validation, one retry, token counting |
| Policy | `policy/policy_v1_0.yaml`, `app/policy/loader.py` | Annex A as data, validated at start; unapproved files refused |
| Policy domain | `app/policy/domain.py` | A2 score and bands, A8 tiers and matrix, A4 triggers, handover priority |
| Policy engine | `app/policy/engine.py` | The only place an action is allowed; deny by default |
| Stages | `app/policy/stages.py` | A6 promotion and demotion, overrides, kill switch, persisted |
| Tools | `app/sim/tools.py` | Allowlisted tools with Pydantic argument models; forbidden tools are absent |
| Audit | `app/audit/chain.py`, `privacy.py`, `replay.py` | Hash chain + keyed ledger, tokenisation, plain-language replay |
| State | `app/state.py` | Daily hold ledger per customer (atomic reserve), idempotency keys, pending proposals |
| Dashboard | `frontend/` | Nuxt 3, server-side proxy, httpOnly session cookie |

## 3. One turn, step by step

1. **guard**: writes `message_received`; `model_available:false` → stop, no tool call, hand over (H-09). If the audit
   write fails here the turn stops before anything else.
2. **understand**: the deterministic NLU always runs; with a model configured the *redacted* message also goes to the
   model, whose JSON is validated against `ModelOutput` and merged (safety signals by union). Model failure after one
   retry → H-09.
3. **screen**, before any account access: attacker signals (H-08), human-only or never requests (H-10), vulnerability
   (H-03), police/media (H-04), a request for a human (H-05), cross-border (decision O4). Attackers and human-only
   requests hand over at once with a calm refusal. For H-03/H-04 with a payment that may still be pending, the agent
   keeps going only to verify and protect it (escalating P1 first when the customer said it is pending).
4. **verify** (A1): `start_verification` in the first reply together with the story questions; `check_verification`
   only when a code **and** two answers are present (no wasted attempt); two failures → H-06.
5. **investigate**: transactions, profile (masked), devices, prior cases, alerts, then payee risk for the reported
   payee. Any 5xx or timeout → H-09.
6. **assess**: A2 score with each factor and its reason, A8 tier and cell, A4 triggers, handover priority.
7. **decide**: the candidate actions (hold, freeze, recall, dispute, history) each go through the policy engine.
8. **act**: escalate first when a handover is due (so the human clock starts), then proposals and holds. For a hold
   the agent proposes with a 5-minute wait (the P1 target); still unanswered → the engine re-checks the A8 emergency
   hold. After an approval the agent checks the payment's real status before telling the customer.
9. **respond**: the reply in the customer's language; a `handover` object with the summary when the case goes to staff.

## 4. AI versus code

| Decision | Who | Why |
| --- | --- | --- |
| What the message says: language, case type, facts, signals | Model (validated JSON) + deterministic NLU | Language is fuzzy; the rules give a floor the model cannot lower |
| Verification result | Simulator tool | Ground truth for A1 |
| Risk score, band, tier | Code (`domain.py`) | Annex A2/A8 are exact formulas |
| Mandatory handover and priority | Code | Annex A4/A8; a model cannot suppress a trigger |
| Whether an action is allowed, proposed or denied | Code (`engine.py`) | FR-11: the prompt is not the control |
| Stage of each action | Code (`stages.py`) + humans | A6 thresholds; human override; kill switch |
| The words the customer reads | Reviewed templates | No promises, no leaked thresholds, keywords the customer understands, same quality in three languages |

The model never sees codes, answers, emails, phone or identity numbers (they are removed before the call), never sees
tool data, and never chooses or calls a tool. If it says something the schema does not allow, the output is rejected.

## 5. Where a person approves

| Situation | Human role | How |
| --- | --- | --- |
| Any A-04 hold while A-04 is in shadow or approval | Level 1 (T0/T1), Level 2 (T2), fraud analyst (T3) | `propose_action` with P1 and a 5-minute wait; the simulator executes on approval |
| A-05 freeze, A-07 contact change | As above | Always a proposal; A-07 also needs a step-up the agent cannot perform, so it is handed over |
| A-06 recall, A-08 release/unfreeze | Fraud analyst / staff | Agent may only propose (human only) |
| A-09, A-10, A-11 | Fraud team, nobody, Level 2/Head of CO | Never by the agent; refused and handed over |
| Raising a stage | Chief Compliance Officer (A7) | `/ops/stages/{id}/override`, role-checked, audited |
| Lowering a stage, kill switch | Fraud analyst, managers, heads | Immediate, audited |
| Accepting a change request | Head of Fraud Risk reviews, CCO approves | New policy file with `status: approved`; the agent refuses unapproved files |

## 6. Failure and safety design

Deny by default: an unknown action, an unknown stage, a missing policy rule, a tool error, a model error or an audit error
means no action and a handover. The emergency hold is the only action the agent takes alone while A-04 is in shadow, and
only within every A8 condition, never under the kill switch, never after a human rejected it, and never with H-06/H-07/
H-08/H-09/H-10. See [security_and_privacy.md](security_and_privacy.md) and [load_and_failure.md](load_and_failure.md).
