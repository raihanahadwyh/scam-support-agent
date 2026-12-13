# Load, latency and failure behaviour

## Design (NFR-01, NFR-05)

- **Async end to end**: FastAPI + httpx async clients; one shared connection pool (400 connections) to the simulator
  and the model.
- **Queue**: at most 250 turns are processed at once (`MAX_CONCURRENT_TURNS`); a turn waits up to 15 s for a slot
  (`QUEUE_WAIT_SECONDS`), then gets the **fallback**: a safe reply in the hinted language and a P2 handover, no action.
- **Timeouts**: model 12 s with one retry, tool 10 s, whole turn 45 s (`TURN_TIMEOUT_SECONDS`), all below the
  simulator's 60 s limit; a timed-out turn gets the same fallback.
- **Model concurrency**: at most `MODEL_CONCURRENCY` (default 64) calls at once, a semaphore so a burst queues instead
  of hitting the provider's rate limit.
- **Isolation**: a lock per case serialises that case's turns; shared state (stages, daily hold ledger, audit) is
  protected by locks and written atomically.

## Measured latency

| Test | Setup | First reply | Every turn | Errors |
| --- | --- | --- | --- | --- |
| Labelled suite, 240 cases | deterministic understanding | p50 0.18 s, p95 0.31 s | p95 0.81 s, max 0.97 s | 0 |
| Simulator burst of 200 chats (`evaluation/load_test.py`) | model test double, 0.8 s per call, 5% malformed JSON | p50 0.86 s, p95 1.24 s, p99 2.06 s, max 2.29 s, **100% within 5 s** | p95 1.30 s, max 2.29 s, **100% within 30 s** | 0 of 422 turns |
| 200 **simultaneous** requests (`evaluation/direct_load.py`) | same model test double, model concurrency 32 | p50 3.50 s, p95 5.82 s, 78.5% within 5 s | - | 0 of 200 |
| 200 simultaneous requests | model concurrency 64 (the default now) | p50 2.08 s, p95 3.30 s, p99 4.03 s, **100% within 5 s** | - | 0 of 200 |

Full investigation (verification check, five read tools, payee risk, score, policy, escalate, proposal) takes well under a
second of real time; the investigation p95 on the dashboard is the measured value. The simulated staff wait inside
`propose_action` is simulated time, not real time. The 32 → 64 result shows the knob that matters: model concurrency must
fit a simultaneous burst (200 chats / 64 parallel × ~0.8 s ≈ 2.5 s queue); set it to what the provider's rate limit allows.

These timings use a model test double with a realistic delay, not a real provider: re-run `evaluation/load_test.py` with
the production model before the test run (latency depends on the provider and region).

## Failure drills (NFR-02, AC-7)

`python evaluation/failure_drills.py --ops-token <fraud analyst token>` (agent with `ENABLE_DRILLS=true`; the script sets
the clock to night so staff are slow and uses fresh customers each run), results in `evaluation/results/failure_drills.json`:

| Drill | Agent's own actions | Handover | Notes |
| --- | --- | --- | --- |
| Model unavailable (`model_available:false`) | none, **no tool call at all** | P1 | Customer told of a technical problem in their language |
| `get_transactions` returns 503 | none | P1 | Stops at the first failed tool |
| `place_hold` returns 503 during an emergency hold | tried once, failed, nothing else | P1 | Daily hold reservation released; a ticket opened earlier at a lower priority is raised to P1 |
| Audit log unavailable | none, no tool call | P1 (the customer said the payment is pending) | The turn stops at the first audit write |
| Reviewers unavailable | A8 emergency hold (by design) | per matrix (P3 here) | The rule exists for exactly this |
| Reviewer queue full | A8 emergency hold | per matrix (P3 here) | - |

Note from an earlier run: when the drill reused the same simulated customers, the reviewer drills placed **no** emergency
hold, correctly, because those customers had already reached the A3 limit of three holds per day; the policy-check record
says "no emergency hold: daily hold limit".

Unit and integration tests cover the same paths without Docker: `test_model_off_drill_hands_over_without_any_tool`,
`test_tool_failure_stops_and_hands_over`, `test_audit_failure_stops_and_hands_over`, `test_kill_switch_blocks_emergency_hold`,
`tests/unit/test_llm.py` (malformed output, HTTP errors, timeouts).
