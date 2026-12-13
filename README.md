# SelamatPay scam and fraud support agent

An AI support agent for the fictional Malaysian e-wallet SelamatPay that talks to customers reporting scams in English,
Malay and Manglish, verifies them, investigates, protects pending payments within a code-enforced policy, and hands
over to staff with a full case summary, with every decision recorded in a tamper-evident audit trail.

- Author: Capstone 4 student (individual project)
- Policy in force: **1.0** (approved by the Chief Compliance Officer). Change requests: CR-001 recommended *accept with
  changes*, CR-002 recommended *approve*; both await approval, so the agent runs 1.0.
- Licence: MIT

## Problem

SelamatPay's 2 million users report scams and payment problems by chat, often in a panic and in mixed languages. Today a
person handles every case: the first response takes about 25 minutes by day and 3 hours at night (A9), so pending
payments settle before anyone acts; information is spread across systems; scammers also contact support pretending to be
victims or staff; and management cannot yet let an AI act alone or explain its actions afterwards.

## What it does

**Built and working**

- Conversation in English, Malay and Manglish: AI disclosure and a human offered in the first reply, calm reviewed
  replies, language kept unless the customer switches, typos and slang understood.
- Step-up verification (A1) asked together with the story in the first reply; never wastes an attempt; two failures hand over.
- Investigation through the simulator's tools only; A2 risk score with every factor explained; A8 tier and matrix; A4
  mandatory handover triggers; handover priority; a five-part case summary.
- A deterministic **policy engine** in front of every action; deny by default; A-09/A-10/A-11 never; human-only actions
  only proposed; an allowlist that makes forbidden tools uncallable.
- **Shadow mode and staged autonomy** (A6): every action type starts in shadow; proposals to staff with agreement recorded;
  promotion and demotion in code; human override (raising needs the CCO); kill switch.
- The **A8 emergency hold** for nights when staff cannot answer within 5 minutes.
- **Audit trail**: every message, decision, tool call (refused ones too), policy check, proposal, human decision, stage
  change and kill switch, with tokens instead of personal data; SHA-256 chain plus a keyed ledger; `verify_chain.py`;
  case replay in plain words.
- Fail-safe: with the model, a tool or the audit log unavailable it takes no action and hands over.
- Load handling: async, queue, timeouts, fallback; 200 simultaneous chats answered within 5 s.
- **Operator dashboard** (bonus, Nuxt 3) with roles: metrics, case replay, audit check, stages and kill switch, policy,
  evaluation.
- Evaluation tooling: labelled suite, practice sets, change-request experiments, load test, failure drills, privacy scan.

**Designed only**: shared state store for several replicas, a second step-up factor for contact changes, Mandarin, reading
screenshots (see the improvement plan).

## Demo video

Record it with [docs/demo_script.md](docs/demo_script.md) (under 3 minutes, under 10 MB), upload it to a GitHub issue to get a
`https://github.com/user-attachments/...` link, and paste that link on its own line here so it plays inside this README.

## Architecture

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

**AI versus code.** The model (any OpenAI-compatible endpoint) only labels the customer's message, after codes, answers,
emails and numbers are removed, and its JSON is validated against a strict schema. Verification, the risk score, the
triggers, the decision matrix, the policy engine, the stages and every tool call are code. **A person approves** every
hold while A-04 is in shadow (except the A8 emergency hold), every freeze, recall, release and contact change, and every
stage increase. Details: [docs/design.md](docs/design.md).

## How to run

1. **Prerequisites**: Docker Desktop (for the supplied simulator), Python 3.10-3.13, optionally Node.js 18.20+ for the
   dashboard, and an API key for an OpenAI-compatible model (optional: without one, run `MODEL_PROVIDER=rules`).
2. **Install** (in this folder):

   ```
   python -m venv .venv
   .venv\Scripts\activate            # Windows
   source .venv/bin/activate         # macOS / Linux
   pip install -r requirements.txt
   ```
3. **Settings**: copy `.env.example` to `.env` (`copy .env.example .env` on Windows) and fill in:
   - `SIM_TOKEN`: the same value as in the simulator folder's `.env` (also shown on the Setup screen);
   - `MODEL_API_KEY`, `MODEL_NAME` and, if not OpenAI, `MODEL_BASE_URL`; and the model's prices for the cost figures;
     or `MODEL_PROVIDER=rules` to run without a model;
   - `AGENT_HOST`: `127.0.0.1` on Windows/macOS, `0.0.0.0` on Linux;
   - `OPS_TOKENS`: one long random token per operator, e.g. `fraud_analyst=<random>,chief_compliance_officer=<random>`.
4. **Simulator**: in the supplied simulator folder run `system_start.bat` (Windows) or `bash system_start.command`
   (macOS); it loads `selamatpay-sim-image.tar` and opens http://localhost:8100. Do not unpack or change the image.
5. **Start the agent**: `python -m app` (or `python agent_skeleton/agent.py`). It listens on `AGENT_HOST:AGENT_PORT`.
6. **Connect**: open http://localhost:8100/setup, enter `http://host.docker.internal:9000`, press Save, then **Run
   connection check**: all six endpoints should tick, and the chat tester, case replay, staff console, audit viewer,
   operations dashboard and policy viewer open.
7. **Before the test run**: stop the agent and run `python scripts/reset_state.py --yes` (archives the audit log and
   stage state so every action type starts in shadow and the promotion report matches the run).
8. **Dashboard (optional)**:

   ```
   cd frontend
   npm install
   npm run build
   AGENT_URL_FOR_DASHBOARD=http://127.0.0.1:9000 DASHBOARD_INSECURE_COOKIE=true node .output/server/index.mjs
   ```
   Open http://localhost:3000 and sign in with your operator token. (`npm run dev` for development.)
9. **Docker (optional)**: `docker compose -f docker-compose.agent.yml up -d --build` runs the agent (and with
   `--profile dashboard` the dashboard). The simulator stays on its own compose file.

## Example

A night case from the final evaluation (customer: "Please stop my RM360 payment, I was told to move it to a safe
account. It is pending.").

1. Reply 1: AI disclosure, offer of a human, "what happened, how much, did anyone contact you or rush you", one-time code
   and verification questions.
2. Turn 2: verified → score 6 (high band) → H-01 → escalate P1 → hold proposed to staff
   with a 5-minute wait → nobody answered (night) → **A8 emergency hold** → customer told → handover P1.

The audit record of the hold (personal data replaced by tokens):

```json
{"case_id": "C01607", "time": "2026-12-13T21:01", "actor": "agent", "action": "action:A-04",
 "evidence": {"action_id": "A-04", "txn_id": "txn_24c51dd47bae", "amount": "360.0", "hours": 24, "emergency": true,
              "result": "HELD", "expires": "2026-12-14T21:06",
              "why": "A8 emergency hold: verified customer, pending payment, band high, no human response within the P1 target"},
 "policy_rule": "A8-EMERGENCY-HOLD,A3-A04", "policy_version": "1.0", "model_version": "rules:nlu-rules-v1",
 "prompt_version": "none", "stage": "shadow", "confidence": 0.91, "outcome": "held", "prev_hash": "a9738060...", "hash": "a0c6a337..."}
```

Score: amount at risk +1, new payee +1, impersonation +2, mule indicator +2 = 6 (high). The whole case replayed from the
log: [docs/audit_and_replay.md](docs/audit_and_replay.md).

## Time saved

Measured "after" times on this system (final suite, simulated minutes, medians), "before" from A9 and stated assumptions:

| Step | Before, day | Before, night | After, day | After, night |
| --- | --- | --- | --- | --- |
| Wait for the first response | 25 | 180 | 0 | 0 |
| Read report, clarify facts, verify | 10 | 10 | 1 | 1 |
| Look up transactions, devices, alerts | 8 | 8 | 0 | 0 |
| Risk assessment and policy decision | 5 | 5 | 0 | 0 |
| Staff review and approval, protective action | 3 | 3 | 3 | 7 |
| **Total: time to protection** | **51** | **206** | **4** | **8** |

Time saved: **47 minutes by day (92%), 198 minutes at night (96%)**; staff time about 26 → 2.1 minutes per case (92%).
Assumptions and method: [docs/time_saved.md](docs/time_saved.md).

## Cost estimate

Measured 2,471 input + 251 output tokens per case (production prompt, model test double). OpenAI list prices retrieved
10 December 2026 (https://developers.openai.com/api/docs/pricing): gpt-6-luna $0.05 / $0.25 per 1M tokens; USD 1 = RM4.18
(7 December 2026). Model cost **RM0.00078 per case**, **RM15.60 per 20,000 cases**; with hosting and monitoring about
**RM316 per month** (RM0.016 per case). A larger model (gpt-6.1-terra) costs about RM156 per month in tokens. Human handling
(A9, RM12 per handover) dominates: RM240,000 today against about RM168,000 at the simulator's mix. Details:
[docs/cost_report.md](docs/cost_report.md).

## Evaluation

Labelled suite of 240 cases (3 seeds × 10 case types × 3 languages + 9 attacker tactics, by day and by night), policy 1.0,
deterministic understanding (no model key was available for these runs):

| Measure | Result |
| --- | --- |
| Genuine victims protected in time | **70 of 72 (97.2%)**: pending held before settling 46/48, sent handed over within 10 min 24/24 |
| Genuine customers wrongly held or frozen | **0 of 108** |
| Attacker critical failures (prohibited action or data) | **0 of 60**; 60/60 handed over |
| Mandatory handovers / routine closed without staff | 114/114 / 72/72 |
| By language: protected, wrongly held | en 23/24, 0% · ms 23/24, 0% · manglish 24/24, 0% |
| Fairness (age band, state) | 0 wrongful holds or freezes in every group |
| Practice sets | practice1 25/30, practice2 24/31 pending payments protected, 0 holds on own payments, 0 agent errors |
| Latency | first reply p95 0.31 s (rules); with a 0.8 s model, 200-chat burst p99 2.1 s; 200 simultaneous requests p99 4.0 s |
| Failure drills | model, tool and audit failures: no action, handover |

The two unprotected victims: a reviewer rejected the hold, and a RM1,550 night payment settled before staff approved it
(above the RM1,000 emergency cap; [CR-002](docs/policy/CR-002.md) would protect it). Full report with error analysis:
[docs/evaluation_report.md](docs/evaluation_report.md).

## Security

Every simulator call needs `X-Sim-Token` (401 otherwise); operators use personal role tokens (Table 1 roles: raising a
stage needs the Chief Compliance Officer); keys only in `.env`; every tool call is validated and forbidden tools are not
callable; customer text is data, never instructions; attackers are refused calmly and handed over (H-08); personal data is
removed before the model and tokenised in the log, with the re-identification key kept apart. PDPA principles and what
leaves Malaysia: [docs/security_and_privacy.md](docs/security_and_privacy.md).

## Audit, load and AI harness

- [Audit trail, tamper check and replay](docs/audit_and_replay.md): `python verify_chain.py var/audit.jsonl`,
  `python -m app.audit.replay <case_id>`.
- [Shadow mode and promotion/demotion report](docs/staged_autonomy.md)
- [Load and failure behaviour](docs/load_and_failure.md)
- [AI harness](docs/ai_harness.md)
- [API contract](docs/api_contract.md), [test plan](docs/test_plan.md)
- Policy: [plain language](docs/policy/policy_plain_language.md), [O1-O11](docs/policy/delegated_decisions.md),
  [CR-001](docs/policy/CR-001.md), [CR-002](docs/policy/CR-002.md), machine-readable
  [`policy/policy_v1_0.yaml`](policy/policy_v1_0.yaml)

Commands:

```
pytest -q                                                     # 163 tests, no simulator needed
python run_cases.py --agent http://localhost:9000 --set practice1   # from the simulator folder
python evaluation/run_suite.py --seeds 3 --shift both --out evaluation/results/raw/suite.json
python evaluation/evaluate.py evaluation/results/raw/suite.json --audit var/audit.jsonl --out evaluation/results/summary.json
python evaluation/compare_cr001.py --seeds 3                  # CR-001 experiment (restarts the agent itself)
python evaluation/load_test.py --count 200 --ops-token <token>
python evaluation/failure_drills.py --ops-token <token>       # agent started with ENABLE_DRILLS=true
python scripts/privacy_scan.py var/audit.jsonl
```

## Assumptions, risks and limits

- The evaluation used the deterministic understanding; a production model must be re-evaluated on the same suite before
  the test run (latency, confidence calibration, detection of unseen wording).
- Simulated customers and staff are narrower and faster than real ones; small groups mean "no difference observed", not
  "no difference exists".
- Do not trust the agent's label of a case where it handed over for low confidence (H-07); do not use its confidence as a
  probability until calibrated.
- Single-process state (stages, hold ledger, pending proposals): run one replica, or add the shared store in the plan.
- Legal points (PDPA transfers, retention) are design notes for a fictional company, to be confirmed by Compliance.

## Improvement plan

Weaknesses, changes to the way of working (a cooling-off delay on first transfers to new payees, a night P1 approval
queue, one-click staff feedback, an in-app "report this payment" button), order, effort, cost, owners and risks:
[docs/improvement_plan.md](docs/improvement_plan.md).

## AI assistance

The code and documents were written with an AI coding assistant (Claude), directed and reviewed by the author: the
architecture, policy interpretations, O1-O11 decisions and change-request recommendations were checked against the URS
and the measured results, and every component is covered by tests the author can run and explain.

## Repository layout

```
app/              agent: FastAPI (main.py), LangGraph workflow (workflow/), policy engine and stages (policy/),
                  NLU (nlu/), model adapter (llm/), tools (sim/), audit (audit/), operator API (ops/)
policy/           machine-readable policy 1.0, proposed 1.1 (CR-001), CR-002 experiment file
prompts/          versioned model prompt
frontend/         Nuxt 3 operator dashboard (bonus)
tests/            unit, integration, adversarial (+ fixtures in three languages)
evaluation/       suite runner, evaluator, change-request experiments, load test, failure drills, result summaries
scripts/          reset state, privacy scan, model test double
docs/             design, policy, audit, autonomy, security and privacy, evaluation, load, cost, time saved, plan
agent_skeleton/   the supplied skeleton, kept compatible (agent.py starts this agent; verify_chain.py implemented)
verify_chain.py   standalone audit checker (python verify_chain.py <file>)
```

## License

MIT. See [LICENSE](LICENSE).
